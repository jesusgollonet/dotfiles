# Dotfiles

## Docs
- [Vim](vim.md) - plugins, keybindings, and shortcuts
- [TMW workspaces](tmux/workspaces.md) - open an editor and agent on a local or remote machine
- `bin/tmm` - one tmux window per machine (laptop, mendivil, mendivil2); Ctrl-F7/F9 open it from a plain shell and switch machine, Shift-F8 reconnect, Ctrl-F10 detach. Config in `tmux/machines.conf`

## How to install
- clone this repo
- move to `~/.dotfiles` (paths are currently hardcoded)
```bash

# (from the repo)
brew bundle 

cd ~

# symlink dotflies

ln -s ~/.dotfiles/zsh/zshrc .zshrc

ln -s ~/.dotfiles/zsh/zshenv .zshenv

ln -s ~/.dotfiles/git/gitconfig .gitconfig

ln -s ~/.dotfiles/tmux/tmux.conf .tmux.conf
ln -s ~/.dotfiles/atuin/config.toml ~/.config/atuin/config.toml

# install vim-plug then all vim plugins

curl -fLo ~/.vim/autoload/plug.vim --create-dirs https://raw.githubusercontent.com/junegunn/vim-plug/master/plug.vim

ln -s ~/.dotfiles/vim/vimrc .vimrc
ln -s ~/.dotfiles/vim/coc-settings.json ~/.vim/coc-settings.json

vim -c PlugInstall
```

## Local config
Identity, work paths and secrets stay out of the repo, in untracked files that are loaded if present:
- `~/.gitconfig.local` — `[user]` name/email, `includeIf` for work dirs
- `~/.zshrc.local` — env vars (e.g. `NTFY_TOPIC`) and machine-specific functions
- `~/.vimrc.local` — vim settings, e.g. `g:dotfiles_tree_root_markers` for the F3 tree
- `~/.vim/secrets.vim` — vim-only secrets

## ttf (time to first)
`bin/ttf` jumps to a project's tmux session, or creates it, starts the dev server and opens the browser once the server prints a URL.
- `ttf <project>`: attach or switch (`ttf` alone uses the current dir, unknown names fall back to zoxide like `zt`)
- `ttf list`: projects and running sessions
- `ttf open <project> --no-server | --no-browser | --detach`

Project roots are kept out of the repo, in `~/.config/ttf/roots` (one dir per line) or `$TTF_ROOTS` (colon-separated). Their immediate subdirectories are listed as before. `ttf` also indexes projects from zoxide history, configured roots that are themselves projects, and the checkout containing `ttf` (including this dotfiles repo). Visited subdirectories resolve to their Git checkout root, or the nearest parent containing `.tmux.project`, `package.json`, `pyproject.toml`, `Cargo.toml`, or `go.mod` for projects without Git. Missing paths and non-project history entries are skipped.
Sessions use the same names as `tnn`/`zt`, and `.tmux.project` still sets the layout. It can also set `TTF_SERVER="..."` (or `TTF_SERVER=""` for none); otherwise `npm run dev` runs when `package.json` has a dev script.

`raycast/ttf` is the Raycast front end: `cd raycast/ttf && npm install && npm run dev` once to import it into Raycast.

## Harvest tracking

[`raycast/harvest`](raycast/harvest/README.md) adds `track acme`, `track atlas`, `track stop`, and `track status` to Raycast. Set up your Harvest token and save a shortcut for each project/task once; subsequent commands switch timers directly.
