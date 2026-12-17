#!/bin/bash
# Produce an installed-system UKI on a trusted signing workstation, not the target.
set -euo pipefail
umask 077
if (( $# < 4 || $# > 5 )); then
    echo 'Usage: secure-boot.sh PRIVATE_KEY CERTIFICATE NEW_OUTPUT.EFI EXT4_UUID [LUKS_UUID]' >&2
    exit 2
fi
uuid='^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$'
[[ $4 =~ $uuid && ( $# == 4 || $5 =~ $uuid ) ]] || exit 2
src=$(cd "$(dirname "$0")/.." && pwd)
build=${UKI_BUILD_DIR:-$src/out}
args="quiet bypasser.desktop=1 bypasser.root=$4 bypasser.secure=1"
if (( $# == 5 )); then args+=" bypasser.luks=$5"; fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
ukify=${UKIFY:-/usr/lib/systemd/ukify}
"$ukify" build --linux="$build/iso/boot/linux" --initrd="$build/root.gz" \
    --os-release="@$src/root/etc/os-release" --cmdline="$args" \
    --secureboot-private-key="$1" --secureboot-certificate="$2" --output="$work/system.efi"
sbverify --cert "$2" "$work/system.efi"
(set -C; cat "$work/system.efi" > "$3")
