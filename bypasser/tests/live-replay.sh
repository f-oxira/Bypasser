#!/bin/bash
# Recheck the desktop handoff on an older ISO without rebuilding Linux.
# Only a throwaway ISO in a private test directory receives the debug overlay.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
src=$PWD
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
xorriso -osirrox on -indev "$src/out/bypasser.iso" -extract /boot/root.gz early.gz
chmod u+w early.gz
mkdir extension
sed '/^    exec switch_root \/mnt \/sbin\/init/i\    /bin/busybox mkdir -p /mnt/usr/share/bypasser\n    /bin/busybox cp /start.html /mnt/usr/share/bypasser/\n    /bin/busybox cp /permissions.py /mnt/usr/lib/bypasser/' "$src/root/init" > extension/init
chmod 755 extension/init
cp "$src/root/usr/lib/bypasser/permissions.py" "$src/root/usr/share/bypasser/start.html" extension/
(cd extension && find . | cpio -o -H newc --owner=0:0 | gzip -1) >> early.gz
mkdir -p replay/boot/grub
mv early.gz replay/boot/root.gz
xorriso -osirrox on -indev "$src/out/bypasser.iso" -extract /boot/linux replay/boot/linux -extract /live replay/live
chmod u+w replay/live replay/live/base
cp "$src/grub.cfg" replay/boot/grub/
grub-mkrescue -o replay.iso replay
CHECK_BROWSER=true TEST_REPLAY_ISO="$work/replay.iso" timeout 770 python3 "$src/tests/boot.py"
