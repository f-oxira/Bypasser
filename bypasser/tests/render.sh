#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p previews/apps/{notes,atlas,terminal,gallery,recycle-bin,software}
mkdir -p out previews/{apps,desktop,network,security,settings,system}
gcc -Os tests/desktop.c -o out/render
export HOME=$(mktemp -d)
trap 'rm -rf "$HOME"' EXIT
mkdir "$HOME/Documents" "$HOME/Downloads" "$HOME/Pictures" "$HOME/Videos"
touch "$HOME/Documents/Meeting notes.txt" "$HOME/Downloads/Project notes.pdf"
for item in security/shield-antivirus:shield security/account-recovery:recovery security/account-settings:account settings/hardware-inventory:hardware system/review-update:update-review system/app-updates:update-list system/system-versions:versions system/factory-reset:factory system/os-updates:updates security/desktop-backups:backups apps/recycle-bin/preview:recycle settings/default-apps:defaults settings/accessibility:accessible desktop/right-click-menu:context desktop/notification-centre:inbox desktop/window-snapping:snap security/disk-encryption:protection security/app-permissions:permissions security/security-overview:manager network/bluetooth-device-controls:bt-device network/saved-networks:profiles network/connection-details:connection network/bluetooth-devices:bluetooth network/wi-fi-networks:wifi settings/display-settings:display settings/battery-status:battery settings/audio-controls:sound apps/atlas/preview:atlas desktop/quick-settings:quick apps/software/preview:software desktop/app-and-file-search:search desktop/home-screen:H apps/notes/preview:notes system/installation-wizard:J desktop/open-windows:windows desktop/start-menu:start apps/gallery/preview:gallery settings/personalisation:7 settings/settings-overview:settings security/lock-screen:lock security/sign-in:login; do
    if [[ ${1:-} == apps && $item != apps/* ]]; then continue; fi
    out/render "${item#*:}" | convert -size 960x600 -depth 8 bgra:- -alpha off "previews/${item%:*}.png"
done
./tests/render-dragon.sh
gcc -Os tests/terminal.c -o out/render-terminal
out/render-terminal preview | convert -size 960x600 -depth 8 bgra:- -alpha off previews/apps/terminal/preview.png
python3 -B tests/render-tools.py
