#!/bin/bash
# Boot only the generated EFI entry point, on a disposable FAT partition.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
truncate -s 128M disk.raw
sgdisk -n 1:2048:+120M -t 1:ef00 disk.raw
mkfs.fat -F32 --offset=2048 disk.raw 122880
esp=disk.raw@@1048576
mmd -i "$esp" ::/EFI ::/EFI/BOOT
config=bypasser-0123456789abcdef0123456789abcdef.cfg
"$OLDPWD/security/make-efi.sh" "$config" BOOTX64.EFI
cat > "$config" <<'CFG'
serial --unit=0 --speed=115200
terminal_output serial
echo BYPASSER_EFI_CONFIG_OK
halt
CFG
mcopy -i "$esp" BOOTX64.EFI "$config" ::/EFI/BOOT/
cp /usr/share/OVMF/OVMF_VARS_4M.fd vars.fd
status=0
timeout 45 qemu-system-x86_64 -m 512 -display none -nic none -no-reboot \
    -serial file:console.txt -drive file=disk.raw,format=raw,if=virtio \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file=vars.fd || status=$?
tail -c 1200 console.txt | tr -cd '[:print:]\n'
grep -q BYPASSER_EFI_CONFIG_OK console.txt || { echo "No EFI configuration marker (VM status $status)"; exit 1; }
