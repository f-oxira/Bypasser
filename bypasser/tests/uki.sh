#!/bin/bash
# Test signatures only; the ephemeral certificate is never enrolled or shipped.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=Bypasser disposable CI/' \
    -keyout "$work/key" -out "$work/cert" 2>/dev/null
security/secure-boot.sh "$work/key" "$work/cert" "$work/boot.efi" \
    12345678-1234-1234-1234-123456789abc abcdef12-1234-1234-1234-123456789abc
objcopy --dump-section .cmdline="$work/args" "$work/boot.efi" "$work/test.efi"
grep -aq 'bypasser.luks=abcdef12-1234-1234-1234-123456789abc' "$work/args"
grep -aq 'bypasser.secure=1' "$work/args"
# Change a byte inside the embedded command line, leaving the PE layout intact.
python3 - "$work/boot.efi" "$work/altered.efi" <<'PY'
from pathlib import Path
import sys
image = Path(sys.argv[1]).read_bytes()
original = b'bypasser.desktop=1 bypasser.root='
assert image.count(original) == 1
Path(sys.argv[2]).write_bytes(image.replace(original, original.replace(b'=1', b'=0')))
PY
if sbverify --cert "$work/cert" "$work/altered.efi"; then
    echo 'Modified UKI unexpectedly verified' >&2
    exit 1
fi
echo 'Modified boot arguments rejected.'
