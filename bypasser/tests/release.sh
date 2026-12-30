#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B tests/draft-release.py
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf 'fixture' > "$work/bypasser.iso"
python3 release.py package "$work"
python3 release.py verify "$work"
revision=0123456789abcdef0123456789abcdef01234567
python3 - "$work" "$revision" <<'PYTHON'
from pathlib import Path
import release
import sys
release.package(Path(sys.argv[1]), sys.argv[2])
PYTHON
python3 release.py verify "$work" --revision "$revision"
if python3 release.py verify "$work" --revision "$(printf '%040d' 0)" 2>/dev/null; then exit 1; fi
if python3 release.py verify "$work" --revision short 2>/dev/null; then exit 1; fi
if python3 release.py package "$work" --revision "$revision" 2>/dev/null; then exit 1; fi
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
