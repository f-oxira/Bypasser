#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf 'fixture' > "$work/bypasser.iso"
python3 release.py package "$work"
python3 release.py verify "$work"
(cd "$work" && sha512sum -c SHA512SUMS)
for file in bypasser.iso release.json SHA512SUMS; do
    cp "$work/$file" "$work/original"
    printf 'x' >> "$work/$file"
    if python3 release.py verify "$work" 2>/dev/null; then exit 1; fi
    mv "$work/original" "$work/$file"
done
rm "$work/bypasser.iso"
ln -s release.json "$work/bypasser.iso"
if python3 release.py verify "$work" 2>/dev/null; then exit 1; fi
