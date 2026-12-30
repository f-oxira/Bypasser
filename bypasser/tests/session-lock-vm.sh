#!/bin/bash
# A networkless live VM; no host mounts, writable disks, or physical devices.
set -euo pipefail
cd "$(dirname "$0")/.."
src=$PWD
iso=$src/out/bypasser.iso
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
xorriso -osirrox on -indev "$iso" -extract /boot/linux linux -extract /boot/root.gz ram.gz
chmod u+w ram.gz
mkdir -p override/session-test
sed 's@exec switch_root /mnt /sbin/init@exec /bin/sh /probe.sh@' "$src/root/init" > override/init
chmod 755 override/init
cp "$src/root/usr/lib/bypasser/"{tools,manager,printing,recovery,permissions}.py override/session-test/
cp "$src/tests/session-lock-guest.py" override/session-test/guest.py
# Exercise this checkout's group mapping even when reusing an older ISO.
cp "$src/root/etc/group" override/session-test/group
# Compile the current Task Manager sampler; the guest ISO is intentionally older.
(cd "$src" && gcc -Wall -Wextra -Werror -Os -static tests/task-live-guest.c -o "$work/override/session-test/task-live-probe")
(cd "$src" && gcc -Wall -Wextra -Werror -Os -static tests/video-guard-guest.c -lcrypt -o "$work/override/session-test/video-guard-probe")
(cd "$src" && gcc -Wall -Wextra -Werror -Os -static tests/audio-interface-guest.c -lcrypt -o "$work/override/session-test/audio-interface-probe")
cat >override/probe.sh <<'PROBE'
set -e
/bin/busybox cp -r /session-test /mnt/
/bin/busybox cp /session-test/group /mnt/etc/group
/bin/busybox touch /mnt/session-lock-test
/bin/busybox cp /test-start /mnt/
exec switch_root /mnt /bin/sh /test-start
PROBE
cat >override/test-start <<'START'
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
/bin/busybox chmod 1777 /tmp
/session-test/video-guard-probe || echo 'Guest USB audio/video guard checks failed'
# Match the normal /etc/start desktop-group permissions without starting services.
for dev in /dev/snd/controlC* /dev/snd/pcm*p /dev/snd/pcm*c /dev/snd/timer; do
    [ -e "$dev" ] || continue
    /bin/busybox chgrp 1000 "$dev" && /bin/busybox chmod 660 "$dev"
done
/usr/bin/python3 -I -u /session-test/guest.py || echo 'Guest session-lock checks failed'
/session-test/audio-interface-probe || echo 'Guest USB audio interface checks failed'
/bin/busybox poweroff -f
START
(cd override && find . | cpio -o -H newc --owner=0:0 | gzip -1) >>ram.gz
timeout 420 qemu-system-x86_64 -m 2048 -cpu max -display none -serial file:console -nic none -no-reboot \
    -device qemu-xhci -device usb-tablet -audiodev driver=none,id=audio0 -device usb-audio,audiodev=audio0 -device intel-hda -device hda-duplex,audiodev=audio0 -cdrom "$iso" -kernel linux -initrd ram.gz -append 'quiet console=ttyS0' || :
tail -c 3000 console
if ! grep -q BYPASSER_SESSION_LOCK_OK console || ! grep -q BYPASSER_TASK_LIVE_OK console || ! grep -q BYPASSER_VIDEO_GUARD_OK console || ! grep -q BYPASSER_DRIVER_REPORT_OK console || ! grep -q BYPASSER_RECOVERY_CLI_OK console || ! grep -q BYPASSER_AUDIO_INTERFACE_OK console || ! grep -q BYPASSER_EMULATED_USB_PLAYBACK_OK console || ! grep -q BYPASSER_EMULATED_HDA_DUPLEX_OK console || ! grep -q BYPASSER_EMULATED_MIXER_STREAM_OK console || ! grep -q BYPASSER_EMULATED_MIXER_CONCURRENT_OK console || ! grep -q BYPASSER_EMULATED_SANDBOX_AUDIO_OK console; then
    # Surface guest diagnostics as check annotations for remote CI debugging.
    tail -n 30 console | tr -cd '\11\12\15\40-\176' | while IFS= read -r line; do
        printf '::error::VM probe: %s\n' "${line//%/percent}"
    done
    exit 1
fi
