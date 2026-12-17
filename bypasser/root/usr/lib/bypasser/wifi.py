#!/usr/bin/python3 -I
"""Interactive WPA2/WPA3 Personal manager."""
import fcntl
import getpass
import hashlib
import os
from pathlib import Path
import re
import subprocess
import time
import sys

gui = sys.argv[1:] == ['--gui']


def panel(title, description, body=''):
    result = subprocess.run(['/bin/desk', '--prompt', 'wifi', title, description[:48], body],
                            stdout=subprocess.PIPE, text=True)
    if result.returncode == 2:
        return ''
    result.check_returncode()
    return result.stdout.rstrip('\n')


def confirm(question, button):
    if gui:
        return panel('Confirm', question, button) == 'y'
    return input(question + ' [y/N] ').lower() == 'y'


def include_saved(choices):
    visible = {name for name, _, _ in choices}
    if profiles.is_dir():
        for path in sorted(profiles.iterdir()):
            if not re.fullmatch(r'(?:[0-9a-f]{2}){1,32}', path.name) or not path.is_file():
                continue
            raw = bytes.fromhex(path.name)
            if not re.fullmatch(rb'[ -~]+', raw):
                continue
            name = raw.decode('ascii')
            if name not in visible:
                choices.append((name, None, None))


# File format: version, random 16-byte salt, 12-byte nonce, AES-GCM ciphertext
# and tag. The profile filename (hex SSID) is authenticated, not secret.
MAGIC = b'BWP1'


def protected(path):
    with path.open('rb') as stream:
        return stream.read(len(MAGIC)) == MAGIC


def cipher(password, salt):
    # Ubuntu's binding tries to load the optional legacy OpenSSL provider by
    # default. The image intentionally only needs the default AES-GCM provider.
    os.environ['CRYPTOGRAPHY_OPENSSL_NO_LEGACY'] = '1'
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = hashlib.scrypt(password.encode(), salt=salt, n=65536, r=8, p=1,
                         maxmem=96*1024*1024, dklen=32)
    return AESGCM(key)


def seal(profile, data, password):
    if not re.fullmatch('[ -~]{12,63}', password):
        raise ValueError('Use a password of 12 to 63 characters.')
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + cipher(password, salt).encrypt(
        nonce, data.encode(), MAGIC + profile.name.encode())


def unseal(profile, blob, password):
    from cryptography.exceptions import InvalidTag
    if len(blob) < 49 or not blob.startswith(MAGIC):
        raise ValueError('Invalid encrypted profile.')
    try:
        return cipher(password, blob[4:20]).decrypt(blob[20:32], blob[32:],
                                                    MAGIC + profile.name.encode()).decode()
    except InvalidTag:
        raise ValueError('Wrong password or damaged profile.') from None


def write_profile(profile, payload):
    # The manager holds a global advisory lock for this directory.
    pending = profile.with_suffix('.pending')
    try:
        with pending.open('wb') as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        pending.replace(profile)
    finally:
        pending.unlink(missing_ok=True)


def vault_prompt(label):
    if gui:
        return panel('Profile password', label, 'Continue')
    return getpass.getpass(label + ': ')


def protect(profile, data):
    password = vault_prompt('Choose a separate password for this profile.')
    if not password:
        return False
    if password != vault_prompt('Repeat the new profile password.'):
        raise ValueError('Profile passwords did not match.')
    write_profile(profile, seal(profile, data, password))
    return True


def save_network(profile, data):
    if not installed:
        if confirm('Remember until reboot?', 'Remember'):
            write_profile(profile, data.encode())
        return
    if gui:
        choice = panel('Save network', 'Choose how to store the Wi-Fi key.')
    else:
        choice = input('[e]ncrypt, [a]uto-connect, or Enter for once: ').lower()
    if choice == 'e':
        protect(profile, data)
    elif choice == 'a' and confirm('Save unencrypted key for auto-connect?', 'Save key'):
        write_profile(profile, data.encode())


def disabled(profile):
    return profile.with_suffix('.manual')


def edit_profile(profile, ssid, visible):
    marker = disabled(profile)
    while True:
        title = 'Saved network'
        if installed:
            title = 'Manual only' if marker.exists() else 'Auto-connect on'
        locked = protected(profile)
        if locked:
            title = 'Encrypted'
        action = panel(title, ssid, ('Unlock' if locked else 'Connect') if visible else '')
        if action == 'f':
            if confirm('Forget ' + ssid + '?', 'Forget'):
                profile.unlink()
                marker.unlink(missing_ok=True)
                return False
        elif installed and not locked and action == 'e':
            if protect(profile, profile.read_text()):
                marker.unlink(missing_ok=True)
        elif installed and not locked and action == 't':
            if marker.exists():
                marker.unlink()
            else:
                marker.touch()
        else:
            return visible and action == 'y'


def hidden_choice(choices):
    name = panel('Network name', 'Enter the exact hidden network name.', 'Next')
    if not name:
        return ''
    if not re.fullmatch(r'[ -~]{1,32}', name):
        raise ValueError('Network names must be 1 to 32 characters.')
    mode = panel('Security', name)
    if mode not in ('2', '3'):
        return ''
    # None means offline. A directed scan is only requested by this explicit
    # action, not by ordinary discovery or the automatic startup selector.
    choices.append((name, 'hidden', 'WPA'+mode))
    return str(len(choices))


def choose(dev, choices):
    offset = 0
    if gui:
        include_saved(choices)
    while choices or (gui and dev):
        rows = []
        for i, (ssid, strength, security) in enumerate(choices):
            saved = (profiles / ssid.encode().hex()).exists()
            detail = f'{strength:.0f} dBm   {security}' if strength is not None else ('Out of range' if dev else 'Offline')
            if saved:
                detail += '   Locked' if protected(profiles / ssid.encode().hex()) else '   Saved'
            rows.append(f'{ssid}\t{detail}\tSelect')
            if not gui:
                print(i+1, repr(ssid), detail)
        if not gui:
            return input('Network number (Enter cancels): ')
        key = panel('Networks' if dev else 'Profiles', f'{dev or "Saved"}   /   Page {offset//3+1} of {max(1,(len(rows)+2)//3)}',
                    '\n'.join(rows[offset:offset+3]))
        if not key:
            return ''
        if key == 'h' and dev:
            return hidden_choice(choices)
        if key == 'r':
            choices[:] = networks(run('/usr/sbin/iw', 'dev', dev, 'scan')) if dev else []
            include_saved(choices)
            offset = 0
        elif key == '>' and offset+3 < len(rows):
            offset += 3
        elif key == '<':
            offset = max(0, offset-3)
        elif key in ('1', '2', '3') and offset+int(key) <= len(rows):
            return str(offset+int(key))
    raise ValueError('No visible WPA2/WPA3 Personal networks found.')


state = Path('/run/bypasser-wifi')
lease_file = Path('/run/bypasser-wired/device')
installed = Path('/etc/installed').exists()
profiles = Path('/etc/bypasser-wifi') if installed else state / 'profiles'
auto = sys.argv[1:] == ['--auto']


def preferred(choices):
    saved = [(profiles / name.encode().hex(), i) for i, (name, _, security) in enumerate(choices, 1)
             if security in ('WPA2', 'WPA3')]
    available = [(p, i) for p, i in saved if p.is_file() and not disabled(p).exists() and not protected(p)]
    if not available:
        return ''
    _, index = max(available, key=lambda entry: entry[0].stat().st_mtime_ns)
    return str(index)



def run(*args):
    return subprocess.check_output(args, timeout=25, text=True, errors='replace').strip()


def networks(scan):
    found = {}
    for block in re.split(r'^BSS ', scan, flags=re.M)[1:]:
        name = re.search(r'^\tSSID: ([ -~]{1,32})$', block, re.M)
        signal = re.search(r'^\tsignal: (-?[0-9.]+) dBm', block, re.M)
        if not name or '\\' in name[1] or not signal:
            continue
        rsn = block.partition('\n\tRSN:')[2]
        rsn = re.split(r'\n\t[^\t ]', rsn, maxsplit=1)[0]
        suites = re.search(r'Authentication suites: ([^\n]+)', rsn)
        modes = suites[1].split() if suites else []
        if 'SAE' in modes:
            mode = 'WPA3'
        elif 'PSK' in modes:
            mode = 'WPA2'
        elif 'OWE' in modes:
            mode = 'OWE'
        elif not rsn and '\n\tWPA:' not in block and re.search(r'^\tcapability: ESS(?: |$)',block,re.M) and 'Privacy' not in block:
            mode = 'Open'
        else:
            continue
        # Prefer SAE over signal strength for transition networks and shared SSIDs.
        rank = {'Open':0,'OWE':1,'WPA2':2,'WPA3':3}
        candidate = (rank[mode], float(signal[1]), mode)
        found[name[1]] = max(candidate, found.get(name[1], candidate))
    return sorted(((ssid, dbm, mode) for ssid, (_, dbm, mode) in found.items()),
                  key=lambda item: -item[1])


def config(ssid, password, security='WPA2'):
    if security in ('Open', 'OWE'):
        settings = 'key_mgmt=NONE' if security == 'Open' else 'key_mgmt=OWE\n ieee80211w=2'
        return f'network={{\n ssid={ssid.encode().hex()}\n {settings}\n}}\n'
    if not re.fullmatch('[ -~]{8,63}', password):
        raise ValueError('Expected 8 to 63 printable ASCII characters.')
    if security == 'WPA3':
        # SAE needs the original password, not the WPA2 PBKDF2 output.
        # wpa_supplicant takes the quoted passphrase as-is, not shell syntax.
        return ('sae_pwe=2\nnetwork={\n ssid=' + ssid.encode().hex() +
                '\n proto=RSN\n key_mgmt=SAE\n ieee80211w=2\n psk="' + password + '"\n}\n')
    if security != 'WPA2':
        raise ValueError('Unsupported authentication mode.')
    key = hashlib.pbkdf2_hmac('sha1', password.encode(), ssid.encode(), 4096, 32)
    return ('network={\n ssid=' + ssid.encode().hex() + '\n proto=RSN\n'
            ' key_mgmt=WPA-PSK\n psk=' + key.hex() + '\n}\n')


def authenticated(status, security):
    fields = dict(line.split('=', 1) for line in status.splitlines() if '=' in line)
    if fields.get('wpa_state') != 'COMPLETED':
        return False
    if security == 'OWE' and fields.get('key_mgmt') != 'OWE':
        raise ValueError('Enhanced Open not negotiated.')
    if security == 'WPA3' and fields.get('key_mgmt') != 'SAE':
        raise ValueError('WPA3 not negotiated. Connection stopped.')
    return True


def adapters():
    return sorted(p.name for p in Path('/sys/class/net').iterdir()
                  if (p/'phy80211').exists() and re.fullmatch('[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}', p.name))


def select_adapter(devices):
    if auto or len(devices) == 1:
        return devices[0]
    if not gui:
        print('Adapters:', ', '.join(devices))
        name = input('Adapter: ')
        return name if name in devices else None
    offset = 0
    while True:
        rows = [f'{dev}\tWireless adapter\tScan' for dev in devices[offset:offset+3]]
        key = panel('Adapters', f'Select adapter   /   Page {offset//3+1}', '\n'.join(rows))
        if not key:
            return None
        if key == '>' and offset + 3 < len(devices):
            offset += 3
        elif key == '<':
            offset = max(0, offset-3)
        elif key in ('1','2','3') and int(key) <= len(rows):
            return devices[offset+int(key)-1]


def link_details(dev):
    fields = dict(line.split('=', 1) for line in control(dev, 'status').splitlines() if '=' in line)
    if fields.get('wpa_state') != 'COMPLETED':
        return 'Reconnecting', f'{dev}\nWaiting for access point'
    mode = {'SAE':'WPA3 Personal', 'OWE':'Enhanced Open', 'NONE':'Open'}.get(fields.get('key_mgmt'), 'WPA2 Personal')
    ssid = re.sub('[^ -~]', '?', fields.get('ssid', 'Wireless network'))[:32]
    ip = fields.get('ip_address', '')
    if not re.fullmatch('[0-9.]{7,15}', ip):
        ip = 'Pending'
    rows = [f'{dev}    /    {mode}', f'IPv4    {ip}']
    try:
        poll = control(dev, 'signal_poll')
        signal = re.search(r'^RSSI=(-?\d{1,3})$', poll, re.M)
        freq = re.search(r'^FREQUENCY=(\d{4})$', poll, re.M)
        if signal:
            rows.append(signal[1]+' dBm'+('    /    '+freq[1]+' MHz' if freq else ''))
    except (OSError, subprocess.SubprocessError):
        pass
    return ssid, '\n'.join(rows)


def repair(dev, lease):
    # Reuse the running supplicant's credentials, including use-once networks.
    if lease.exists() and lease.read_text().strip() != dev:
        raise ValueError('Another connection manages DHCP.')
    if control(dev, 'reassociate') != 'OK':
        raise ValueError('Reconnect failed. Disconnect and join again.')
    for _ in range(15):
        time.sleep(1)
        if 'wpa_state=COMPLETED' in control(dev, 'status').splitlines():
            if lease.exists():
                run('/bin/wired', 'wifi-down')
            run('/bin/wired', 'wifi', dev)
            return
    raise ValueError('Access point did not respond.')


def current_link(dev):
    if not gui:
        return 'd' if confirm('Disconnect Wi-Fi on ' + dev + '?', 'Disconnect') else ''
    while True:
        try:
            name, body = link_details(dev)
        except (OSError, subprocess.SubprocessError):
            name, body = 'Connection lost', dev + '\nDisconnect to clear this session.'
        key = panel('Connection', name, body)
        if key == 'p':
            repair(dev, lease_file)
        elif key != 'r':
            return key


def disconnect(dev, lease):
    if lease.exists() and lease.read_text().strip() == dev:
        run('/bin/wired', 'wifi-down')
    try:
        stop(dev)
    except (OSError, subprocess.SubprocessError):
        if (state / 'ctrl' / dev).exists():
            raise
        (state / 'active').unlink(missing_ok=True)


def startup_choice():
    # Firmware and USB discovery can lag behind init. Stop after a few attempts;
    # don't leave a scan daemon or retry stored passwords indefinitely.
    for delay in (0, 2, 4):
        if delay:
            time.sleep(delay)
        for dev in adapters():
            try:
                run('/bin/busybox', 'ip', 'link', 'set', 'dev', dev, 'up')
                choices = networks(run('/usr/sbin/iw', 'dev', dev, 'scan'))
            except (OSError, subprocess.SubprocessError):
                continue
            number = preferred(choices)
            if number:
                return dev, choices, number
    return None, [], ''


def manage():
    if os.getuid():
        raise ValueError('Administrator required.')
    os.umask(0o077)
    state.mkdir(exist_ok=True)
    lock = (state / 'lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise ValueError('Wi-Fi is busy. Try again shortly.') from None
    profiles.mkdir(exist_ok=True)
    if auto:
        candidates = []
        include_saved(candidates)
        if not installed or not any(not protected(p) and not disabled(p).exists()
                                    for p in (profiles / name.encode().hex() for name, _, _ in candidates)):
            return
    active = state / 'active'
    lease = lease_file
    if active.exists():
        if auto:
            return
        dev = active.read_text()
        action = current_link(dev)
        if action == 'd':
            disconnect(dev, lease)
            return
        if action != 's':
            return
    devices = adapters()
    if gui and (not devices or lease.exists() or active.exists()):
        choices = []
        include_saved(choices)
        if choices:
            n = choose('', choices)
            if n:
                name = choices[int(n)-1][0]
                edit_profile(profiles / name.encode().hex(), name, False)
            return
    if active.exists():
        if gui:
            panel('Message', 'No saved networks yet.')
        return
    if lease.exists():
        raise ValueError('Disconnect Ethernet first.')
    if auto:
        dev, choices, n = startup_choice()
    else:
        if not devices:
            raise ValueError('No supported wireless adapter detected.')
        dev = select_adapter(devices)
        if not dev:
            return
        if not gui:
            print('Scanning', dev, 'for wireless networks...')
        run('/bin/busybox', 'ip', 'link', 'set', 'dev', dev, 'up')
        choices = networks(run('/usr/sbin/iw', 'dev', dev, 'scan'))
        n = choose(dev, choices)
    if not n:
        return
    if not n.isdecimal() or not 1 <= int(n) <= len(choices):
        raise ValueError('Invalid selection.')
    ssid, strength, security = choices[int(n)-1]
    profile = profiles / ssid.encode().hex()
    public = security in ('Open', 'OWE')
    if public:
        if auto or profile.exists():
            raise ValueError('Saved protected network. Refusing open link.')
        warning = 'Unencrypted Wi-Fi. Connect once?' if security == 'Open' else 'Enhanced Open: identity not verified. Join?'
        if not confirm(warning, 'Connect'):
            return
        data = config(ssid, '', security)
    elif profile.exists():
        if auto:
            forget = False
        elif gui:
            if not edit_profile(profile, ssid, choices[int(n)-1][1] is not None):
                return
            forget = False
        else:
            forget = confirm('Forget saved key and return?', 'Forget')
        if forget:
            profile.unlink()
            return
        if protected(profile):
            if auto:
                return
            password = vault_prompt('Unlock the saved Wi-Fi profile.')
            if not password:
                return
            data = unseal(profile, profile.read_bytes(), password)
            del password
        else:
            data = profile.read_text()
        if (' key_mgmt=SAE' in data.splitlines()) != (security == 'WPA3'):
            raise ValueError('Security changed. Check router before forgetting.')
    else:
        password = panel('Password', ssid, 'Connect') if gui else getpass.getpass()
        if not password:
            return
        data = config(ssid, password, security)
        del password
    if strength == 'hidden':
        data = data.replace('network={\n', 'network={\n scan_ssid=1\n', 1)
    ctrl = state / 'ctrl'
    ctrl.mkdir(exist_ok=True)
    temp = state / 'current'
    try:
        temp.write_text(f'ctrl_interface={ctrl}\n' + data)
        run('/usr/sbin/wpa_supplicant', '-B', '-f', '/dev/null', '-D', 'nl80211',
            '-i', dev, '-c', str(temp))
        active.write_text(dev)
        for _ in range(20):
            if authenticated(control(dev, 'status'), security):
                status = run('/bin/wired', 'wifi', dev)
                temp.unlink(missing_ok=True)
                if profile.exists():
                    profile.touch()
                elif not auto and not public:
                    try:
                        if strength == 'hidden' and installed:
                            if confirm('Encrypt for manual hidden joins?', 'Encrypt'):
                                protect(profile, data.replace(' scan_ssid=1\n', ''))
                        else:
                            save_network(profile, data.replace(' scan_ssid=1\n', ''))
                    except (OSError, ImportError, ValueError) as error:
                        warning = str(error) if isinstance(error, ValueError) else 'Profile could not be saved.'
                        if gui:
                            panel('Message', warning)
                        else:
                            print(warning)
                if gui:
                    panel('Message', f'Connected via {security}: {ssid}')
                else:
                    print(status)
                return
            time.sleep(1)
        raise ValueError('Connection timed out. Check password and signal.')
    except BaseException:
        if active.exists():
            try:
                if lease.exists() and lease.read_text().strip() == dev:
                    run('/bin/wired', 'wifi-down')
            finally:
                stop(dev)
        raise
    finally:
        temp.unlink(missing_ok=True)


def control(dev, command):
    return run('/usr/sbin/wpa_cli', '-p', str(state / 'ctrl'), '-i', dev, command)


def stop(dev):
    if control(dev, 'terminate') != 'OK':
        raise ValueError('Cannot stop the wireless session.')
    (state / 'active').unlink(missing_ok=True)


if __name__ == '__main__':
    try:
        manage()
    except (OSError, ImportError, ValueError, subprocess.SubprocessError, EOFError, KeyboardInterrupt) as error:
        if gui:
            panel('Message', str(error) if isinstance(error, ValueError) else 'Connection failed. Check adapter and signal.')
        else:
            print('Wi-Fi:', error)
