#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME=$work
mkdir "$HOME/Videos"
encoder=$(realpath "${FFMPEG:-/usr/bin/ffmpeg}")
gcc -Wall -Wextra -Werror -Os -DDRAGON_ENCODER="\"$encoder\"" tests/dragon.c -o "$work/check"
timeout 20 "$work/check"
"$encoder" -v error -i "$HOME"/Videos/Dragon-*.mp4 -map 0:v:0 -map 0:a:0 -f null -
echo 'Dragon MP4 with H.264 video and synthetic AAC audio decoded.'
