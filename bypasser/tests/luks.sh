#!/bin/bash
# Test a regular file only. Never create a device mapping or expose host disks.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
image=$work/volume
umask 077
truncate -s 32M "$image"
# Low-cost parameters are for this throwaway test key only.
printf '%s' 'fixture unlock' | /usr/sbin/cryptsetup luksFormat --batch-mode --type luks2 \
    --pbkdf argon2id --pbkdf-memory 32768 --pbkdf-parallel 1 --pbkdf-force-iterations 4 \
    --key-file=- "$image"
uuid=$(/usr/sbin/cryptsetup luksUUID "$image")
[[ ${#uuid} == 36 ]]
root=$PWD/out/early
# Private, disposable mounts for the early rescue environment. Never bind /dev.
sudo -n unshare --mount --pid --fork --net --mount-proc="$root/proc" \
    env -i PATH=/bin:/usr/bin:/usr/sbin:/sbin /bin/sh -ec '
        root=$1
        mount -t tmpfs -o nosuid,nodev,noexec,size=48m tmpfs "$root/run"
        mount -t tmpfs -o nosuid,noexec,size=1m tmpfs "$root/dev"
        for device in null random urandom zero; do
            touch "$root/dev/$device"
            mount --bind "/dev/$device" "$root/dev/$device"
        done
        install -o 1000 -g 1000 -m 600 "$2" "$root/run/volume"
        exec chroot --userspec=1000:1000 "$root" /bin/sh -es -- "$3"
    ' sh "$root" "$image" "$uuid" <<'INNER'
cryptsetup isLuks --type luks2 /run/volume
[ "$(cryptsetup luksUUID /run/volume)" = "$1" ]
check() {
    printf '%s' "$1" | cryptsetup open --type luks2 --test-passphrase --key-file=- /run/volume
}
check 'fixture unlock'
if check 'wrong'; then exit 1; else [ "$?" = 2 ]; fi
echo 'Early userspace recognised LUKS2 and rejected the wrong key.'
INNER
