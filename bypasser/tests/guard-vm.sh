#!/bin/bash
# Direct boot a disposable installed-layout ext4 image. No network or host devices.
set -euo pipefail
cd "$(dirname "$0")/.."
base=$PWD
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"
xorriso -osirrox on -indev "$base/out/bypasser.iso" -extract /boot/linux linux -extract /live/system.sfs system.sfs
unsquashfs -no-progress -d root system.sfs bin etc lib lib64 usr/bin usr/lib usr/share/zoneinfo sbin
mkdir -p root/{dev,proc,run,tmp,sys,home/test,mnt}
chmod 1777 root/tmp
printf 'test:x:1000:1000:Test:/home/test:/bin/sh\n' >> root/etc/passwd
# Only the guest copy accepts a local harmless hash fixture, never the ISO.
sed "s/'--official-db-only=yes',//" "$base/root/usr/lib/bypasser/exec_guard.py" > root/guard.py
cp "$base/root/usr/lib/bypasser/profile_switch.py" root/profile_switch.py
cp "$base/tests/guard-guest.sh" root/guard-init
chmod +x root/guard-init
truncate -s 4G system.img
mkfs.ext4 -q -F -d root system.img
truncate -s 64M media.img
mkfs.ext4 -q -F media.img
timeout 180 qemu-system-x86_64 -m 2048 -smp 2 -display none -serial stdio -no-reboot -nic none \
  -kernel linux -append 'console=ttyS0 root=/dev/vda rw rootwait init=/guard-init panic=1 quiet' \
  -drive file=system.img,format=raw,if=virtio -drive file=media.img,format=raw,if=virtio | tee serial
grep -q "^SHIELD-VM-PASS" serial || { grep -v "^\[" serial | tail -25; exit 1; }
