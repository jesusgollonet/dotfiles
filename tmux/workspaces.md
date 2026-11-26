# TMW workspaces

A **workspace** is where one piece of work stays open. It has a name, a home machine, a working directory, and a tmux session you can return to. Start on a laptop and reconnect from a phone by SSHing into the same machine. Detaching keeps the session and its processes alive as long as the host and tmux server stay up.

Amp’s Orbs make this feel like opening a task with code, tools, and an agent already in place. TMW borrows that entry point for machines you already use. [What Are Orbs?](https://ampcode.com/what-are-orbs)

## Primitives

| Primitive | Meaning |
| --- | --- |
| **Project** | A durable name for something you work on. It maps eligible hosts to directories and describes the commands worth opening. A CLI, a web app, an iOS or tvOS app, or a SuperCollider sketch can all be projects. Git is optional. |
| **Host** | The machine that owns the workspace files and processes. A named host has an SSH alias. One configured host can identify the machine running the command. |
| **Group** | A routing default for a set of projects, such as personal or work. Put the always-on Ubuntu host first by making it the group default. |
| **Workspace** | A named instance of a project on one host. Its location is the combination of host, project, and workspace name. The `code` window starts with the editor on the left and the agent on the right. |
| **Checkout** | The directory the workspace opens. Give `--branch` to reuse or create a Git worktree on the target. Omit it to work in the project's existing directory. |
| **Workspace server** | An optional foreground process in the workspace's `server` window. It works in that workspace's checkout and can read `TMW_PORT`. |
| **Host service** | A named foreground process shared by projects on a host. Hydra can live in its own tmux session and serve multiple workspaces. A Hydra instance already managed by systemd or another launcher can keep that lifecycle. |
| **Tool** | A project command or shell in the `tools` window. Examples include a log tail, a Sentry command, AWS environment inspection, or a SuperCollider console. |

Host selection is explicit override → project default → group default → current machine for ungrouped projects. A project needs a configured path on the selected host. That lets an iOS project go straight to a Mac and a web project go to Ubuntu by default while retaining a Mac option for browser or device testing. Put a SuperCollider project on the host with the required audio setup.

## Try it locally

The local trial uses Python 3.8+, tmux 3.2+, Vim, and Codex. Run it from the dotfiles checkout.

```sh
bin/tmw plan . demo
bin/tmw open . demo
bin/tmw list
bin/tmw attach . demo
```

An explicit local path works without registering a project. Use `--detach` to create without attaching. Local invocations inside tmux switch the current client to the workspace. Remote invocations attach over SSH so the caller can return to the original shell after detaching.

## Configure your machines

Copy [the example config](../config/tmw.example.json) to `~/.config/tmw/config.json` (or set `TMW_CONFIG` to another file). Replace the example SSH aliases, checkout paths, and launch commands. Set `local_host` to the current machine's name on each device that runs the CLI directly. Set `editor` or `agent` to a command or to `null` for an interactive shell. Add `"mosh": true` to a host to attach through mosh. TMW still creates the workspace over SSH, then hands the attached session to mosh, so the host also needs `mosh-server` and its UDP ports reachable. Project values override `defaults`.

Install the same `bin/tmw` at `~/.dotfiles/bin/tmw` on the target machines. They need the configured checkout and any tools, dependencies, and credentials that their launch commands use. The initiating machine reads the config and sends the launch plan over SSH. The target uses its own home directory, shell, and environment. Keep credentials in that environment or in your existing credential tools.

```sh
tmw plan web fix-login --branch fix/login --port 3101
tmw open web fix-login --branch fix/login --port 3101 --detach
tmw list --on work-linux
tmw attach web fix-login --on work-linux

tmw open web browser-check --on work-mac --no-server
tmw open tv-app simulator
```

`plan` resolves the host, path, and commands without contacting the target. For a remote web workspace, forward its port with `ssh -N -L 3101:localhost:3101 work-linux` and open `http://localhost:3101` on your laptop. Choose distinct ports when two projects or workspaces bind on the same host.

From a phone SSH client, connect to the selected host and use `tmux ls` and `tmux attach -t '=tmw-web--fix-login'`. This also works without copying the TMW config to the phone.

## Lifecycle and prototype limits

- Reopening the same workspace preserves its running tmux session. Use `attach` to return to it without re-entering the original branch or port. With no branch, workspaces of the same project can share a directory. Give parallel changes distinct branches for checkout isolation.
- New worktrees branch from the target checkout's current HEAD, or use the local branch or a cached remote-tracking branch when one exists. Git network sync, dependency provisioning, and ignored files such as `.env` are handled separately on the target. The existing `tnw` shortcut can still create a worktree window in the current tmux session.
- Workspace commands receive `TMW_HOST`, `TMW_PROJECT`, `TMW_WORKSPACE`, and `TMW_PORT` when supplied. Each workspace pane is a normal interactive shell with its configured command typed in, so quitting Vim, the agent or the server returns to the prompt with the command in history. A successful launch means the layout exists. Check the pane for application readiness.
- A host service shares the lifetime of its own tmux session. TMW starts one per name on that user’s tmux server, so closing a workspace leaves Hydra available to others. Use a foreground start command and attach to `tmw-service-hydra` to inspect it. A stopped service stays visible for diagnosis. Use tmux’s `respawn-pane` to restart its saved command.
- Tmux handles stopping sessions. The checkout and branch persist after the session ends. A workspace lives on the chosen host. Moving work between hosts currently means transferring commits through Git and opening another workspace there.

## Implementation language

Python's standard library handles config, subprocess arguments, and the host-side launch lock without a package install. OpenSSH transports the launch request, Git manages the checkout, and tmux owns the persistent processes. Go becomes attractive if distributing a standalone executable across the machines becomes important.
