from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

base = Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'
bt = runpy.run_path(str(base/'bluetooth.py'))
address = '01:23:45:67:89:AB'
assert bt['devices'](f'Device {address} Mouse\t1\nDevice --help Invalid') == [(address,'Mouse?1')]
menu = bt['device_menu']
for action, before, after, key in [('pair','','Paired: yes','1'),('connect','Paired: yes','Connected: yes','1'),
        ('disconnect','Paired: yes\nConnected: yes','Connected: no','1'),('trust','Paired: yes','Trusted: yes','2'),
        ('remove','Paired: yes','','3')]:
    ctl = Mock(side_effect=[before,'',after])
    with patch.dict(menu.__globals__, ctl=ctl, panel=Mock(side_effect=[key,'y',''])):
        menu(address)
        assert ctl.call_args_list[1].args == (action,address)
with patch.dict(menu.__globals__, ctl=Mock(return_value=''), panel=Mock(side_effect=['1',''])):
    menu(address)
    assert menu.__globals__['ctl'].call_count == 1
preferred = runpy.run_path(str(base/'wifi.py'))['preferred']
with TemporaryDirectory() as d, patch.dict(preferred.__globals__, profiles=Path(d)):
    choices = [('Cafe',-42,'WPA2'), ('Office',-55,'WPA2')]
    assert not preferred(choices)
    (Path(d)/b'Office'.hex()).touch()
    assert preferred(choices)=='2'
print('Bluetooth actions, pairing cancellation and saved Wi-Fi selection passed.')
rows = bt['device_rows']([(address,'Mouse')],{address},set())
assert 'Paired' in rows and 'Connected' not in rows
assert 'Connected' in bt['device_rows']([(address,'Mouse')],{address},{address})
wifi = runpy.run_path(str(base/'wifi.py'))
with TemporaryDirectory() as d, patch.dict(wifi['preferred'].__globals__, profiles=Path(d), installed=True, gui=True,
                                         panel=Mock(side_effect=['t','','t','','f','y'])):
    profile = Path(d)/b'Office'.hex()
    profile.write_text('test')
    choices = [('Cafe',-50,'WPA2')]
    wifi['include_saved'](choices)
    assert choices[-1] == ('Office',None,None)
    assert not wifi['edit_profile'](profile,'Office',False)
    assert not wifi['preferred']([('Office',-55,'WPA2')])
    assert not wifi['edit_profile'](profile,'Office',False)
    assert wifi['preferred']([('Office',-55,'WPA2')])=='1'
    assert not wifi['edit_profile'](profile,'Office',False) and not profile.exists()
approve = bt['approve']
with patch.dict(approve.__globals__, panel=Mock(side_effect=['y',''])):
    assert not approve('/one','RequestConfirmation',['/other',42])
    assert approve('/one','RequestConfirmation',['/one',42])
    assert '000042' in approve.__globals__['panel'].call_args.args[1]
    assert not approve('/one','RequestConfirmation',['/one',123456])
    assert not approve('/one','RequestPinCode',['/one'])
service = bt['service']
with patch.dict(service.__globals__, bus_owner=Mock(side_effect=[False,True,True])), \
        patch('subprocess.Popen') as launch:
    assert service('org.bluez', ['bluetoothd'])
    assert service('org.bluez', ['bluetoothd']) and launch.call_count == 1
with patch('subprocess.run',return_value=Mock(returncode=0,stdout='')) as call:
    bt['ctl']('devices')
    assert '--timeout' not in call.call_args.args[0]
    bt['ctl']('scan','on',timeout=6)
    assert '--timeout' in call.call_args.args[0]
print('BlueZ readiness checks and bounded discovery passed.')
assert bt['battery_level']('\tBattery Percentage: 0x54 (84)') == 84
assert bt['battery_level']('Battery Percentage: 0') == 0
assert bt['battery_level']('Battery Percentage: 101') is None
assert bt['battery_level']('No battery') is None
