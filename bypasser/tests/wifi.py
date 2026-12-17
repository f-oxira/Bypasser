import runpy
from pathlib import Path
wifi = runpy.run_path(str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser/wifi.py'))
scan = 'BSS a\n\tsignal: -70.00 dBm\n\tSSID: Cafe\n\tRSN:\n\t\t * Authentication suites: PSK\n'
assert wifi['networks'](scan + scan.replace('-70', '-43')) == [('Cafe', -43,'WPA2')]
sae = scan.replace('PSK', 'SAE')
assert wifi['networks'](sae + scan.replace('-70','-35')) == [('Cafe',-70,'WPA3')]
assert wifi['networks'](scan.replace('PSK','PSK SAE')) == [('Cafe',-70,'WPA3')]
assert not wifi['networks'](scan.replace('PSK','802.1X'))
secure = wifi['config']('Cafe','passphrase','WPA3')
assert 'key_mgmt=SAE' in secure and 'ieee80211w=2' in secure and 'WPA-PSK' not in secure
assert not wifi['networks'](scan.replace('Cafe', 'bad\x1b'))
conf = wifi['config']('IEEE', 'password')
assert 'password' not in conf and 'f42c6fc52df0ebef9ebb4b90b38a5f90' in conf
print('Wireless filtering and WPA2 key derivation passed.')
from unittest.mock import Mock, patch
choose = wifi['choose']
with patch.dict(choose.__globals__, gui=True, panel=Mock(side_effect=['>', '3', '1'])):
    assert choose('wlan0', [('Office'+str(i), -50,'WPA2') for i in range(4)]) == '4'
with patch.dict(choose.__globals__, gui=True, panel=Mock(side_effect=['r', '1']), run=Mock(return_value=scan)):
    choices = [('old', -55,'WPA2')]
    assert choose('wlan0', choices) == '1' and choices == [('Cafe', -70,'WPA2')]
assert wifi['authenticated']('wpa_state=COMPLETED\nkey_mgmt=SAE', 'WPA3')
assert not wifi['authenticated']('wpa_state=ASSOCIATING','WPA3')
try:
    wifi['authenticated']('wpa_state=COMPLETED\nkey_mgmt=WPA2-PSK','WPA3')
except ValueError:
    pass
else:
    raise AssertionError('WPA3 downgrade accepted')
print('WPA3 SAE selection, transition networks and downgrade rejection passed.')
select = wifi['select_adapter']
with patch.dict(select.__globals__, gui=True, panel=Mock(side_effect=['>', '1'])):
    assert select(['wlan0','wlan1','wlan2','wlan3']) == 'wlan3'
link = wifi['current_link']
status = 'wpa_state=COMPLETED\nssid=Office\nip_address=192.0.2.20\nkey_mgmt=SAE'
with patch.dict(link.__globals__, gui=True, panel=Mock(return_value='d'),
                control=Mock(side_effect=[status, 'RSSI=-42\nFREQUENCY=5180'])):
    assert link('wlan0') == 'd'
    title, ssid, details = link.__globals__['panel'].call_args.args
    assert ssid == 'Office' and 'WPA3' in details and '-42 dBm' in details and '192.0.2.20' in details
print('Adapter selection and WPA3 connection details passed.')
public = scan.split('\tRSN:')[0] + '\tcapability: ESS (0x0001)\n'
assert wifi['networks'](public) == [('Cafe',-70,'Open')]
assert not wifi['networks'](public.replace('ESS','ESS Privacy'))
assert wifi['networks'](scan.replace('PSK','OWE')) == [('Cafe',-70,'OWE')]
assert not wifi['preferred']([('Cafe', -50, 'Open')])
assert 'ieee80211w=2' in wifi['config']('Cafe','','OWE')
assert wifi['networks'](public + sae) == [('Cafe',-70,'WPA3')]
with patch.dict(choose.__globals__, gui=True, panel=Mock(side_effect=['h','Hidden lab','3'])):
    choices = []
    assert choose('wlan0',choices)=='1' and choices==[('Hidden lab','hidden','WPA3')]
print('Explicit hidden joins and one-time public network filtering passed.')
from tempfile import TemporaryDirectory
from unittest.mock import call
startup = wifi['startup_choice']
with TemporaryDirectory() as folder, patch('time.sleep') as pause, patch.dict(startup.__globals__,
        profiles=Path(folder), adapters=Mock(side_effect=[[], ['wlan0','wlan1']]),
        run=Mock(side_effect=[OSError('late adapter'),'',sae])):
    (Path(folder)/b'Cafe'.hex()).write_text(' key_mgmt=SAE\n')
    dev, choices, num = startup()
    assert dev=='wlan1' and num=='1' and choices==[('Cafe',-70,'WPA3')]
    pause.assert_called_once_with(2)
repair = wifi['repair']
with TemporaryDirectory() as folder, patch('time.sleep'), patch.dict(repair.__globals__,
        control=Mock(side_effect=['OK',status]),run=Mock()) as env:
    lease = Path(folder)/'device'
    lease.write_text('wlan0')
    repair('wlan0',lease)
    assert env['run'].call_args_list==[call('/bin/wired','wifi-down'),call('/bin/wired','wifi','wlan0')]
    lease.write_text('eth0')
    try:
        repair('wlan0',lease)
    except ValueError:
        pass
    else:
        raise AssertionError('Changed another adapter')
print('Late adapter retry, association recovery and lease ownership passed.')
