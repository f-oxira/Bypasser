"""Exercise the radio manager from adapter discovery to cleanup using fake commands."""
from pathlib import Path
import os
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

manage = runpy.run_path(str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser/wifi.py'))['manage']
scan = 'BSS a\n\tsignal: -54.00 dBm\n\tSSID: Lab\n\tRSN:\n\t\t * Authentication suites: SAE\n'
password = 'local fixture only'


def session(folder, reject=False):
    state = folder/'runtime'
    profiles = folder/'profiles'
    lease = folder/'lease'
    calls = []

    def fake(*args):
        calls.append(args)
        assert not any(password in arg for arg in args)
        if args[0] == '/usr/sbin/iw':
            return scan
        if args[0] == '/usr/sbin/wpa_supplicant':
            conf = Path(args[-1])
            assert conf.stat().st_mode & 0o777 == 0o600
            text = conf.read_text()
            assert 'key_mgmt=SAE' in text and 'ieee80211w=2' in text
            assert 'ctrl_interface=' + str(state/'ctrl') in text
        elif args[0] == '/usr/sbin/wpa_cli':
            if args[-1] == 'status':
                return 'wpa_state=COMPLETED\nkey_mgmt=' + ('WPA2-PSK' if reject else 'SAE')
            if args[-1] == 'terminate':
                return 'OK'
            return ''
        elif args[:2] == ('/bin/wired', 'wifi'):
            assert not reject
            lease.write_text(args[2])
        elif args[:2] == ('/bin/wired', 'wifi-down'):
            lease.unlink()
        return ''

    answer = Mock(side_effect=['1', password, '', '', 'd'])
    with patch.dict(manage.__globals__, state=state, profiles=profiles, lease_file=lease, gui=True,
                    installed=True, auto=False, panel=answer, adapters=lambda:['wlan0'], run=fake), \
            patch('os.getuid', return_value=0):
        try:
            manage()
        except ValueError as error:
            assert reject and 'not negotiated' in str(error)
        else:
            assert not reject and lease.read_text()=='wlan0'
            assert not (state/'current').exists()
            manage()
        assert not list(profiles.iterdir()) and not lease.exists()
        assert not (state/'active').exists() and not (state/'current').exists()
        assert calls[-1][-1]=='terminate'


for reject in (True,False):
    with TemporaryDirectory() as folder:
        session(Path(folder),reject)
print('WPA3 use-once join, downgrade cleanup, temporary file and disconnect checks passed.')
