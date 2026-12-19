#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for file in root/init root/bin/* root/etc/start root/etc/wired-lease; do sh -n "$file"; done
gcc -Wall -Wextra -Werror -Os -static hotkeys.c -o "$work/hotkeys"
gcc -Wall -Wextra -Werror -Os -static desk.c -o "$work/desk"
gcc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie tests/desktop.c -o "$work/check"
mkdir "$work/home"
cp previews/settings/personalisation.png "$work/home/.sample.png"
HOME="$work/home" python3 -B tests/boot_palette.py "$work/check"
HOME="$work/home" python3 -B tests/installed_titles.py "$work/check"
cd "$work/home"
../check
if command -v identify >/dev/null; then
    test "$(identify Videos/Clip-*.gif | wc -l)" = 50
    test "$(identify Videos/Recording-*.gif | wc -l)" = 2
fi
cd - >/dev/null
gcc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie tests/terminal.c -o "$work/terminal"
HOME="$work/home" timeout 15 "$work/terminal"
