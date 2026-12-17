#!/bin/bash
# Redirect both hardware interfaces to fixtures, never the host's devices.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/panel"
sed -e "s@/sys/class/backlight/\*@${work}/panel@g" -e "s@/usr/bin/amixer@${work}/amixer@g" root/bin/quick-control > "$work/control"
echo 100 > "$work/panel/max_brightness"
echo 99 > "$work/panel/brightness"
test "$(sh "$work/control" light up)" = 100
test "$(sh "$work/control" light down)" = 95
cat > "$work/amixer" <<'SH'
#!/bin/sh
echo "$*" >> "$LOG"
if [ "$1" = -c ]; then shift 2; fi
if [ "$2" = Capture ]; then echo "Front Left: Capture 42 [42%] [off]"; exit 0; fi
echo "Front Left: Playback 72 [72%] [-16.5dB] [${STATE:-on}]"
SH
chmod +x "$work/amixer"
export LOG="$work/calls" ALSA_CARD=PCH
test "$(sh "$work/control" sound read)" = "72 1"
test "$(STATE=off sh "$work/control" sound read)" = "72 0"

test "$(sh "$work/control" mic read)" = "42 0"
sh "$work/control" mic disable >/dev/null
sh "$work/control" mic enable >/dev/null
sh "$work/control" mic up >/dev/null
sh "$work/control" sound mute >/dev/null
for cmd in 'Capture nocap' 'Capture cap' 'Capture 5%+' 'Master mute'; do
    grep -Fxq -- "-c PCH -q sset $cmd" "$LOG"
done
echo 'Backlight, card selection, gain, playback and capture switch checks passed.'
cat > "$work/cli" <<'SH'
#!/bin/sh
echo "$*" >> "$LOG"
case "$1" in
 list-pcms) echo /org/bluealsa/hci0/dev_01_23_45_67_89_AB/a2dpsrc/sink
            echo /org/bluealsa/hci0/dev_00_00_00_00_00_00/a2dpsnk/source ;;
 volume) echo 'Volume: L: 125 R: 125' ;;
 mute) echo 'Muted: L: false R: false' ;;
 *) exit 1 ;;
esac
SH
chmod +x "$work/cli"
sed "s@/usr/bin/bluealsa-cli@$work/cli@g" root/bin/audio-bt > "$work/bt"
export BYPASSER_A2DP=01:23:45:67:89:AB
test "$(sh "$work/bt" list)" = "BT:$BYPASSER_A2DP"
test "$(sh "$work/bt" up)" = '100 1'
sh "$work/bt" mute >/dev/null
grep -Fxq 'mute /org/bluealsa/hci0/dev_01_23_45_67_89_AB/a2dpsrc/sink on' "$LOG"
if BYPASSER_A2DP=00:00:00:00:00:00 sh "$work/bt" read; then exit 1; fi
echo 'A2DP endpoint filtering, volume limits and mute passed.'
