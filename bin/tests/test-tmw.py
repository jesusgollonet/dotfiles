"""Exercise workspace creation with real Git/tmux and a stand-in for SSH."""
import json
import os
from pathlib import Path
import pty
import shlex
import shutil
import subprocess
import tempfile
import time


SCRIPT = Path(__file__).resolve().parents[1] / "tmw"
TMUX = shutil.which("tmux")


def run(*args, env=None, ok=True):
    result = subprocess.run(args, env=env, text=True, capture_output=True)
    assert (result.returncode == 0) == ok, (args, result.stdout, result.stderr)
    return result.stdout.strip() if ok else result.stderr.strip()


with tempfile.TemporaryDirectory(prefix="tmw-") as temporary:
    root = Path(temporary).resolve()
    local = root / "local"
    remote = root / "remote"
    local.mkdir()
    remote.mkdir()
    repo = remote / "project with spaces"
    app = repo / "app"
    app.mkdir(parents=True)
    (app / "main").write_text("hello\n")
    run("git", "-C", repo, "init", "-q")
    run("git", "-C", repo, "add", ".")
    run("git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=test@example.test",
        "commit", "-qm", "Initial")
    run("git", "-C", repo, "remote", "add", "origin", str(repo))
    run("git", "-C", repo, "update-ref", "refs/remotes/origin/existing", "HEAD")
    (app / ".env").write_text("var=local\n")

    dispatch = remote / ".dotfiles/bin"
    dispatch.mkdir(parents=True)
    (dispatch / "tmw").symlink_to(SCRIPT)
    shims = root / "bin"
    shims.mkdir()
    (shims / "tmux").write_text(
        f'#!/bin/sh\nexec {shlex.quote(TMUX)} -S "$TEST_TMW_SOCKET" -f /dev/null "$@"\n'
    )
    (shims / "ssh").write_text(
        '#!/bin/sh\n'
        'case "$1 $2 $3" in "-T -- work-box"|"-t -- work-box") ;; *) exit 23 ;; esac\n'
        'unset TMUX TMUX_PANE\n'
        'export HOME="$TEST_TMW_REMOTE" TEST_TMW_SOCKET="$TEST_TMW_REMOTE/tmux.sock"\n'
        'exec /bin/sh -c "$4"\n'
    )
    (shims / "mosh").write_text('#!/bin/sh\nprintf "%s\\n" "$*" > "$TEST_TMW_REMOTE/mosh-args"\n')
    for shim in shims.iterdir():
        shim.chmod(0o755)

    config = root / "config.json"
    config.write_text(json.dumps({
        "local_host": "personal-mac",
        "groups": {"work": "work-linux", "personal": "personal-linux"},
        "hosts": {
            "work-linux": {
                "ssh": "work-box",
                "services": {
                    "hydra": {
                        "path": "~/project with spaces",
                        "command": "printf 'start\\n' >> hydra-starts; exec sleep 60",
                    },
                },
            },
            "personal-linux": {"ssh": "personal-box"},
            "personal-mac": {},
        },
        "projects": {
            "web": {
                "group": "work",
                "paths": {"work-linux": "~/project with spaces/app"},
                "editor": "printf 'left\\n'",
                "agent": "printf '%s\\n' \"agent: $TMW_WORKSPACE\"; exec sleep 60",
                "server": "printf '%s\\n' \"port: $TMW_PORT, cwd: $PWD\"; exec sleep 60",
                "tools": {
                    "logs": "printf '%s\\n' " + shlex.quote("""logs: "it's ready" """),
                    "aws": "printf 'profiles\\n'",
                    "sentry": "printf 'issues\\n'",
                },
                "services": ["hydra"],
            },
            "ios": {"group": "personal", "host": "personal-mac", "paths": {"personal-mac": str(local)}},
        },
        "defaults": {"editor": None, "agent": None},
    }))
    env = dict(os.environ, PATH=f"{shims}:{os.environ['PATH']}", SHELL="/bin/sh",
               TMW_CONFIG=str(config), XDG_CACHE_HOME=str(root / "cache"),
               TEST_TMW_REMOTE=str(remote), TEST_TMW_SOCKET=str(local / "tmux.sock"))
    env.pop("TMUX", None)
    env.pop("TMUX_PANE", None)

    def tmw(*args, ok=True):
        return run(SCRIPT, *args, env=env, ok=ok)

    def tmux(*args, on=remote, ok=True):
        return run(TMUX, "-S", on / "tmux.sock", *args, env=env, ok=ok)

    def capture(target, expected):
        for _ in range(50):
            result = tmux("capture-pane", "-p", "-J", "-S", "-", "-t", target)
            if expected in result:
                return
            time.sleep(0.05)
        raise AssertionError(f"{target}: expected {expected!r} in {result!r}")

    try:
        plan = json.loads(tmw("plan", "web", "issue", "--branch", "fix/login", "--port", "3100"))
        assert plan["host"] == "work-linux" and plan["ssh"] == "work-box"
        assert plan["checkout"] == "~/project with spaces/app"
        assert "hydra" in plan["services"]
        assert json.loads(tmw("plan", "ios", "simulator"))["host"] == "personal-mac"
        assert "needs an absolute" in tmw("plan", "web", "issue", "--on", "personal-mac", ok=False)
        assert "requires a workspace server" in tmw("plan", "ios", "simulator", "--port", "5555", ok=False)
        assert not tmw("list", "--on", "work-linux")
        assert not (remote / "tmux.sock").exists()

        local_open = tmw("open", str(local), "trial", "--detach")
        assert local_open.startswith("personal-mac\ttmw-local-path-")
        assert str(local) in tmw("list")

        first = ["open", "web", "issue", "--branch", "fix/login", "--port", "3100", "--detach"]
        second = ["open", "web", "review", "--branch", "existing", "--port", "3101", "--detach"]
        jobs = [subprocess.Popen([SCRIPT, *args], env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True) for args in (first, second)]
        for job in jobs:
            stdout, stderr = job.communicate(timeout=10)
            assert job.returncode == 0, (stdout, stderr)
            assert stdout.startswith("work-linux\ttmw-web--")

        worktree_root = Path(str(repo) + ".worktrees")
        worktree = worktree_root / "fix/login/app"
        assert (worktree / "main").read_text() == "hello\n"
        assert not (worktree / ".env").exists()
        assert run("git", "-C", worktree_root / "existing", "rev-parse",
                   "--abbrev-ref", "@{upstream}") == "origin/existing"

        session = "=tmw-web--issue:"
        pane_format = "#{pane_id} #{@tmw_role} #{pane_left}"
        layout = tmux("list-panes", "-t", session + "code", "-F", pane_format)
        left, right = (line.split() for line in layout.splitlines())
        assert left[1] == "editor" and right[1] == "agent" and int(left[2]) < int(right[2])
        capture(left[0], "left")
        capture(right[0], "agent: issue")
        capture(session + "server", "port: 3100")
        capture(session + "server", str(worktree))
        tools = tmux("list-panes", "-t", session + "tools", "-F", "#{pane_id} #{@tmw_role}")
        tool_panes = {role: pane for pane, role in map(str.split, tools.splitlines())}
        assert set(tool_panes) == {"logs", "aws", "sentry"}
        capture(tool_panes["logs"], 'logs: "it\'s ready"')
        # Commands that exit drop back to a live shell instead of leaving a dead pane.
        for pane in (left[0], tool_panes["logs"]):
            assert tmux("display-message", "-p", "-t", pane, "#{pane_dead}") == "0"
        tmux("send-keys", "-t", left[0], "-l", "echo back-at-shell")
        tmux("send-keys", "-t", left[0], "Enter")
        capture(left[0], "back-at-shell")

        assert tmw(*first).endswith(str(worktree))
        assert tmux("list-panes", "-t", session + "code", "-F", pane_format) == layout
        assert "different branch or port" in tmw("open", "web", "issue", "--detach", ok=False)
        assert (repo / "hydra-starts").read_text() == "start\n"

        mosh_config = root / "mosh.json"
        settings = json.loads(config.read_text())
        settings["hosts"]["work-linux"]["mosh"] = True
        mosh_config.write_text(json.dumps(settings))
        assert json.loads(run(SCRIPT, "plan", "web", "issue", env=dict(env, TMW_CONFIG=str(mosh_config))))["mosh"] is True
        assert "mosh" not in json.loads(tmw("plan", "web", "issue"))
        run(SCRIPT, "attach", "web", "review", env=dict(env, TMW_CONFIG=str(mosh_config)))
        assert (remote / "mosh-args").read_text() == "work-box -- tmux attach-session -t =tmw-web--review\n"
        missing = run(SCRIPT, "attach", "web", "nope", env=dict(env, TMW_CONFIG=str(mosh_config)), ok=False)
        assert "no workspace" in missing

        master, terminal = pty.openpty()
        client = subprocess.Popen([SCRIPT, "attach", "web", "review", "--on", "work-linux"],
                                  stdin=terminal, stdout=terminal, stderr=terminal,
                                  env=dict(env, TERM="xterm-256color"))
        os.close(terminal)
        try:
            for _ in range(50):
                if tmux("list-clients", "-F", "#{client_session}") == "tmw-web--review":
                    break
                assert client.poll() is None, "attach exited before establishing a tmux client"
                time.sleep(0.05)
            else:
                raise AssertionError("attach did not establish a tmux client")
            tmux("detach-client", "-s", "=tmw-web--review")
            assert client.wait(timeout=5) == 0
        finally:
            if client.poll() is None:
                client.terminate()
                client.wait(timeout=5)
            os.close(master)

        tmux("kill-session", "-t", "=tmw-web--issue")
        inventory = tmw("list", "--on", "work-linux")
        assert "tmw-web--issue" not in inventory and "tmw-web--review" in inventory
        assert "tmw-service-hydra" in inventory and worktree.is_dir()
    finally:
        for host in (local, remote):
            if (host / "tmux.sock").exists():
                tmux("kill-server", on=host)
print("TMW workspace integration passed")
