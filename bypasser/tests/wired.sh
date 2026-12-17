#!/bin/bash
# Run as root inside a fresh mount, PID and network namespace only.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $$ == 1 && $(ip -o link show | wc -l) == 1 ]] || exit 1
mount --make-rprivate /
mount -t sysfs sysfs /sys
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for app in udhcpc udhcpd ip; do ln -s "$(command -v busybox)" "$work/$app"; done
sed -e "s|/run/firewall-ready|$work/ready|g;s|/run/bypasser-wired|$work/state|g;s|/etc/resolv.conf|$work/resolver|g;s|/etc/wired-lease|$work/hook|g" root/bin/wired > "$work/wired"
sed -e "s|/run/bypasser-wired|$work/state|g;s|/etc/resolv.conf|$work/resolver|g;s|^#!/bin/sh|#!$(command -v busybox) sh|" root/etc/wired-lease > "$work/hook"
chmod +x "$work/hook"
ip link add client0 type veth peer name server0
ip link set server0 up
ip addr add 192.0.2.1/24 dev server0
cat > "$work/server.conf" <<CFG
interface server0
start 192.0.2.20
end 192.0.2.25
max_leases 6
lease_file $work/leases
pidfile $work/server.pid
option subnet 255.255.255.0
option router 192.0.2.1
option dns 192.0.2.2
CFG
touch "$work/leases"
echo 'nameserver 192.0.2.99' > "$work/resolver"
export PATH="$work:$PATH"
udhcpd -f "$work/server.conf" &
server=$!
trap 'kill "$server" 2>/dev/null || :; rm -rf "$work"' EXIT
chmod 600 "$work/resolver"
umask 077
if busybox sh "$work/wired" up client0; then exit 1; fi
touch "$work/ready"
busybox sh "$work/wired" up client0
[[ $(stat -c %a "$work/resolver") == 644 ]]
ip -4 route show | grep 'default via 192.0.2.1 dev client0'
grep -Fx 'nameserver 192.0.2.2' "$work/resolver"
# Renew the same address with a DNS change, then reject a malformed event.
lease() {
    interface=client0 ip=192.0.2.20 mask=24 router="$1" dns=192.0.2.3 "$work/hook" renew
}
lease 192.0.2.1
if lease 999.0.0.1; then exit 1; fi
grep -Fx 'nameserver 192.0.2.3' "$work/resolver"
busybox sh "$work/wired" down
[[ $(stat -c %a "$work/resolver") == 600 ]]
grep -Fx 'nameserver 192.0.2.99' "$work/resolver"
if ip -4 addr show dev client0 | grep 'inet '; then exit 1; fi
if ip -4 route show | grep '^default '; then exit 1; fi
test ! -e "$work/state"
echo 'DHCP, routing, DNS and disconnect passed.'
