import os
from pathlib import Path
import subprocess
import tempfile
import fcntl
import pty
import select
import struct
import termios
import time

SCRIPT = Path(os.environ.get('TNW_TEST_SCRIPT', str(Path(__file__).resolve().parents[1] / 'tnw')))
CONFIG = Path(os.environ.get('TNW_TEST_CONFIG', str(Path(__file__).resolve().parents[2] / 'tmux/tmux.conf')))

def run(*args, **kwargs):
    result = subprocess.run(args, text=True, capture_output=True, **kwargs)
    if result.returncode:
        raise RuntimeError(f'{args}: {result.stderr}')
    return result.stdout.strip()

with tempfile.TemporaryDirectory(prefix='tnw-test-') as temp:
    root = Path(temp).resolve()
    repo = root / 'project with spaces'
    repo.mkdir()
    run('git', 'init', '-q', str(repo))
    run('git', '-C', str(repo), '-c', 'user.name=Test', '-c', 'user.email=test@example.test',
        'commit', '--allow-empty', '-qm', 'Initial')
    (repo / '.gitignore').write_text('node_modules/\n.env*\nlocal-cache/\nother-ignored/\n')
    (repo / '.worktreeinclude').write_text('local-cache/\n')
    run('git', '-C', str(repo), 'add', '.gitignore', '.worktreeinclude')
    run('git', '-C', str(repo), '-c', 'user.name=Test', '-c', 'user.email=test@example.test',
        'commit', '-qm', 'Ignore local files')
    for relative in ('node_modules/package/index.js', '.env', '.env.local',
                     'local-cache/data', 'other-ignored/data'):
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(relative)
    (repo / 'uncommitted.txt').write_text('Stay in the original checkout')
    socket_dir = root / 'sockets'
    socket_dir.mkdir(mode=0o700)
    outside_env = dict(os.environ, TMUX_TMPDIR=str(socket_dir))
    outside_env.pop('TMUX', None)
    outside_env.pop('TMUX_PANE', None)
    socket = str(socket_dir / f'tmux-{os.getuid()}' / 'default')

    def tmux(*args):
        return run('tmux', '-S', socket, *args)

    try:
        run('tmux', '-f', '/dev/null', 'new-session', '-d', '-s', 'prototype', '-x', '120', '-y', '40',
            '-c', str(repo), 'sleep 300', env=outside_env)
        pane = tmux('display-message', '-p', '-t', 'prototype:', '#{pane_id}')
        env = dict(os.environ, TMUX=f'{socket},0,0', TMUX_PANE=pane,
                   TNW_EDITOR='/nonexistent/editor', TNW_AGENT='/nonexistent/agent')

        def launch(name, cwd=repo, success=True, target=pane, launch_env=None):
            pane_args = [] if target is None else ['--pane', target]
            result = subprocess.run(['bash', str(SCRIPT), *pane_args, name],
                                    cwd=cwd, env=env if launch_env is None else launch_env,
                                    text=True, capture_output=True)
            assert (result.returncode == 0) == success, result.stdout + result.stderr
            return result

        tmux('set-option', '-g', 'default-shell', '/bin/sh')
        launch('fix-login')
        worktree = Path(str(repo) + '.worktrees') / 'fix-login'
        assert run('git', '-C', str(worktree), 'branch', '--show-current') == 'fix-login'
        assert not (worktree / 'uncommitted.txt').exists()
        assert (repo / 'uncommitted.txt').exists()
        assert tmux('display-message', '-p', '-t', 'prototype:', '#{window_name}') == 'fix-login'
        paths = tmux('list-panes', '-t', 'prototype:fix-login', '-F', '#{pane_current_path}').splitlines()
        assert paths == [str(worktree), str(worktree)], paths
        commands = tmux('list-panes', '-t', 'prototype:fix-login', '-F', '#{pane_start_command}').splitlines()
        assert not any(commands), commands
        assert tmux('show-options', '-wv', '-t', 'prototype:fix-login', 'automatic-rename') == 'off'
        assert tmux('show-options', '-wv', '-t', 'prototype:fix-login', 'allow-rename') == 'off'
        assert tmux('show-options', '-wv', '-t', 'prototype:fix-login', '@worktree_path') == str(worktree)
        for relative in ('node_modules/package/index.js', '.env', '.env.local', 'local-cache/data'):
            assert (worktree / relative).read_text() == relative
        assert not (worktree / 'other-ignored').exists()

        # Fill missing paths in the open worktree while preserving existing files and links.
        (worktree / '.env').write_text('worktree-specific')
        (worktree / '.env.local').unlink()
        dangling_env = worktree / '.env.local'
        dangling_env.symlink_to('missing-env')
        (repo / '.env.added-later').write_text('added after checkout')
        (repo / 'subdir').mkdir()
        (repo / 'subdir/.env').write_text('keep inside the worktree')
        redirect = root / 'redirect'
        redirect.mkdir()
        (worktree / 'subdir').symlink_to(redirect)
        windows = tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
        assert str(worktree) in launch('fix-login').stdout
        assert windows == tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
        assert (worktree / '.env').read_text() == 'worktree-specific'
        assert (worktree / '.env.added-later').read_text() == 'added after checkout'
        assert dangling_env.is_symlink() and not dangling_env.exists()
        assert not (redirect / '.env').exists()
        tmux('kill-window', '-t', 'prototype:fix-login')
        launch('fix-login')
        assert tmux('list-panes', '-t', 'prototype:fix-login', '-F', '#{pane_current_path}').splitlines() == [str(worktree)] * 2

        # A local branch must retain its own commit, even when HEAD has moved on.
        initial = run('git', '-C', str(repo), 'rev-parse', 'HEAD~1')
        run('git', '-C', str(repo), 'branch', 'existing-local', initial)
        launch('existing-local')
        local_tree = Path(str(repo) + '.worktrees') / 'existing-local'
        assert run('git', '-C', str(local_tree), 'rev-parse', 'HEAD') == initial

        # Use a real, local bare remote; no network or project repositories involved.
        remote = root / 'remote.git'
        run('git', 'init', '--bare', '-q', str(remote))
        run('git', '-C', str(repo), 'remote', 'add', 'origin', str(remote))
        run('git', '-C', str(repo), 'push', '-q', 'origin', f'{initial}:refs/heads/remote-only')
        run('git', '-C', str(repo), 'fetch', '-q', 'origin')
        launch('remote-only')
        remote_tree = Path(str(repo) + '.worktrees') / 'remote-only'
        assert run('git', '-C', str(remote_tree), 'rev-parse', 'HEAD') == initial
        assert run('git', '-C', str(remote_tree), 'rev-parse', '--abbrev-ref', '@{upstream}') == 'origin/remote-only'

        # A branch at an arbitrary worktree path gets a window, then reuses it.
        elsewhere = root / 'existing checkout'
        run('git', '-C', str(repo), 'worktree', 'add', '-b', 'elsewhere', str(elsewhere))
        assert str(elsewhere) in launch('elsewhere').stdout
        assert not (Path(str(repo) + '.worktrees') / 'elsewhere').exists()
        for relative in ('node_modules/package/index.js', '.env', '.env.local', 'local-cache/data'):
            assert (elsewhere / relative).read_text() == relative
        assert not (elsewhere / 'other-ignored').exists()
        assert tmux('list-panes', '-t', 'prototype:elsewhere', '-F', '#{pane_current_path}').splitlines() == [str(elsewhere)] * 2
        windows = tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
        launch('elsewhere')
        assert windows == tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
        # Also recognize an ordinary window, including the main checkout's branch.
        main_branch = run('git', '-C', str(repo), 'branch', '--show-current')
        launch(main_branch)
        assert windows == tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
        launch('feature/nested', cwd=worktree)
        nested = Path(str(repo) + '.worktrees') / 'feature/nested'
        assert nested.is_dir()
        assert run('git', '-C', str(nested), 'branch', '--show-current') == 'feature/nested'

        # With neither TMUX nor TMUX_PANE inherited, only an explicit valid pane works.
        launched = launch('from-agent', launch_env=outside_env)
        assert 'Opened from-agent' in launched.stdout
        assert tmux('display-message', '-p', '-t', 'prototype:', '#{window_name}') == 'from-agent'
        assert 'could not find pane' in launch('invalid-pane', target='%999999',
                                               launch_env=outside_env, success=False).stderr
        assert 'run this inside a tmux session' in launch('no-pane', target=None,
                                                         launch_env=outside_env, success=False).stderr
        count = tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
        launch('fix-login')
        launch('../escape', success=False)
        launch('oops;touch injected', success=False)
        launch('new-branch', cwd=root, success=False)
        collision = Path(str(repo) + '.worktrees') / 'collision'
        collision.mkdir()
        launch('collision', success=False)
        assert subprocess.run(['git', '-C', str(repo), 'show-ref', '--verify', '--quiet',
                               'refs/heads/collision']).returncode != 0
        assert count == tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
        tmux('source-file', str(CONFIG))
        binding = tmux('list-keys', '-T', 'prefix')
        assert 'tnw' in binding and '--pane' in binding, binding
        # Exercise the actual keyboard shortcut through an attached terminal.
        # Checking the parsed binding alone misses popup argument expansion bugs.
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 40, 120, 0, 0))
        client = subprocess.Popen(['tmux', '-S', socket, 'attach', '-t', 'prototype'],
                                  stdin=slave, stdout=slave, stderr=slave,
                                  env=dict(os.environ, TERM='xterm-256color'))
        try:
            time.sleep(.3)
            def open_popup():
                while select.select([master], [], [], 0)[0]:
                    os.read(master, 65536)
                os.write(master, b'`W')
                screen = b''
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if select.select([master], [], [], .1)[0]:
                        screen += os.read(master, 65536)
                    if b'Worktree branch' in screen:
                        break
                assert b'Worktree branch' in screen, repr(screen[-2000:])

            before_cancel = tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
            before_trees = run('git', '-C', str(repo), 'worktree', 'list', '--porcelain')
            for cancel in (b'\x1b', b'\x03', b'\x04', b'\x15\r'):
                open_popup()
                os.write(master, b'cancel-this-branch')
                time.sleep(.1)
                os.write(master, cancel)
                screen = b''
                deadline = time.monotonic() + .6
                while time.monotonic() < deadline:
                    if select.select([master], [], [], .1)[0]:
                        screen += os.read(master, 65536)
                assert b'Press Enter to close' not in screen, repr(screen)
                assert b'returned ' not in screen, repr(screen)
                assert before_cancel == tmux('list-windows', '-t', 'prototype', '-F', '#{window_id}')
                assert before_trees == run('git', '-C', str(repo), 'worktree', 'list', '--porcelain')
            open_popup()
            # Give the popup enough time to expose an immediate-exit regression.
            time.sleep(.4)
            # Arrows must not cancel or add escape bytes; backspace edits the name.
            os.write(master, b'popup-tesx\x7ft\x1b[A\r')
            popup_tree = Path(str(repo) + '.worktrees') / 'popup-test'
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                panes = tmux('list-panes', '-t', 'prototype:', '-F', '#{pane_current_path}').splitlines()
                if panes == [str(popup_tree), str(popup_tree)]:
                    break
                time.sleep(.1)
            assert panes == [str(popup_tree), str(popup_tree)], panes
            assert tmux('display-message', '-p', '-t', 'prototype:', '#{window_name}') == 'popup-test'
        finally:
            tmux('detach-client', '-s', 'prototype')
            # The PTY may be full of screen updates; don't wait on its final redraw.
            client.kill()
            client.wait(timeout=5)
            os.close(master)
            os.close(slave)
        print('PASS: branch/worktree creation, two panes, paths with spaces, stable window titles, '
              'nested names, invocation from worktrees, dirty checkout preservation, '
              'local/remote branches, ignored-file copying on reuse, explicit pane outside tmux, '
              'invalid names, path collisions, popup cancellation with Escape/Ctrl-C/'
              'Ctrl-D/empty input, and interactive popup editing/submission')
    finally:
        subprocess.run(['tmux', '-S', socket, 'kill-server'], capture_output=True)
