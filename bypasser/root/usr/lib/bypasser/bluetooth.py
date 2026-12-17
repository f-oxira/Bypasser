"""On-demand BlueZ control over a dedicated, restricted bus."""
import asyncio
import os
from pathlib import Path
import re
import subprocess
import time


def panel(title, text, body=''):
    # A displayed pairing code must not appear in the process command line.
    env = dict(os.environ, BYPASSER_PAIRING_TEXT=text[:60])
    result = subprocess.run(['/bin/desk', '--prompt', 'bluetooth', title, '', body],
                            stdout=subprocess.PIPE, text=True, env=env)
    if result.returncode == 2:
        return ''
    result.check_returncode()
    return result.stdout.strip()


def bus_owner(name):
    result = subprocess.run(['/usr/bin/dbus-send', '--system', '--print-reply',
                             '--reply-timeout=1000', '--dest=org.freedesktop.DBus',
                             '/org/freedesktop/DBus', 'org.freedesktop.DBus.NameHasOwner',
                             'string:' + name], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, timeout=2, check=True)
    return 'boolean true' in result.stdout


def service(name, command):
    if bus_owner(name):
        return True
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(30):
        if bus_owner(name):
            return True
        if process.poll() is not None:
            break
        time.sleep(0.1)
    if process.poll() is None:
        process.terminate()
    return False


def start():
    if os.getuid():
        raise ValueError('Administrator required.')
    os.umask(0o077)
    directory = Path('/run/bypasser-bt')
    directory.mkdir(exist_ok=True)
    directory.chmod(0o711)
    os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=/run/bypasser-bt/bus'
    socket = directory / 'bus'
    if socket.exists():
        try:
            bus_owner('org.freedesktop.DBus')
        except subprocess.CalledProcessError:
            # A stale socket can survive a service exit in the same boot.
            socket.unlink(missing_ok=True)
    if not socket.exists():
        Path('/var/lib/dbus').mkdir(parents=True, exist_ok=True)
        subprocess.run(['/usr/bin/dbus-uuidgen', '--ensure'], check=True)
        subprocess.run(['/usr/bin/dbus-daemon', '--config-file=/etc/bluetooth-bus.conf',
                        '--fork', '--nopidfile'], check=True)
    # Socket group access does not grant management permissions on this bus.
    os.chown(socket, 0, 1000)
    socket.chmod(0o660)
    daemon = next((p for p in ('/usr/libexec/bluetooth/bluetoothd', '/usr/lib/bluetooth/bluetoothd')
                   if Path(p).is_file()), None)
    if not daemon or not service('org.bluez', [daemon, '--nodetach']):
        raise ValueError('BlueZ did not start. Check Bluetooth support.')
    if Path('/usr/bin/bluealsa').exists():
        service('org.bluealsa', ['/usr/bin/bluealsa', '-p', 'a2dp-source', '--initial-volume=45'])


def approve(device, member, body):
    # Only service requests for the device selected in this pairing session.
    if not body or body[0] != device:
        return False
    if member == 'RequestConfirmation':
        code = body[1]
        if not isinstance(code, int) or not 0 <= code <= 999999:
            return False
        return panel('Compare codes', f'Does the other device show {code:06d}?', 'Codes match') == 'y'
    if member == 'RequestAuthorization':
        return panel('No code', 'Pair without verifying a code?', 'Pair') == 'y'
    if member == 'DisplayPinCode':
        if not re.fullmatch('[A-Za-z0-9]{1,16}', body[1]):
            return False
        panel('Message', f'Enter {body[1]} on the other device.')
        return True
    if member == 'DisplayPasskey':
        if body[2] == 0:
            panel('Message', f'Type {body[1]:06d} on the keyboard, then Enter.')
        return True
    return False


async def pair(address):
    from dbus_next import Message, MessageType
    from dbus_next.aio import MessageBus
    bus = await MessageBus(bus_address=os.environ['DBUS_SYSTEM_BUS_ADDRESS']).connect()
    path = '/org/bypasser/Agent'

    async def call(destination, obj, interface, member, signature='', body=None):
        reply = await bus.call(Message(destination=destination, path=obj, interface=interface,
                                       member=member, signature=signature, body=body or []))
        if reply.message_type == MessageType.ERROR:
            raise ValueError('Pairing failed. Check device and retry.')
        return reply.body

    try:
        owner, = await call('org.freedesktop.DBus', '/org/freedesktop/DBus',
                            'org.freedesktop.DBus', 'GetNameOwner', 's', ['org.bluez'])
        objects, = await call(owner, '/', 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects')
        matches = [obj for obj, interfaces in objects.items() if 'org.bluez.Device1' in interfaces
                   and interfaces['org.bluez.Device1']['Address'].value.upper() == address.upper()]
        if len(matches) != 1:
            raise ValueError('Device unavailable or ambiguous. Refresh.')
        device = matches[0]

        def handle(msg):
            if (msg.message_type != MessageType.METHOD_CALL or msg.sender != owner or
                    msg.path != path or msg.interface != 'org.bluez.Agent1'):
                return None
            if msg.body == [device]:
                if msg.member == 'RequestPinCode':
                    pin = panel('PIN code', 'Enter the PIN supplied by the device.', 'Submit')
                    if re.fullmatch('[A-Za-z0-9]{1,16}', pin):
                        return Message.new_method_return(msg, 's', [pin])
                if msg.member == 'RequestPasskey':
                    value = panel('Passkey', 'Enter the six digits shown on the device.', 'Submit')
                    if re.fullmatch('[0-9]{6}', value):
                        return Message.new_method_return(msg, 'u', [int(value)])
            if msg.member in ('Cancel', 'Release') or approve(device, msg.member, msg.body):
                return Message.new_method_return(msg)
            return Message.new_error(msg, 'org.bluez.Error.Rejected', 'Not approved')

        bus.add_message_handler(handle)
        await call(owner, '/org/bluez', 'org.bluez.AgentManager1', 'RegisterAgent',
                   'os', [path, 'KeyboardDisplay'])
        await call(owner, device, 'org.bluez.Device1', 'Pair')
    finally:
        # BlueZ unregisters this application-specific agent on disconnection.
        bus.disconnect()


def ctl(*args, timeout=10):
    cmd = ['/usr/bin/bluetoothctl']
    # BlueZ holds the client open for the entire --timeout interval. Only
    # discovery needs it; all other calls terminate on the command reply.
    if args[0] == 'scan':
        cmd.extend(['--timeout', str(timeout)])
    if args[0] == 'pair':
        return asyncio.run(asyncio.wait_for(pair(args[1]), timeout=90))
    result = subprocess.run([*cmd, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors='replace', timeout=timeout+4)
    output = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', result.stdout)
    if 'No default controller' in output:
        raise ValueError('No Bluetooth adapter detected.')
    if (args[0] != 'scan' and result.returncode) or re.search(r'^Failed to ', output, re.M):
        raise ValueError('Bluetooth request failed. Check device.')
    return output


def devices(output):
    found = {}
    for line in output.split('\n'):
        match = re.fullmatch(r'Device ((?:[\dA-Fa-f]{2}:){5}[\dA-Fa-f]{2}) (.*)', line, re.ASCII)
        if match:
            name = re.sub('[^ -~]', '?', match[2]).strip()[:26]
            found[match[1]] = name or 'Unnamed device'
    return list(found.items())


def battery_level(info):
    value = re.search(r'^\s*Battery Percentage: (0x[0-9A-Fa-f]+|[0-9]+)', info, re.M)
    if not value:
        return None
    percent = int(value[1], 16 if value[1].startswith('0x') else 10)
    return percent if 0 <= percent <= 100 else None


def device_menu(address):
    info = ctl('info', address)
    flags = {line.strip() for line in info.splitlines()}
    paired = 'Paired: yes' in flags
    connected = 'Connected: yes' in flags
    actions = ['disconnect' if connected else 'connect'] if paired else ['pair']
    if paired:
        actions.extend(['untrust' if 'Trusted: yes' in flags else 'trust', 'remove'])
    rows = '\n'.join(f'{action.title()}\t{address}\tSelect' for action in actions)
    status = 'Connected' if connected else 'Paired' if paired else 'Not paired'
    if 'Trusted: yes' in flags:
        status += '   /   Trusted'
    charge = battery_level(info)
    if charge is not None:
        status += f'   /   Battery {charge}%'
    key = panel('Device', status, rows)
    if key not in ('1','2','3') or int(key)>len(actions):
        return
    action = actions[int(key)-1]
    if action in ('remove','pair','trust'):
        text = ('Pair with ' if action == 'pair' else action.title()+' ') + address
        if panel('Confirm', text, action.title()) != 'y':
            return
    ctl(action, address, timeout=30)
    if action != 'remove':
        flag = {'pair':'Paired', 'connect':'Connected', 'disconnect':'Connected',
                'trust':'Trusted', 'untrust':'Trusted'}[action]
        want = 'no' if action in ('disconnect','untrust') else 'yes'
        updated = ctl('info', address)
        if f'{flag}: {want}' not in {line.strip() for line in updated.splitlines()}:
            raise ValueError('Device did not confirm the change.')
    if action=='connect' and '0000110b-' in updated.lower():
        panel('Message', 'Connected. Select BT output in Sound.')
    else:
        panel('Message', action.title()+' completed.')


def device_rows(page, paired, connected):
    rows = []
    for addr, name in page:
        status = 'Connected' if addr in connected else 'Paired' if addr in paired else 'Nearby'
        detail = f'{addr}  {status}' if addr else 'Adapter'
        rows.append(f'{name}\t{detail}\tSelect')
    return '\n'.join(rows)


def manage():
    start()
    if 'Powered: yes' not in ctl('show'):
        if panel('Confirm', 'Enable Bluetooth and scan?', 'Turn on') != 'y':
            return
        ctl('power','on')
    offset = 0
    refresh = True
    while True:
        if refresh:
            ctl('scan','on',timeout=6)
            refresh = False
        items = devices(ctl('devices'))
        paired = dict(devices(ctl('devices', 'Paired')))
        connected = dict(devices(ctl('devices', 'Connected')))
        items.sort(key=lambda item: (item[0] not in connected, item[0] not in paired, item[1].casefold()))
        offset = min(offset, max(0,(len(items)-1)//3*3))
        page = items[offset:offset+3]
        rows = device_rows(page, paired, connected)
        key = panel('Networks', f'Bluetooth on   /   Page {offset//3+1} of {max(1,(len(items)+2)//3)}', rows)
        if not key:
            return
        if key=='o':
            if panel('Confirm', 'Disconnect devices and turn Bluetooth off?', 'Turn off') == 'y':
                ctl('power','off')
                return
        elif key=='r':
            refresh = True
            offset = 0
        elif key=='<':
            offset = max(0,offset-3)
        elif key=='>':
            offset += 3
        elif key in ('1','2','3') and int(key)<=len(page):
            addr = page[int(key)-1][0]
            device_menu(addr)


if __name__ == '__main__':
    try:
        manage()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
        panel('Message', str(error) if isinstance(error, ValueError) else 'Bluetooth service unavailable.')
