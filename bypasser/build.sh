#!/bin/bash
set -Eeuo pipefail
trap 'echo "Build failed at build.sh line $LINENO" >&2' ERR
cd "$(dirname "$0")"
src=$PWD
mkdir -p out
cd out
for tool in dpkg-deb g++ ldd gcc make flex bison bc python3 curl grub-mkrescue grub-mkstandalone mformat xorriso mksquashfs; do
    command -v "$tool" >/dev/null || { echo "Missing: $tool" >&2; exit 1; }
done
jobs=${JOBS:-$(nproc)}
fetch() {
    local file=${1##*/}
    if [[ ! -f $file ]]; then
        if ! curl -fsSL --connect-timeout 20 --retry 2 "$1" -o "$file.part"; then
            # Only an exact copy of the pinned upstream archive is acceptable.
            [[ $file == busybox-1.38.0.tar.bz2 ]] || return 1
            curl -fsSL --connect-timeout 20 --retry 2 "https://sources.buildroot.net/busybox/$file" -o "$file.part"
        fi
        mv "$file.part" "$file"
    fi
}
fetch https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.tar.xz
fetch https://busybox.net/downloads/busybox-1.38.0.tar.bz2
fetch https://codeload.github.com/ip7z/7zip/tar.gz/refs/tags/25.01
fetch https://codeload.github.com/arkq/bluez-alsa/tar.gz/refs/tags/v4.3.1
sha512sum -c ../SHA512SUMS
for archive in linux-6.18.tar.xz busybox-1.38.0.tar.bz2; do
    [[ -d ${archive%.tar.*} ]] || tar xf "$archive"
done
rm -rf root iso early
mkdir -p root/{dev,proc,sys,tmp,run,root,var/log,mnt} iso/boot/grub
root=$PWD/root
mkdir -p root/opt/Discord root/bin root/var/lib/xkb
# Never unpack or run ldd against an unauthenticated rolling release.
if [[ -n ${DISCORD_SHA256:-} ]]; then
    [[ $DISCORD_SHA256 =~ ^[0-9a-fA-F]{64}$ ]] || exit 1
    if [[ ! -s Discord.tar.gz ]]; then
        curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 \
            'https://discord.com/api/download?platform=linux&format=tar.gz' -o Discord.part
        mv Discord.part Discord.tar.gz
    fi
    echo "$DISCORD_SHA256  Discord.tar.gz" | sha256sum -c -
    tar --no-same-owner --no-same-permissions --strip-components=1 -xzf Discord.tar.gz -C root/opt/Discord
    if [[ ! -x root/opt/Discord/Discord && -x root/opt/Discord/discord ]]; then
        ln -s discord root/opt/Discord/Discord
    fi
    test -x root/opt/Discord/Discord
else
    echo 'No pinned Discord digest. Using the pinned Brave web launcher.'
fi
# Extract the verified upstream AppImage once: no FUSE or runtime download.
fetch https://github.com/PrismLauncher/PrismLauncher/releases/download/12.0.0/PrismLauncher-Linux-x86_64.AppImage
prism=PrismLauncher-Linux-x86_64.AppImage
echo "272c0a3278a8035dd3fcee9dc124783cc27d4c8b9f820684704034b0786b6863  $prism" | sha256sum -c -
chmod +x "$prism"
(cd root/opt && "../../$prism" --appimage-extract >/dev/null && mv squashfs-root PrismLauncher)
test -x root/opt/PrismLauncher/AppRun
brave=brave-browser_1.101.63_amd64.deb
fetch "https://github.com/brave/brave-browser/releases/download/v1.101.63/$brave"
echo "8db33b1a10e22976d1f5fd5f10de43c9b9c8dc45a2de7fcd271e20e6de650396  $brave" | sha256sum -c -
# Extract the upstream payload only. Never run package maintainer scripts.
stage=$(mktemp -d)
dpkg-deb -x "$brave" "$stage"
cp -a "$stage/opt/brave.com" root/opt/
rm -rf "$stage"
chmod -R u-s,g-s root/opt/brave.com
test -x root/opt/brave.com/brave/brave
gcc -Os -Wall -Wextra -Werror ../discord.c -o root/bin/discord-display -lX11 -lXtst
# SBC-only A2DP playback; no desktop sound server or systemd dependency.
tar xf v4.3.1
(
    cd bluez-alsa-4.3.1
    autoreconf --install
    ./configure --prefix=/usr --sysconfdir=/etc --localstatedir=/var --enable-cli --disable-aplay
    make -j"$jobs"
    make DESTDIR="$root" install
    install -Dm644 LICENSE "$root/usr/share/licenses/bluealsa/LICENSE"
)
gcc -Os -Wall -Wextra -Werror -shared -fPIC -DPIC ../volume.c -o root/usr/lib/x86_64-linux-gnu/alsa-lib/libasound_module_pcm_bypasservol.so -lasound
gcc -Os -Wall -Wextra -Werror -DPIC ../tests/volume.c -lasound -o test-volume
./test-volume
python3 ../bundle.py "$root"
fetch https://files.pythonhosted.org/packages/d2/fc/c0a3f4c4eaa5a22fbef91713474666e13d0ea2a69c84532579490a9f2cc8/dbus_next-0.2.3-py3-none-any.whl
echo "58948f9aff9db08316734c0be2a120f6dc502124d9642f55e90ac82ffb16a18b  dbus_next-0.2.3-py3-none-any.whl" | sha256sum -c -
python3 -m zipfile -e dbus_next-0.2.3-py3-none-any.whl root/usr/lib/python3.12
PYTHONPATH="$PWD/dbus_next-0.2.3-py3-none-any.whl" python3 ../tests/agent.py
tar xf 25.01
seven=7zip-25.01/CPP/7zip/Bundles/Alone2
make -C "$seven" -f makefile.gcc -j"$jobs" LDFLAGS='-static -s'
mkdir -p root/bin root/usr/share/licenses/7zip
cp "$seven/_o/7zz" root/bin/
ln -s 7zz root/bin/7z
cp 7zip-25.01/DOC/{License,copying}.txt root/usr/share/licenses/7zip/
(
    cd busybox-1.38.0
    make defconfig
    sed -i 's/^# CONFIG_STATIC is not set/CONFIG_STATIC=y/;s/^CONFIG_TC=y/# CONFIG_TC is not set/' .config
    make -j"$jobs"
    make CONFIG_PREFIX="$root" install
)
cp -a ../root/. root/
find root/usr/lib/bypasser -type d -name __pycache__ -prune -exec rm -rf -- {} +
python3 ../software/build.py root/usr/share/bpm
(cd "$src" && gcc -static -Os -Wall -Wextra -s desk.c -o "$root/bin/desk")
gcc -static -Os -Wall -Wextra -s "$src/gate.c" -lcrypt -o root/bin/gate
gcc -static -Os -Wall -Wextra -s '-DACCOUNT_DIR="/accounts"' "$src/gate.c" -lcrypt -o root/usr/lib/bypasser/slot-gate
printf 'ext4-v1\n' > root/etc/bypasser-slot-abi
rm -f root/etc/bypasser-dual-root
if [[ ${BYPASSER_DUAL_ROOT:-false} == true ]]; then
    [[ -n ${RELEASE_PUBLIC_KEY:-} && $(stat -c %s "$RELEASE_PUBLIC_KEY") == 32 ]] || { echo 'Dual-root builds require a trusted release public key.'; exit 1; }
    git rev-parse --verify HEAD > root/etc/bypasser-dual-root
fi
gcc -static -Os -Wall -Wextra -s "$src/hotkeys.c" -o root/bin/hotkeys
mkdir -p root/home
chmod 700 root/root
chmod 600 root/etc/shadow
ln -s /proc/mounts root/etc/mtab
# Keep the desktop payload outside the GRUB initrd address window.
mkdir -p early/{dev,proc,sys,run,mnt,bin,base,cow,media} root/live
cp root/bin/busybox early/bin/
for app in sh mount umount sha256sum mkdir chroot cat seq findfs blkid sleep switch_root; do
    ln -s busybox "early/bin/$app"
done
cp root/init early/init
gcc -static -Os -s -Wall -Werror ../security/firmware-state.c -o early/bin/firmware-state
python3 ../security/early.py root early
install -Dm644 ../security/sign.py root/usr/lib/bypasser/sign.py
if [[ -n ${RELEASE_PUBLIC_KEY:-} ]]; then
    install -Dm644 "$RELEASE_PUBLIC_KEY" root/etc/bypasser/release.pub
fi
if [[ -n ${BPM_PUBLIC_KEY:-} ]]; then
    install -Dm644 "$BPM_PUBLIC_KEY" root/etc/bypasser/catalogue.pub
fi
# Firmware must be available before userspace for built-in PCI/USB drivers.
if [[ ${FIRMWARE_DIR:-/lib/firmware} != none ]]; then
    python3 ../firmware.py "${FIRMWARE_DIR:-/lib/firmware}" root
    mkdir -p early/lib
    cp -a root/lib/firmware early/lib/
fi
# No set-ID files or world-writable paths in the immutable image.
find root -type f -exec chmod u-s,g-s,o-w {} +
find root -type d -exec chmod u-s,g-s,o-w {} +
python3 ../security/audit.py root
if [[ ${USERSPACE_ONLY:-false} == true ]]; then
    echo 'Userspace staged. Kernel and ISO not requested.'
    exit 0
fi
(
    cd linux-6.18
    make x86_64_defconfig
    scripts/config -d MODULES -d DEBUG_INFO -e DEVTMPFS -e BLK_DEV_INITRD -e RD_GZIP \
        -e IP_ADVANCED_ROUTER -e IP_MULTIPLE_TABLES -e IPV6 -e IPV6_MULTIPLE_TABLES -e NETDEVICES -e NET_CORE -e WIREGUARD -e NETFILTER -e NETFILTER_ADVANCED -e NF_CONNTRACK -e NF_TABLES -e NF_TABLES_INET -e NFT_CT -e NFT_COUNTER \
        -e BLK_DEV_DM -e DM_CRYPT -e CRYPTO_AES -e CRYPTO_XTS -e CRYPTO_SHA256 -e CRYPTO_SHA512 -e CRYPTO_USER_API_SKCIPHER -e CRYPTO_USER_API_HASH -e KEYS -e EFI_STUB -e EFIVAR_FS \
        -e NAMESPACES -e USER_NS -e PID_NS -e NET_NS -e IPC_NS -e SECCOMP -e INPUT_EVDEV -e INPUT_MOUSEDEV -e MOUSE_PS2 -e USB_HID -e DRM -e DRM_BOCHS -e DRM_FBDEV_EMULATION -e FB -e FRAMEBUFFER_CONSOLE \
        -e RFKILL -e BT -e BT_BREDR -e BT_LE -e BT_HCIBTUSB -e BT_HIDP -e UHID -e HID_GENERIC \
        -e ISO9660_FS -e SCSI -e BLK_DEV_SR -e ATA -e ATA_PIIX -e SATA_AHCI -e SQUASHFS -e SQUASHFS_ZSTD -e BLK_DEV_LOOP -e OVERLAY_FS -e TMPFS -e TMPFS_XATTR \
        -e FW_LOADER -e FW_LOADER_COMPRESS -e FW_LOADER_COMPRESS_XZ -e FW_LOADER_COMPRESS_ZSTD \
        -e WLAN_VENDOR_INTEL -e IWLWIFI -e IWLMVM -e IWLDVM -e IWLMLD \
        -e WLAN_VENDOR_MEDIATEK -e MT7921E -e MT7921U -e WLAN_VENDOR_REALTEK -e RTW88 \
        -e RTW88_8822BE -e RTW88_8822CE -e RTW88_8821CE -e RTW88_8723DE -e RTW88_8822BU -e RTW88_8822CU \
        -e ATH9K_HTC -e BT_HCIBTUSB_RTL -e BT_HCIBTUSB_MTK -e BT_HCIBTUSB_BCM \
        -e USB_XHCI_HCD -e USB_XHCI_PCI -e USB_STORAGE -e USB_UAS -e BLK_DEV_SD \
        -e WIRELESS -e WLAN -e CFG80211 -e MAC80211 -e WLAN_VENDOR_ATH -e ATH9K -e ATH9K_PCI \
        -e VIRTIO_PCI -e VIRTIO_NET -e E1000 -e E1000E -e R8169 -e USB_NET_DRIVERS -e USB_RTL8152 -e SERIAL_8250_CONSOLE \
        -e MEDIA_SUPPORT -e MEDIA_SUPPORT_FILTER -e MEDIA_CAMERA_SUPPORT -e MEDIA_USB_SUPPORT -e VIDEO_DEV -e USB_VIDEO_CLASS \
        -e POWER_SUPPLY -e ACPI_AC -e ACPI_BATTERY -e BACKLIGHT_CLASS_DEVICE -e ACPI_VIDEO -e SOUND -e SND -e SND_PCI -e SND_HDA_INTEL -e SND_HDA_CODEC_REALTEK -e SND_USB_AUDIO \
        -e FANOTIFY -e FANOTIFY_ACCESS_PERMISSIONS -e EXT4_FS -e VFAT_FS -e NLS_CODEPAGE_437 -e NLS_ISO8859_1 -e VIRTIO_BLK -e BLK_DEV_NVME
    make olddefconfig
    for feature in WIREGUARD FANOTIFY_ACCESS_PERMISSIONS ISO9660_FS BLK_DEV_SR ATA_PIIX NF_TABLES_INET NFT_CT DM_CRYPT CRYPTO_XTS EFI_STUB EFIVAR_FS OVERLAY_FS TMPFS_XATTR BLK_DEV_LOOP SQUASHFS_ZSTD BT_HCIBTUSB ATH9K IWLMVM MT7921E RTW88_8822CE FW_LOADER_COMPRESS_ZSTD; do
        grep -qx "CONFIG_$feature=y" .config || { echo "Kernel option missing: $feature"; exit 1; }
    done
    make -j"$jobs" bzImage
    cp arch/x86/boot/bzImage ../iso/boot/linux
)
mkdir -p iso/live/base
cp iso/boot/linux iso/live/
config="bypasser-$(tr -d '-' </proc/sys/kernel/random/uuid).cfg"
../security/make-efi.sh "$config" iso/live/BOOTX64.EFI
printf '%s\n' "$config" > root/etc/bypasser-boot-config
mksquashfs root iso/live/system.sfs -comp zstd -b 256K -noappend -all-root -no-progress -processors "$jobs"
du -sk --apparent-size root iso/live/system.sfs | awk '{total+=$1} END {print total + 262144}' > iso/live/required-kib
(cd iso/live && sha256sum system.sfs) > early/factory.sha256
rm -f early/live.sha256
python3 ../pack.py early > root.gz
cp root.gz iso/live/
(cd iso/live && sha256sum system.sfs linux root.gz BOOTX64.EFI required-kib) > early/live.sha256
python3 ../pack.py early > iso/boot/root.gz
if (( $(stat -c %s iso/boot/root.gz) > 512*1024*1024 )); then
    echo 'Live initrd exceeds the 512 MiB boot budget.' >&2
    exit 1
fi
cp ../grub.cfg iso/boot/grub/
grub-mkrescue -o bypasser.iso iso
python3 ../release.py package
