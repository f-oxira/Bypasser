#!/bin/sh
set -eux
trap "poweroff -f" EXIT
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /run
mount -t devtmpfs devtmpfs /dev || test -c /dev/null
mount -t ext4 /dev/vdb /mnt
db=/home/test/.local/share/bypasser-shield/definitions
mkdir -p "$db"
printf '#!/bin/sh\necho permitted\n' >/home/test/good
printf '#!/bin/sh\ntouch /tmp/unexpected\n' >/home/test/flagged
chmod 755 /home/test/good /home/test/flagged
hash=$(sha256sum /home/test/flagged)
echo "${hash%% *}:$(wc -c </home/test/flagged):Shield.Fixture" > "$db/test.hsb"
printf 'print("clean module")\n' >/home/test/clean.py
printf 'open("/tmp/unexpected", "w").close()\n' >/home/test/blocked.py
hash=$(sha256sum /home/test/blocked.py)
echo "${hash%% *}:$(wc -c </home/test/blocked.py):Shield.Module" >> "$db/test.hsb"
cp /home/test/flagged /home/test/source.sh
# mkfs -d preserves the unprivileged CI builder owner; match installed /home.
chown 0:0 /home
chmod 755 /home
chmod 700 /home/test
chown -R 1000:1000 /home/test
/usr/bin/python3 -I /profile_switch.py reset
/usr/bin/python3 -I /profile_switch.py apply
test ! -e /home/test/good
/usr/bin/python3 -I /profile_switch.py restore
/usr/bin/python3 -I /profile_switch.py apply
test -x /home/test/good
echo PROFILE-SWITCH-PASS
/usr/bin/python3 -I /guard.py &
for i in $(seq 20); do test ! -s /run/shield-guard || break; sleep 1; done
test -s /run/shield-guard
sleep 4
echo 'Testing launch decisions'
/home/test/good
/home/test/good
if /home/test/flagged; then exit 1; fi
test ! -e /tmp/unexpected
if /bin/sh /home/test/flagged; then exit 1; fi
test ! -e /tmp/unexpected
cat /home/test/flagged >/home/test/good
if /home/test/good; then exit 1; fi
test ! -e /tmp/unexpected
cp /home/test/flagged /mnt/flagged
chmod 755 /mnt/flagged
if /mnt/flagged; then exit 1; fi
test ! -e /tmp/unexpected
/usr/bin/python3 -B -c 'import sys;sys.path.insert(0,"/home/test");import clean'
if /usr/bin/python3 -B -c 'import sys;sys.path.insert(0,"/home/test");import blocked' 2>/tmp/import-error; then exit 1; fi
grep -q PermissionError /tmp/import-error
test ! -e /tmp/unexpected
if /bin/sh -c '. /home/test/source.sh' 2>/tmp/source-error; then exit 1; fi
grep -q 'Operation not permitted' /tmp/source-error
test ! -e /tmp/unexpected
umount /mnt
mkdir '/Drive One'
mount -t ext4 /dev/vdb '/Drive One'
sleep 1
cp /home/test/blocked.py '/Drive One/blocked.py'
if /usr/bin/python3 -B '/Drive One/blocked.py' 2>/tmp/media-error; then exit 1; fi
grep -q 'Operation not permitted' /tmp/media-error
test ! -e /tmp/unexpected
cp /home/test/clean.py '/Drive One/clean.py'
/usr/bin/python3 -B '/Drive One/clean.py'
if '/Drive One/flagged'; then exit 1; fi
test ! -e /tmp/unexpected
test ! -e /run/shield-media-incomplete
echo SHIELD-VM-PASS
poweroff -f
