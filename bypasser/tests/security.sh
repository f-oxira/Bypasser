#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sign() { "${PYTHON:-python3}" -B security/sign.py "$@"; }
sign generate "$work/key"
printf 'sample update' > "$work/image"
sign sign "$work/key" release "$work/image"
sign verify "$work/key.pub" release -- "$work/image"
if sign verify "$work/key.pub" catalogue "$work/image" 2>/dev/null; then exit 1; fi
echo x >> "$work/image"
if sign verify "$work/key.pub" release "$work/image" 2>/dev/null; then exit 1; fi
if security/secure-boot.sh a b c 'not-a-uuid'; then exit 1; fi
for file in root/bin/{firewall,wired,wifi,install-bypasser} root/init root/etc/start; do busybox sh -n "$file"; done
echo 'Signature tampering, domain separation and boot argument checks passed.'
fixture=$work/rootfs
mkdir -p "$fixture"/{bin,etc,root,usr/bin,usr/sbin}
cp root/etc/shadow "$fixture/etc/"
chmod 600 "$fixture/etc/shadow"
chmod 700 "$fixture/root"
for tool in bin/firewall usr/sbin/nft usr/sbin/cryptsetup usr/bin/bwrap; do
    touch "$fixture/$tool"
    chmod 755 "$fixture/$tool"
done
python3 security/audit.py "$fixture"
chmod 4755 "$fixture/bin/firewall"
if python3 security/audit.py "$fixture" 2>/dev/null; then exit 1; fi
# Use a disposable key outside the artifact, just as an offline signer would.
release=$work/candidate
mkdir "$release"
printf 'test ISO data' > "$release/bypasser.iso"
python3 release.py package "$release"
revision=$(git rev-parse HEAD)
candidate() { "${PYTHON:-python3}" -B security/candidate.py "$@"; }
candidate sign "$work/key" "$release" "$revision"
candidate verify "$work/key.pub" "$release" "$revision"
sign generate "$work/publisher"
"${PYTHON:-python3}" -I software/release.py sign "$work/apps" "$work/publisher"
assemble() {
    "${PYTHON:-python3}" -I security/release_set.py "$release" "$work/apps" "$work/output" \
        "$work/key.pub" "$1" "$revision" "$2"
}
tag=v$(sed -n 's/^VERSION_ID=//p' root/etc/os-release)
if assemble "$work/key.pub" "$tag" 2>/dev/null; then exit 1; fi
if assemble "$work/publisher.pub" 'v0.0.0' 2>/dev/null; then exit 1; fi
ln -s "$work/publisher" "$work/apps/extra"
if assemble "$work/publisher.pub" "$tag" 2>/dev/null; then exit 1; fi
rm "$work/apps/extra"
test ! -e "$work/output"
assemble "$work/publisher.pub" "$tag"
test -s "$work/output/bypasser.iso.sig" && test -s "$work/output/index.json.sig"
test -s "$work/output/calculator.zip" && test ! -e "$work/output/publisher"
if assemble "$work/publisher.pub" "$tag" 2>/dev/null; then exit 1; fi
echo 'Combined GitHub asset set, separate keys, tag and symlink guards passed.'
if candidate verify "$work/key.pub" "$release" "$(printf '%040d' 0)" 2>/dev/null; then exit 1; fi
if sign verify "$work/key.pub" release "$release/SHA512SUMS" 2>/dev/null; then exit 1; fi
if python3 release.py package "$release" 2>/dev/null; then exit 1; fi
printf ' ' >> "$release/release.json"
(cd "$release" && sha512sum bypasser.iso release.json > SHA512SUMS)
python3 release.py verify "$release"
if candidate verify "$work/key.pub" "$release" "$revision" 2>/dev/null; then exit 1; fi
echo 'Release directory signatures, revision pinning and metadata tampering checks passed.'
