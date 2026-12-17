#!/bin/bash
# Ephemeral owner certificate and a private OVMF variable file only.
set -Eeuo pipefail
umask 077
src=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
gcc -Wall -Werror -I/usr/include/efi -I/usr/include/efi/x86_64 -DEFI_FUNCTION_WRAPPER \
    -fpic -ffreestanding -fno-stack-protector -fshort-wchar -mno-red-zone \
    -c "$src/firmware-boot.c" -o probe.o
ld -nostdlib -znocombreloc -T /usr/lib/elf_x86_64_efi.lds -shared -Bsymbolic \
    /usr/lib/crt0-efi-x86_64.o probe.o -L/usr/lib -lefi -lgnuefi -o probe.so
objcopy -j .text -j .sdata -j .data -j .dynamic -j .dynsym -j .rel -j .rela -j .reloc \
    --target=efi-app-x86_64 probe.so plain.efi
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=Bypasser test only/' \
    -keyout key -out cert 2>/dev/null
sbsign --key key --cert cert --output good.efi plain.efi
python3 - <<'PY'
from pathlib import Path
image=Path('good.efi').read_bytes()
assert image.count(b'Bypasser OVMF probe')==1
Path('bad.efi').write_bytes(image.replace(b'Bypasser OVMF probe',b'Bypasser OVMF Probe'))
PY
virt-fw-vars --input /usr/share/OVMF/OVMF_VARS_4M.fd --output owner.fd --secure-boot \
    --enroll-cert cert --no-microsoft --microsoft-kek none \
    --add-db 321a8776-0611-46ad-a395-1d460883ac61 cert
truncate -s 128M test.raw
sgdisk -n 1:2048:+120M -t 1:ef00 test.raw
mkfs.fat -F32 --offset=2048 test.raw 122880
esp=test.raw@@1048576
mmd -i "$esp" ::/EFI ::/EFI/BOOT
mcopy -i "$esp" good.efi ::/EFI/BOOT/BOOTX64.EFI
mcopy -i "$esp" good.efi bad.efi plain.efi ::/
status=0
timeout 60 qemu-system-x86_64 -machine q35,smm=on -m 512 -display none -nic none -no-reboot \
    -global driver=cfi.pflash01,property=secure,value=on \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd \
    -drive if=pflash,format=raw,file=owner.fd -drive if=virtio,format=raw,file=test.raw \
    -device isa-debug-exit,iobase=0xf4,iosize=4 -debugcon file:result -serial file:console || status=$?
cat result
if [[ $status != 33 ]] || ! grep -Fxq 'Tampered denied' result; then
    tail -c 600 console | tr -cd '[:print:]\n'
    echo "Firmware probe failed ($status)"; exit 1
fi
