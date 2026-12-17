#!/bin/bash
# Exercise staged tools without access to caller credentials, host network, disks or host processes.
set -Eeuo pipefail
trap 'echo "Runtime check failed at line $LINENO" >&2' ERR
cd "$(dirname "$0")/.."
root=$PWD/out/root
for app in bin/{busybox,desk,wifi,bluetooth,radio-status,audio-bt,discord} usr/bin/{bluealsa,bluealsa-cli,bluetoothctl,dbus-daemon,dbus-send,python3} usr/sbin/{iw,wpa_supplicant,wpa_cli} opt/brave.com/brave/brave opt/PrismLauncher/AppRun; do
    test -x "$root/$app" || { echo "Not executable: $app"; exit 1; }
done
if ! test -x "$root/opt/Discord/Discord"; then echo '::warning::Discord uses the browser fallback'; fi
failed=()
run() {
    echo "Checking ${probe:-$1}"
    sudo -n unshare --mount --pid --fork --net --mount-proc="$root/proc" env -i PATH=/bin:/usr/bin:/usr/sbin:/sbin HOME=/tmp TERM=linux \
        /bin/sh -ec '
            root=$1; shift
            mount -t tmpfs -o nosuid,nodev,mode=1777,size=64m tmpfs "$root/tmp"
            mount -t tmpfs -o nosuid,noexec,size=1m tmpfs "$root/dev"
            for device in null random urandom zero; do
                touch "$root/dev/$device"
                mount --bind "/dev/$device" "$root/dev/$device"
            done
            exec /usr/sbin/chroot --userspec=1000:1000 "$root" "$@"
        ' sh "$root" "$@" || failed+=("${probe:-$1} ($?)")
}
probe=wifi-crypto run /usr/bin/python3 -I -c 'import ssl, sqlite3, json, dbus_next, runpy; mod=runpy.run_path("/usr/lib/bypasser/wifi.py"); mod["cipher"]("runtime-check",bytes(16))'
run /bin/radio-status
run /bin/system-manager
run /bin/shield --help
run /usr/bin/clamscan --version
probe=shield-engine run /usr/bin/python3 -I -c '
import hashlib, pathlib, subprocess, os
os.chdir("/tmp")
pathlib.Path("freshclam.conf").write_text("DatabaseDirectory /tmp\nDatabaseMirror database.clamav.net\nTestDatabases yes\n")
subprocess.run(["/usr/bin/freshclam","--config-file=/tmp/freshclam.conf","--version"],check=True)
data=b"Shield harmless fixture"
pathlib.Path("sample").write_bytes(data)
pathlib.Path("test.hsb").write_text(f"{hashlib.sha256(data).hexdigest()}:{len(data)}:Bypasser.Test\n")
r=subprocess.run(["/usr/bin/clamscan","-d","/tmp/test.hsb","/tmp/sample"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
if r.returncode!=1 or b"Bypasser.Test" not in r.stdout:
    print("::error::Shield: "+str(r.stdout[:500]))
    raise SystemExit(1)
'
run /bin/update-manager --help
run /bin/update-manager --auto
probe=release-crypto run /usr/bin/python3 -I -c "$(cat tests/release-runtime.py)"
probe=atomic-exchange run /usr/bin/python3 -I -c 'import ctypes; assert ctypes.CDLL(None).renameat2'
probe=https-trust run /usr/bin/python3 -I -c 'import urllib.request, ssl; print(ssl.get_default_verify_paths()); assert ssl.create_default_context().get_ca_certs()'
probe=clock-sync run /usr/bin/python3 -I -c 'import runpy; mod=runpy.run_path("/usr/lib/bypasser/clock_sync.py"); assert len(mod["SOURCES"]) == 2'
probe=regional-clock run /usr/bin/python3 -I -c 'import time, os; os.environ["TZ"]="Europe/London"; time.tzset(); assert time.localtime(1719792000).tm_hour==1'
run /usr/sbin/nft --version
run /usr/bin/bwrap --version
run /usr/sbin/cryptsetup --version
run /usr/bin/bluealsa --version
run /usr/bin/bluetoothctl --version
run /usr/sbin/wpa_supplicant -v
run /usr/sbin/iw --version
run /bin/sh -ec 'test -w /tmp && test -c /dev/urandom && test -r /proc/self/exe && test -r /usr/lib/jvm/java-21-openjdk-amd64/lib/libjli.so'
probe=private-display run /bin/sh -ec '
    export DISPLAY=:12 XAUTHORITY=/tmp/test-cookie
    touch "$XAUTHORITY"
    xauth add "$DISPLAY" . "$(mcookie)"
    Xvfb "$DISPLAY" -screen 0 800x600x24 -nolisten tcp -auth "$XAUTHORITY" -noreset &
    server=$!
    trap "kill $server 2>/dev/null || :" EXIT
    for i in $(seq 50); do
        kill -0 "$server" || exit 1
        if [ -S /tmp/.X11-unix/X12 ]; then break; fi
        sleep 0.1
    done
    test -S /tmp/.X11-unix/X12
    /usr/bin/python3 -I -c "import ctypes as c; lib=c.CDLL(\"libX11.so.6\"); lib.XOpenDisplay.restype=c.c_void_p; assert lib.XOpenDisplay(None)"
'
run /usr/bin/java -version
run /usr/bin/links -version
run /usr/bin/vlc --version
run /usr/bin/ffmpeg -version
run /usr/bin/ffprobe -version
probe=updater run /bin/sh -ec 'HOME=/tmp /bin/bypass-update status'
./tests/apps.sh "$root/bin" || failed+=("7-Zip ($?)")
if ((${#failed[@]})); then
    printf 'Runtime failure: %s\n' "${failed[@]}" >&2
    exit 1
fi
echo 'Staged application and radio runtime checks passed.'
