#!/bin/bash
# Sign only files from this run's disposable installation. The transient key
# and private variable store never leave the VM test's temporary directory.
set -Eeuo pipefail
umask 077
[[ $# == 2 && $1 == /*/test.raw && -f $1 && ! -L $1 && ($2 == true || $2 == false) ]]
src=$(cd "$(dirname "$0")/.." && pwd)
cd "${1%/*}"
esp=$1@@1048576
mkdir -p out/iso/boot
mcopy -i "$esp" ::/EFI/BOOT/linux out/iso/boot/linux
mcopy -i "$esp" ::/EFI/BOOT/root.gz out/root.gz
mcopy -i "$esp" '::/EFI/BOOT/*.cfg' .
# Optional diagnostic: append the checked-out early boot code to a reused
# development initramfs. The combined payload is signed only after this step.
if [[ ${TEST_CURRENT_INIT:-false} == true ]]; then
    echo 'Testing rebuilt early userspace, not the original artifact initramfs.'
    mkdir -p override/bin
    cp "$src/root/init" override/init
    gcc -static -Os -Wall -Werror "$src/security/firmware-state.c" -o override/bin/firmware-state
    (cd override && printf 'init\nbin/firmware-state\n' | cpio -o -H newc --owner=0:0 | gzip -1) >> out/root.gz
fi
python3 - "$2" > identifiers <<'PY'
from pathlib import Path
import re,sys
config, = Path('.').glob('*.cfg')
args = next(line for line in config.read_text().splitlines() if 'bypasser.desktop=1' in line)
ids = re.findall(r'bypasser\.(root|luks)=([a-f0-9-]{36})(?=\s|$)',args)
assert [key for key,_ in ids]==(['root','luks'] if sys.argv[1]=='true' else ['root'])
for _,value in ids:
    print(value)
PY
mapfile -t ids < identifiers
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=Bypasser transient UKI test/' \
    -keyout owner.key -out owner.crt 2>/dev/null
virt-fw-vars --input /usr/share/OVMF/OVMF_VARS_4M.fd --output variables.fd --secure-boot \
    --enroll-cert owner.crt --no-microsoft --microsoft-kek none \
    --add-db a9bfb4d3-a9fa-4a52-944c-401829d02cdc owner.crt
UKI_BUILD_DIR="$PWD/out" "$src/security/secure-boot.sh" "$PWD/owner.key" "$PWD/owner.crt" "$PWD/signed.efi" "${ids[@]}"
rm owner.key
# The only bootable entry on the VM disk is the test UKI.
mdel -i "$esp" ::/EFI/BOOT/linux ::/EFI/BOOT/root.gz ::/EFI/BOOT/BOOTX64.EFI '::/EFI/BOOT/*.cfg'
mcopy -i "$esp" signed.efi ::/EFI/BOOT/BOOTX64.EFI
