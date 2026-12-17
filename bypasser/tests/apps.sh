#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME=$work
export PATH="${1:-$PWD/out/7zip-25.01/CPP/7zip/Bundles/Alone2/_o}:$PATH"
printf 'sample contents\n' > "$work/a note.txt"
printf 'a\ntest archive.7z\na note.txt\n\n' | root/bin/apps 9 > "$work/log"
printf 't\ntest archive.7z\n\n' | root/bin/apps 9 >> "$work/log"
grep -q 'Everything is Ok' "$work/log"
printf 'x\ntest archive.7z\n\n' | root/bin/apps 9 >> "$work/log"
cmp "$work/a note.txt" "$work/test archive.7z.extracted/a note.txt"
echo '7-Zip archive creation, test and extraction passed.'
