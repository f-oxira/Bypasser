"""Exercise the host D-Bus and WPA parsers without touching any real adapter."""
from pathlib import Path
import grp
import os
import runpy
import subprocess
import sys
import tempfile
import time

base = Path(__file__).resolve().parents[1]
config = runpy.run_path(str(base/'root/usr/lib/bypasser/wifi.py'))['config']


def wait_for(path, proc):
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError('Test service exited during setup')
        if path.exists():
            return
        time.sleep(0.05)
    raise TimeoutError(path)


def check_bus(folder):
    text = (base/'root/etc/bluetooth-bus.conf').read_text()
    group = grp.getgrgid(os.getgid()).gr_name
    socket = folder/'bus'
    conf = folder/'test.conf'
    conf.write_text(text.replace('group="desktop"', f'group="{group}"')
                   .replace('/run/bypasser-bt/bus',str(socket)))
    env = dict(os.environ, DBUS_SYSTEM_BUS_ADDRESS=f'unix:path={socket}')
    with subprocess.Popen(['dbus-daemon', f'--config-file={conf}', '--nofork','--nopidfile']) as proc:
        try:
            wait_for(socket, proc)
            command = ['dbus-send','--system','--print-reply','--reply-timeout=2000',
                       '--dest=org.freedesktop.DBus','/org/freedesktop/DBus']
            reply = subprocess.check_output([*command, 'org.freedesktop.DBus.NameHasOwner',
                                             'string:org.bluez'], env=env, text=True)
            assert 'boolean false' in reply
            result = subprocess.run([*command, 'org.freedesktop.DBus.RequestName',
                                     'string:org.bluez','uint32:0'], env=env, text=True,
                                    capture_output=True)
            assert result.returncode and 'AccessDenied' in result.stderr, result
        finally:
            proc.terminate()
    print('Private Bluetooth bus accepts desktop connections and denies service ownership.')


def check_wifi(folder, mode):
    # The none driver does not open a Wi-Fi adapter. Keep the test profile disabled.
    conf = folder/'wpa.conf'
    body = config('Fixture','not-a-real-password',mode).replace('network={','network={\n disabled=1')
    sock = folder/'ctrl'
    conf.write_text(f'ctrl_interface={sock}\n'+body)
    with subprocess.Popen(['wpa_supplicant','-Dnone','-ibypass-test','-c',str(conf)]) as proc:
        try:
            wait_for(sock/'bypass-test',proc)
            def get(field):
                return subprocess.check_output(['wpa_cli','-p',str(sock),'-i','bypass-test',
                                                'get_network','0',field],text=True,timeout=5).strip()
            assert get('key_mgmt') == {'WPA3':'SAE','WPA2':'WPA-PSK','Open':'NONE','OWE':'OWE'}[mode]
            if mode in ('WPA3','OWE'):
                assert get('ieee80211w') == '2'
        finally:
            proc.terminate()
    print(f'{mode} profile accepted by wpa_supplicant (no radio).')


if __name__ == '__main__':
    if sys.argv[1:] == ['--wifi-fixture']:
        # Even the none driver opens an L2 socket. Require a fresh network
        # namespace containing only loopback, then create a disposable pair.
        import socket
        assert os.getuid() == 0 and [name for _,name in socket.if_nameindex()] == ['lo']
        subprocess.run(['ip','link','add','bypass-test','type','veth','peer','name','other'],check=True)
        with tempfile.TemporaryDirectory() as path:
            for security in ('WPA2','WPA3','Open','OWE'):
                check_wifi(Path(path), security)
    else:
        if not os.getuid():
            raise SystemExit('Start this test as a regular user.')
        with tempfile.TemporaryDirectory() as path:
            check_bus(Path(path))
        subprocess.run(['sudo','-n','unshare','-n','/usr/bin/python3',str(Path(__file__).resolve()),
                        '--wifi-fixture'], check=True)
