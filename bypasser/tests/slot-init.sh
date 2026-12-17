#!/bin/sh
# Disposable UEFI VM only. No installed disk or writable host mounts.
set -eu
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
exec >/dev/ttyS0 2>&1
echo "Checking disposable encrypted profile"
for i in $(seq 20); do
    if [ -b /dev/vda ] && [ -b /dev/vdb ] && [ -b /dev/vdc ] && [ -b /dev/vdd ]; then break; fi
    sleep 1
done
profile=
baseline=
trial=
state=
for disk in vda vdb vdc vdd; do
    case "$(cat /sys/class/block/$disk/serial)" in
        BypasserStateTest) state=$disk ;;
        BypasserProfileTest) profile=$disk ;;
        BypasserSystemA) baseline=$disk ;;
        BypasserSystemB) trial=$disk ;;
    esac
done
[ -n "$profile" ] && [ -n "$baseline" ] && [ -n "$trial" ] && [ -n "$state" ] || exit 1
[ "$(cat /sys/class/block/$baseline/ro)" = 1 ]
[ "$(cat /sys/class/block/$trial/ro)" = 1 ]
[ "$(cat /sys/class/block/$profile/ro)" = 0 ]
[ "$(cat /sys/class/block/$state/ro)" = 0 ]
[ "$(cat /sys/class/block/${state}2/size)" = 65536 ]
# Run the selector from the trusted baseline before mounting the chosen root.
mount -t squashfs -o ro /dev/$baseline /base
mount -t ext4 -o nodev,nosuid,noexec /dev/${state}2 /media
mount -o bind /media /base/mnt
mount -o bind /dev /base/dev
/bin/busybox chown 0:0 /media/private
/bin/busybox chmod 700 /media/private
kernel=
for arg in $(cat /proc/cmdline); do
    case "$arg" in bypasser.kernel=A|bypasser.kernel=B) kernel=${arg#*=} ;; esac
done
[ -n "$kernel" ]
# The fixture counter selects faults only, never a root or kernel.
step=$(cat /media/private/fixture-step)
case "$step" in
    early)
        [ "$kernel" = B ]
        echo 0 >/media/private/fixture-step
        /bin/busybox sync
        echo 'INTERRUPTED BEFORE SELECTION'
        /bin/busybox poweroff -f
        exit 1 ;;
    0|1|2|3|4) ;;
    *) exit 1 ;;
esac
echo $((step+1)) >/media/private/fixture-step
/bin/busybox sync
/bin/busybox chroot /base /usr/bin/python3 -I - "$kernel" </selector.py >/running-slot
/bin/busybox umount /base/dev
/bin/busybox umount /base/mnt
/bin/busybox umount /base
case "$(cat /running-slot)" in
    *'"slot": "A"'*) system=$baseline; kernel=A ;;
    *'"slot": "B"'*) system=$trial; kernel=B ;;
    *) exit 1 ;;
esac
case " $(cat /proc/cmdline) " in
    *" bypasser.kernel=$kernel "*) ;;
    *) echo 'Kernel and root mismatch'; exit 1 ;;
esac
echo "Selected $(cat /running-slot)"
mount -t squashfs -o ro /dev/$system /base
mount -t tmpfs -o mode=0700 tmpfs /cow
mkdir /cow/upper /cow/work
mount -t overlay -o lowerdir=/base,upperdir=/cow/upper,workdir=/cow/work overlay /mnt
for fs in dev sys proc; do mount -o bind /$fs /mnt/$fs; done
mkdir /mnt/boot-state
mount -o move /media /mnt/boot-state
/bin/busybox cp /running-slot /mnt/etc/bypasser-running-slot
/bin/busybox cp /slot-map /mnt/etc/bypasser-slot-map
/bin/busybox cp /recovery.py /mnt/usr/lib/bypasser/recovery.py
/bin/busybox cp /boot_slots.py /mnt/usr/lib/bypasser/boot_slots.py
# Never silently create
# an empty replacement home if the expected volume is missing.
[ "$(cat /sys/class/block/$profile/serial)" = BypasserProfileTest ]
[ "$(cat /sys/class/block/$profile/size)" = 524288 ]
crypt=/usr/sbin/cryptsetup
if [ "$step" = 0 ]; then
    [ ! -e /sys/class/block/$profile/${profile}1 ]
    [ "$(sha256sum /dev/$profile)" = "a6d72ac7690f53be6ae46ba88506bd97302a093f7108472bd9efc3cefda06484  /dev/$profile" ]
    echo "Blank test image verified"
    "$crypt" luksFormat --batch-mode --type luks2 --pbkdf argon2id --pbkdf-memory 65536 --pbkdf-parallel 1 --pbkdf-force-iterations 4 --key-file /profile-key /dev/$profile
fi
"$crypt" open --type luks2 --key-file /profile-key /dev/$profile profile-test
if [ "$step" = 0 ]; then
    /bin/busybox chroot /mnt /usr/sbin/mke2fs -q -t ext4 /dev/mapper/profile-test
fi
mount -t ext4 -o nodev,nosuid /dev/mapper/profile-test /media
if [ "$step" = 0 ]; then
    mkdir /media/accounts /media/home /media/home/alex
    /bin/busybox chmod 700 /media/accounts /media/home/alex
    /bin/busybox chown 1000:1000 /media/home/alex
    /bin/busybox cp /initial-shadow /media/accounts/shadow
    /bin/busybox chmod 600 /media/accounts/shadow
fi
[ -s /media/accounts/shadow ]
mkdir /mnt/accounts
mount -o bind /media/accounts /mnt/accounts
/bin/busybox cp /slot-gate /mnt/bin/gate
/bin/busybox cp /slot-desk /mnt/bin/desk
/bin/busybox cp /slot-start /mnt/etc/start
echo "$step" >/mnt/fixture-step
if [ "$step" = 1 ]; then
    /bin/busybox cp /mnt/bin/workspace /mnt/bin/real-workspace
    /bin/busybox cp /change-test /mnt/bin/workspace
fi
mount -o bind /media/home /mnt/home
echo 'alex:x:1000:1000:Test user:/home/alex:/bin/workspace' >> /mnt/etc/passwd
/bin/busybox chmod 600 /mnt/etc/shadow
/bin/busybox touch /mnt/etc/installed
/bin/busybox cp /check-home.py /mnt/check-home.py
/bin/busybox cp /start-test /mnt/start-test
if [ "$step" = 2 ] && [ -f /saved-tag ]; then
    [ "$(cat /sys/class/block/vde/serial)" = BypasserSavedTest ]
    [ "$(cat /sys/class/block/vde/ro)" = 1 ]
    cache=/mnt/home/alex/.local/share/bypasser-updates
    tag=$(cat /saved-tag)
    mkdir "$cache" "$cache/$tag"
    printf "%s" "${tag#v}" >"$cache/highest"
    /bin/busybox chown -R 1000:1000 "$cache"
    mount -t ext4 -o ro,noload,nosuid,nodev,noexec /dev/vde "$cache/$tag"
    mkdir -p /mnt/etc/bypasser
    /bin/busybox cp /release.pub /mnt/etc/bypasser/release.pub
    /bin/busybox chmod 644 /mnt/etc/bypasser/release.pub
    /bin/busybox chmod 755 /mnt/etc/bypasser
    /bin/busybox cp /updater.py /update_manager.py /mnt/usr/lib/bypasser/
fi
echo 'Profile ready'
exec >/dev/console 2>&1
exec switch_root /mnt /bin/sh /start-test
