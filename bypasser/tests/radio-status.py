from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

summary = runpy.run_path(str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser/radio_status.py'))['summary']
with TemporaryDirectory() as d:
    root=Path(d)
    assert '0 detected' in summary(root)[0]
    devices = root/'sys/class'
    wlan = devices/'net/private-name'
    (wlan/'phy80211').mkdir(parents=True)
    (wlan/'device').mkdir()
    (root/'iwlwifi').mkdir()
    (wlan/'device/driver').symlink_to(root/'iwlwifi')
    (devices/'bluetooth/hci0').mkdir(parents=True)
    (devices/'bluetooth/hci0:42').mkdir()
    switch = devices/'rfkill/rfkill0'
    switch.mkdir(parents=True)
    (switch/'type').write_text('bluetooth')
    (switch/'soft').write_text('1')
    lines=summary(root)
    assert 'iwlwifi' in lines[1] and 'private-name' not in str(lines)
    assert '1 detected' in lines[2] and 'Software' in lines[3]
    (switch/'hard').write_text('1')
    assert 'Hardware' in summary(root)[3]
print('Offline radio inventory, hardware blocks and identifier privacy passed.')
