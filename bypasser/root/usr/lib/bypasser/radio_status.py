"""Offline hardware summary. No device addresses, scan results or user files."""
from pathlib import Path
import re
import subprocess
import sys


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def driver(device):
    try:
        name = (device/'device/driver').resolve(strict=True).name
        return name if re.fullmatch('[A-Za-z0-9_.-]{1,24}', name) else 'unknown'
    except (OSError, RuntimeError):
        return 'unknown'


def summary(root):
    classes = root/'sys/class'
    wifi = [p for p in (classes/'net').glob('*') if (p/'phy80211').exists()]
    bt = [p for p in (classes/'bluetooth').glob('hci*') if re.fullmatch('hci[0-9]+', p.name)]
    switches = list((classes/'rfkill').glob('rfkill*'))
    lines = []
    for title, kind, devices in [('Wi-Fi','wlan',wifi),('Bluetooth','bluetooth',bt)]:
        radios = [p for p in switches if read(p/'type') == kind]
        hard = any(read(p/'hard') == '1' for p in radios)
        soft = any(read(p/'soft') == '1' for p in radios)
        if hard:
            detail = 'Hardware block: check physical switch'
        elif soft:
            detail = 'Software radio block detected'
        elif not devices:
            detail = 'Check adapter, driver and firmware'
        else:
            detail = 'Driver: ' + ', '.join(sorted({driver(p) for p in devices}))[:36]
        lines.append(f'{title}   /   {len(devices)} detected')
        lines.append(detail)
    firmware = root/'usr/share/licenses/radio-firmware/SHA256SUMS'
    lines.append(f'Firmware inventory: {len(read(firmware).splitlines())} files')
    lines.append('Bluetooth audio: ' + ('installed' if (root/'usr/bin/bluealsa').is_file() else 'not installed'))
    return lines


if __name__ == '__main__':
    lines = summary(Path('/'))
    if sys.argv[1:] == ['--gui']:
        subprocess.run(['/bin/desk','--prompt','wifi','Hardware','Radio hardware','\n'.join(lines)])
    else:
        print('\n'.join(lines))
