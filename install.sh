#!/bin/sh
# KediCAD installer for Linux and macOS: links this folder into FreeCAD's Mod directory.
# Nothing is copied, so after "git pull" FreeCAD loads the new version.
#
# FreeCAD 1.1 and newer keep one folder per version (v1-1, v26-3, ...) and
# create it on the first start. KediCAD is linked into every one found, so it
# does not matter where FreeCAD itself is installed.
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
case "$(uname -s)" in
    Darwin) data="$HOME/Library/Application Support/FreeCAD" ;;
    *)      data="${XDG_DATA_HOME:-$HOME/.local/share}/FreeCAD" ;;
esac
found=0
problems=0

for version in "$data"/v*-*/; do
    [ -d "$version" ] || continue
    found=1
    link="${version}Mod/KediCAD"
    if [ -e "$link" ] && [ ! -L "$link" ]; then
        echo "A real folder is in the way, move it first: $link" >&2
        problems=1
        continue
    fi
    mkdir -p "${version}Mod"
    ln -sfn "$here" "$link"
    echo "Linked: $link"
done

if [ "$found" -eq 0 ]; then
    echo "No FreeCAD 1.1 or newer found in $data" >&2
    echo "Start FreeCAD once, close it, then run this script again." >&2
    exit 1
fi

PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"
if ! command -v claude >/dev/null && ! command -v codex >/dev/null; then
    echo "Install Claude Code or Codex CLI and sign in before you use KediCAD."
fi
[ "$problems" -eq 0 ] || exit 1
echo "Restart FreeCAD and pick KediCAD from the workbench list."
