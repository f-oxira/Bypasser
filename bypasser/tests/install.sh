#!/bin/bash
# No physical devices, mounts or host password file. Requires static BusyBox.
set -Eeuo pipefail
trap 'echo "Installer fixture failed at line $LINENO" >&2' ERR
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'sudo -n rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp"/{bin,dev,run,live,proc/self,sys/class/block,sys/mock/disk,source/home,source/dev}
cp "$(command -v busybox)" "$tmp/bin/"
for app in sh rm mktemp mkdir stty rmdir cat dirname realpath awk ls tr grep sed gzip cpio chown chmod chpasswd touch cp sha256sum; do
    ln -s busybox "$tmp/bin/$app"
done
cp -a root/. "$tmp/source/"
echo bypasser-0123456789abcdef0123456789abcdef.cfg > "$tmp/source/etc/bypasser-boot-config"
python3 pack.py "$tmp/source" > "$tmp/live/root.gz"
mv "$tmp/source" "$tmp/live/base"
echo 2097152 > "$tmp/live/required-kib"
# BusyBox can prefer compiled-in applets over PATH (notably df on Ubuntu).
# Point disk operations explicitly at the fixture scripts in the chroot.
sed -E 's/\[ -b /[ -f /; s@\b(mount|umount|blkid|sync|df|findfs)\b@/bin/\1@g' root/bin/install-bypasser > "$tmp/bin/test-install"
chmod +x "$tmp/bin/test-install"
for n in 1 2; do
    mkdir "$tmp/sys/mock/disk/vda$n"
    echo 3145728 > "$tmp/sys/mock/disk/vda$n/size"
    echo "8:$n" > "$tmp/sys/mock/disk/vda$n/dev"
    touch "$tmp/dev/vda$n" "$tmp/sys/mock/disk/vda$n/partition"
    ln -s "/sys/mock/disk/vda$n" "$tmp/sys/class/block/vda$n"
done
touch "$tmp/proc/self/mountinfo" "$tmp/dev/null" "$tmp/live/linux"
echo fixture > "$tmp/live/system.sfs"
echo test > "$tmp/live/BOOTX64.EFI"
cat > "$tmp/bin/stub" <<'STUB'
#!/bin/sh
case ${0##*/} in
  blkid) echo '/dev/vda2: UUID="12345678-1234-1234-1234-123456789abc" TYPE="ext4"';;
  findfs) echo /dev/vda2;;
  df) echo 'Filesystem Size Used Free'; echo 'device 4000000 10 3999990';;
  mount) case "$*" in *remount*) touch /writes;; *ext4*) [ ! -e /dirty ] || touch "$6/.hidden";; esac;;
  desk) if [ "$3" = "1 / 4   EFI" ]; then echo "$5" > /efi-options; fi
        if [ "$2" = message ]; then echo "$3: $4" >&2; exit 0; fi; IFS= read -r a || exit 2; echo "$a";;
esac
STUB
chmod +x "$tmp/bin/stub"
for app in mount umount sync blkid findfs df desk; do ln -s stub "$tmp/bin/$app"; done
run() {
    printf '%s\n' vda2 vda1 alex 'Test pass 1234' 'Test pass 1234' "$1" | sudo -n env PATH=/bin:/usr/sbin /usr/sbin/chroot "$tmp" /bin/test-install --gui
}
mkdir -p "$tmp/usr/sbin"
cat > "$tmp/usr/sbin/cryptsetup" <<'STUB'
#!/bin/sh
case $1 in
  isLuks) [ -f /encrypted ];;
  luksUUID) echo abcdef12-1234-1234-1234-123456789abc;;
  open) [ "$(cat)" = 'test unlock' ] && touch /opened;;
  close) touch /closed;;
  *) exit 1;;
esac
STUB
chmod +x "$tmp/usr/sbin/cryptsetup"
echo 1 > "$tmp/sys/mock/disk/vda2/ro"
if run 'INSTALL vda2 vda1'; then exit 1; fi
[ ! -e "$tmp/writes" ]
echo 0 > "$tmp/sys/mock/disk/vda2/ro"
mkdir -p "$tmp/sys/mock/disk/vda1/holders/dm-0"
if run 'INSTALL vda2 vda1'; then exit 1; fi
[ ! -e "$tmp/writes" ]
rmdir "$tmp/sys/mock/disk/vda1/holders/dm-0"
touch "$tmp/encrypted"
encrypted() {
    printf '%s\n' vda2 vda1 "$1" alex 'Test pass 1234' 'Test pass 1234' 'INSTALL vda2 vda1' |
        sudo -n env PATH=/bin:/usr/sbin /usr/sbin/chroot "$tmp" /bin/test-install --gui
}
if encrypted wrong; then exit 1; fi
[ ! -e "$tmp/writes" ] && [ ! -e "$tmp/opened" ] || exit 1
encrypted 'test unlock'
grep -Eq '^vda1:1536 *$' "$tmp/efi-options"
[ -e "$tmp/opened" ] && [ -e "$tmp/closed" ] || exit 1
sudo -n sh -ec '
    cfg=$(echo "$1"/run/setup.*/efi/EFI/BOOT/bypasser-0123456789abcdef0123456789abcdef.cfg)
    test "$(grep -c "bypasser.luks=abcdef12-1234-1234-1234-123456789abc" "$cfg")" = 2
    test "$(grep -c "linux /EFI/BOOT/linux quiet" "$cfg")" = 2
    test "$(grep -c "initrd /EFI/BOOT/root.gz" "$cfg")" = 2
    grep -q "bypasser.recovery=1" "$cfg"
    grep -q "bypasser.desktop=1" "$cfg"
    ! grep -q "test unlock" "$1"/run/setup.*/efi/EFI/BOOT/bypasser-0123456789abcdef0123456789abcdef.cfg
    rm -rf "$1"/run/setup.* "$1/writes"
' sh "$tmp"
rm "$tmp/encrypted"
echo 'Mock LUKS rejection, passphrase pipe, mapping cleanup and UUID checks passed.'
touch "$tmp/dirty"
if run 'INSTALL vda2 vda1'; then exit 1; fi
[ ! -e "$tmp/writes" ]
rm "$tmp/dirty"
echo 5000000 > "$tmp/live/required-kib"
if run 'INSTALL vda2 vda1'; then exit 1; fi
[ ! -e "$tmp/writes" ]
echo 2097152 > "$tmp/live/required-kib"
if run 'INSTALL vda1 vda2'; then exit 1; fi
[ ! -e "$tmp/writes" ]
run 'INSTALL vda2 vda1'
sudo -n sh -ec '
    set -- "$1"/run/setup.*/system/etc/installed
    cd "${1%/etc/installed}"
    test -f etc/installed
    test -f etc/factory-available
    test "$(stat -c %a .factory)" = 700
    test "$(stat -c %a .factory/system.sfs)" = 600
    echo "$(cat .factory/sha256)  .factory/system.sfs" | sha256sum -c -
    grep -q "^alex:x:1000:1000:" etc/passwd
    grep -Fq "alex:\$6\$" etc/shadow
    test "$(stat -c %u home/alex)" = 1000
    grep -q "bypasser.root=12345678-1234-1234-1234-123456789abc" ../efi/EFI/BOOT/bypasser-0123456789abcdef0123456789abcdef.cfg
' sh "$tmp"
echo 'Mock install, hidden file refusal, confirmation, hash, ownership and EFI checks passed.'
# Run the session in the installed test tree. Use a new pseudo-tty, never
# the developer's terminal, as the supervisor changes ownership on sign-in.
cat > "$tmp/mock-wired" <<'SH'
#!/bin/sh
case "$1:$2" in up:eth0|down:) exit 0;; *) exit 1;; esac
SH
cat > "$tmp/mock-radio" <<'SH'
#!/bin/sh
[ "$#" = 1 ] && [ "$1" = --gui ] && [ "$HOME" = /root ] && [ -z "${BYPASSER_GATE:-}" ] || exit 1
: > "/run/${0##*/}.called"
SH
cat > "$tmp/mock-nft" <<'SH'
#!/bin/sh
[ "$*" = 'list table inet bypasser' ] && [ -f /run/table-present ]
SH
chmod +x "$tmp/mock-nft"
chmod +x "$tmp/mock-wired" "$tmp/mock-radio"
gcc -static -Wall -Wextra -Werror -Os tests/gate.c -lcrypt -o "$tmp/check-gate"
gcc -static -Wall -Wextra -Werror -Os tests/seat.c -o "$tmp/check-seat"
sudo -n sh -ec '
    base=$1
    set -- "$1"/run/setup.*/system/etc/installed
    system=${1%/etc/installed}
    cd "$system"
    chmod 755 .
    mkdir -p proc dev sys/class/rfkill sys/bus/usb/devices
    touch dev/null
    mkdir -p usr/sbin
    cp "$base/mock-nft" usr/sbin/nft
    cp "$base/mock-wired" bin/wired
    cp "$base/mock-radio" bin/wifi
    cp "$base/mock-radio" bin/bluetooth
    mkdir -p run
    echo bypasser.desktop=1 >proc/cmdline
    cp "$base/bin/busybox" bin/busybox
    for cmd in sh mkdir grep; do ln -s busybox "bin/$cmd"; done
    cp "$base/check-seat" bin/desk
    exec "$base/check-gate" "$system"
' sh "$tmp"
# A recovery login must stop before graphical launch and subscribed network jobs.
system=$(sudo -n sh -ec 'set -- "$1"/run/setup.*/system/etc/installed; echo "${1%/etc/installed}"' sh "$tmp")
sudo -n touch "$system/run/recovery-mode"
sudo -n mkdir -p "$system/home/alex/.local/share/bpm/.automatic"
printf 'echo READY; exit\n' | sudo -n env HOME=/home/alex /usr/sbin/chroot --userspec=1000:1000 "$system" /bin/workspace > "$tmp/console" 2>&1
grep -q 'Bypasser recovery' "$tmp/console"
grep -q READY "$tmp/console"
echo 'Recovery console opened without starting the desktop.'
