#!/bin/bash
# Use a disposable chroot; never inspect or mount real devices.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'sudo -n rm -rf -- "$work"' EXIT
mkdir -p "$work"/{bin,dev,media/live}
cp "$(command -v busybox)" "$work/bin"
for app in sh seq sha256sum; do ln -s busybox "$work/bin/$app"; done
touch "$work/dev/sr0"
{
    echo 'mount() { return 0; }; umount() { echo rejected; }; sleep() { :; }'
    sed -n '/^find_media() {/,/^}/p' root/init | sed 's/\[ -b /[ -f /'
    echo 'find_media'
} > "$work/check"
files=(system.sfs linux root.gz BOOTX64.EFI required-kib)
for file in "${files[@]}"; do echo fixture > "$work/media/live/$file"; done
(cd "$work/media/live" && sha256sum "${files[@]}") > "$work/live.sha256"
check() { sudo -n env PATH=/bin /usr/sbin/chroot "$work" /bin/sh /check; }
check
for file in "${files[@]}"; do
    echo changed > "$work/media/live/$file"
    if check >/dev/null 2>&1; then echo "Accepted altered $file"; exit 1; fi
    echo fixture > "$work/media/live/$file"
done
rm "$work/dev/sr0"
if check; then exit 1; fi
echo 'Live media verification, corruption and missing device checks passed.'
# Compile the real reader with only the mount calls replaced in the chroot.
mkdir -p "$work/sys/firmware/efi/efivars"
sed -e 's/if (mount(.*)) {/if (0) {/' -e 's/if (umount(VARS))/if (0)/' security/firmware-state.c > "$work/state.c"
gcc -Os -Wall -Werror -static "$work/state.c" -o "$work/bin/firmware-state"
echo 'exec /bin/firmware-state' > "$work/check"
vars=$work/sys/firmware/efi/efivars
guid=8be4df61-93ca-11d2-aa0d-00e098032b8c
boot=$vars/SecureBoot-$guid
setup=$vars/SetupMode-$guid
printf '\006\0\0\0\001' > "$boot"
printf '\006\0\0\0\0' > "$setup"
check
cp "$boot" "$setup"
if check; then exit 1; fi
printf '\006\0\0\0\0' > "$setup"
cp "$setup" "$boot"
if check; then exit 1; fi
printf '\006\0\0\0\001\0' > "$boot"
if check; then exit 1; fi
rm "$boot"
if check 2>/dev/null; then exit 1; fi
echo 'Active, disabled, setup, malformed and missing EFI variable checks passed.'
