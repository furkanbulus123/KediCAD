#!/bin/sh
# KediCAD installer for Linux: links this folder into FreeCAD's Mod directory.
# Nothing is copied, so after "git pull" FreeCAD loads the new version.
set -eu

here=$(dirname -- "$(readlink -f -- "$0")")
mod="${XDG_DATA_HOME:-$HOME/.local/share}/FreeCAD/v1-1/Mod"
link="$mod/KediCAD"

if [ -e "$link" ] && [ ! -L "$link" ]; then
    echo "A real folder is in the way: $link" >&2
    echo "Move it, then run this script again." >&2
    exit 1
fi

mkdir -p "$mod"
ln -sfn "$here" "$link"
echo "Linked: $link -> $here"

PATH="$PATH:$HOME/.local/bin"
if ! command -v claude >/dev/null && ! command -v codex >/dev/null; then
    echo "Install Claude Code or Codex CLI and sign in before you use KediCAD."
fi
echo "Restart FreeCAD and pick KediCAD from the workbench list."
