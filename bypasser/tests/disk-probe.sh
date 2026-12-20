#!/bin/bash
# Pass only two new regular files to QEMU. No physical block devices, sudo,
# loop mounts, networking or host disk discovery. The guest is disposable.
set -euo pipefail
cd "$(dirname "$0")/.."
src=$PWD
iso=$src/out/bypasser.iso
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
xorriso -osirrox on -indev "$iso" -extract /boot/linux linux -extract /boot/root.gz ram.gz
chmod u+w ram.gz
mkdir override
sed 's@exec switch_root /mnt /sbin/init@exec /bin/sh /probe.sh@' "$src/root/init" > override/init
chmod 755 override/init
cp "$src/root/usr/lib/bypasser/prepare.py" "$src/root/usr/lib/bypasser/manager.py" "$src/tests/disk-guest.py" override/
cat >override/probe.sh <<'SH'
set -e
/bin/busybox cp /prepare.py /manager.py /disk-guest.py /mnt/
/bin/busybox touch /mnt/disposable-disks
/bin/busybox cp /test-start /mnt/
exec switch_root /mnt /bin/sh /test-start
SH
cat >override/test-start <<'SH'
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
/usr/bin/python3 -I -u /disk-guest.py || echo 'Guest disk checks failed'
/bin/busybox poweroff -f
SH
(cd override && find . | cpio -o -H newc --owner=0:0 | gzip -1) >>ram.gz
for image in sata nvme; do
    truncate -s 7G "$image.raw"
    test -f "$image.raw" && test ! -L "$image.raw" || exit 1
done
timeout 1100 qemu-system-x86_64 -m 4096 -cpu max -display none -serial file:console -nic none -no-reboot \
    -cdrom "$iso" -kernel linux -initrd ram.gz \
    -drive file=sata.raw,format=raw,if=none,id=test_sata -device ich9-ahci,id=ahci -device ide-hd,drive=test_sata,bus=ahci.0 \
    -drive file=nvme.raw,format=raw,if=none,id=test_nvme -device nvme,drive=test_nvme,serial=BypasserTest \
    -append 'quiet console=ttyS0 bypasser.native-disks=1' || :
tail -c 2000 console
grep -q BYPASSER_DISKS_OK console
for image in sata nvme; do sgdisk -v "$image.raw" | grep 'No problems found'; done
