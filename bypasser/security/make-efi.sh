#!/bin/bash
# Use the same embedded GRUB configuration for production and the OVMF probe.
set -euo pipefail
src=$(cd "$(dirname "$0")/.." && pwd)
[[ $1 =~ ^bypasser-[0-9a-f]{32}\.cfg$ ]] || exit 2
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
sed "s/BYPASSER_CONFIG/$1/g" "$src/efi.cfg" > "$tmp"
grub-script-check "$tmp"
grub-mkstandalone -O x86_64-efi -o "$2" "boot/grub/grub.cfg=$tmp"
