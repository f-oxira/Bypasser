#!/bin/bash
# Reuse a checked development ISO and kernel. Override only the guest entry
# point and the browser policy under test in a throwaway initramfs extension.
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
sed -e 's@exec switch_root /mnt /sbin/init@exec /bin/sh /probe.sh@' "$src/root/init" > override/init
chmod 755 override/init
cp "$src/root/usr/lib/bypasser/permissions.py" override/
cp "$src/root/usr/share/bypasser/start.html" override/
cp "$src/tests/browser-guest.py" override/
cp /usr/share/mime/mime.cache override/
cp "$src"/root/usr/lib/bypasser/{bpm,updater,update_manager}.py override/
python3 "$src/software/build.py" override/fixture
cat > override/probe.sh <<'SH'
set -ex
/bin/busybox mkdir -p /mnt/usr/share/mime
/bin/busybox cp /mime.cache /mnt/usr/share/mime/
/bin/busybox mkdir -p /mnt/usr/share/bypasser
/bin/busybox cp /start.html /mnt/usr/share/bypasser/
/bin/busybox cp /permissions.py /mnt/usr/lib/bypasser/
/bin/busybox cp /browser-guest.py /mnt/
/bin/busybox cp /bpm.py /updater.py /update_manager.py /mnt/usr/lib/bypasser/
/bin/busybox cp -r /fixture /mnt/
/bin/busybox touch /mnt/probe-marker
/bin/busybox cp /browser-start /mnt/
exec switch_root /mnt /bin/sh /browser-start
SH
cat > override/browser-start <<'SH'
/bin/sh -c '
export PATH=/bin:/usr/bin:/usr/sbin:/sbin HOME=/home/browser-test
mkdir -p /dev/pts /dev/shm /tmp/.X11-unix "$HOME"
ip link set lo up
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
chmod 1777 /tmp /tmp/.X11-unix /dev/shm
chown 1000:1000 "$HOME"
echo "browser-test:x:1000:1000:Test:/home/browser-test:/bin/false" >> /etc/passwd
exec /usr/bin/python3 -I -c "import os; os.setgroups([]); os.setgid(1000); os.setuid(1000); os.execv(\"/usr/bin/python3\",[\"python3\",\"-I\",\"/browser-guest.py\"])"
' || :
/bin/busybox poweroff -f
SH
(cd override && find . | cpio -o -H newc --owner=0:0 | gzip -1) >> ram.gz
timeout 590 qemu-system-x86_64 -m 4096 -cpu max -display none -serial file:console -nic none -no-reboot \
    -cdrom "$iso" -kernel linux -initrd ram.gz -append 'quiet console=ttyS0' || :
tail -c 4400 console | sed -E 's@https?://[^ ]+@[link omitted]@g' | tr -cd '[:print:]\n'
grep -q BYPASSER_APPS_OK console
