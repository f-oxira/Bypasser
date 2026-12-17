#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export HOME=$(mktemp -d)
trap 'rm -rf "$HOME"' EXIT
mkdir -p "$HOME/Videos" "$HOME/Documents" previews/apps/dragon out
gcc -Os tests/desktop.c -o out/render-dragon
for i in {0..5}; do DRAGON_SCENE=$i out/render-dragon dragon-sample; done
rm "$HOME"/Videos/Recording-*.gif
for page in clips capture source hotkeys recording overlays half position separate player; do
    out/render-dragon "dragon-$page" | convert -size 960x600 -depth 8 bgra:- -alpha off "previews/apps/dragon/$page.png"
done
