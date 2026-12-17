from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

wifi = runpy.run_path(str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser/wifi.py'))
secret = 'temporary test secret'
with TemporaryDirectory() as folder:
    root = Path(folder)
    profile = root/b'Office'.hex()
    data = wifi['config']('Office','example password','WPA3')
    panel = Mock(side_effect=['e', secret, secret])
    with patch.dict(wifi['save_network'].__globals__, installed=True, profiles=root, gui=True, panel=panel):
        wifi['save_network'](profile, data)
        blob = profile.read_bytes()
        assert b'example password' not in blob and secret.encode() not in blob
        assert profile.stat().st_mode & 0o777 == 0o600
        assert not wifi['preferred']([('Office',-55,'WPA3')])
        assert wifi['unseal'](profile, blob, secret) == data
        assert wifi['seal'](profile, data, secret) != blob
        for target, payload, key in [(profile,blob,'wrong password'),(profile,blob[:-1]+bytes([blob[-1]^1]),secret),
                                     (root/'other',blob,secret),(profile,b'BWP1',secret)]:
            try:
                wifi['unseal'](target, payload, key)
            except ValueError:
                pass
            else:
                raise AssertionError('Damaged or unauthorised profile was accepted')
        panel.side_effect = ['a','']
        wifi['save_network'](root/'test',data)
        assert not (root/'test').exists()
print('Encrypted profile round-trip, tamper rejection, permissions and startup exclusion passed.')
