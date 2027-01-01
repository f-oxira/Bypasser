"""Read-only inventory. Exported snapshots omit device IDs and network names.

The separate local device-properties view includes bus addresses and generic
vendor/product IDs, but never serial numbers or network addresses.
"""
from pathlib import Path
import os
import json
import platform
import resource
import re
import shutil
import stat
import subprocess
import sys

PAGES = ('Storage', 'Drivers', 'Security', 'Updates')


def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ''


def secure_boot(root):
    variables = root/'sys/firmware/efi/efivars'
    guid = '-8be4df61-93ca-11d2-aa0d-00e098032b8c'
    try:
        enabled, setup = [(variables/(key+guid)).read_bytes()[4:5]
                          for key in ('SecureBoot', 'SetupMode')]
    except OSError:
        return 'Unknown'
    if enabled == b'\x01' and setup == b'\x00':
        return 'Enabled'
    return 'Disabled' if enabled == b'\x00' or setup == b'\x01' else 'Unknown'


def hardware(root):
    """A point-in-time inventory; never include serials, network IDs or paths."""
    classes = root/'sys/class'
    def count(pattern):
        return len(list(classes.glob(pattern)))
    def quantity(label, value):
        return f'{label}: {value}'
    cpu = read(root/'proc/cpuinfo').splitlines()
    threads = sum(line.partition(':')[0].strip()=='processor' for line in cpu)
    mem = {}
    for line in read(root/'proc/meminfo').splitlines():
        name, _, data = line.partition(':')
        split = data.split()
        if len(split)==2 and split[0].isdecimal() and split[1]=='kB':
            mem[name] = int(split[0])/1024**2
    memory = 'RAM: Unknown'
    if 'MemTotal' in mem and 'MemAvailable' in mem:
        memory = f"RAM: {mem['MemAvailable']:.1f} of {mem['MemTotal']:.1f} GiB available"
    load = read(root/'proc/loadavg').split()
    average = 'Load: Unknown'
    if len(load)>=3 and all(s.replace('.','',1).isdigit() for s in load[:3]):
        average = 'Load 1/5/15 min: '+' / '.join(load[:3])
    rows = [quantity('Logical CPUs',threads or 'Unknown'), memory, average,
            quantity('DRM render nodes',count('drm/renderD[0-9]*')),
            quantity('Connected outputs',sum(read(p)=='connected' for p in classes.glob('drm/*/status'))),
            quantity('Video input nodes',count('video4linux/video[0-9]*')),
            quantity('Sound cards',count('sound/card[0-9]*')),
            quantity('Playback devices',count('sound/pcm*p')),
            quantity('Capture devices',count('sound/pcm*c')),
            quantity('Wi-Fi radios',count('ieee80211/phy*')),
            quantity('Bluetooth adapters',count('bluetooth/hci[0-9]*')),
            quantity('Backlight controls',count('backlight/*'))]
    for node in sorted(classes.glob('power_supply/*')):
        if read(node/'type')=='Battery':
            charge = read(node/'capacity')
            status = read(node/'status')
            if status not in ('Charging','Discharging','Full','Not charging'):
                status = 'Unknown'
            percentage = charge+'%' if charge.isdecimal() and int(charge)<=100 else 'Unknown'
            rows.append(f'Battery: {percentage} / {status}')
    return rows


def driver_binding(node):
    """Return (state, name); missing, broken and unreadable are distinct."""
    link=node/'driver'
    try:
        mode=link.lstat().st_mode
    except FileNotFoundError:
        return ('unbound','') if node.exists() else ('unknown','')
    except OSError:
        return 'unknown',''
    if not stat.S_ISLNK(mode):
        return 'unknown',''
    try:
        name=link.resolve(strict=True).name
        name=''.join(c if c.isascii() and (c.isalnum() or c in '_-.') else '?' for c in name)[:30]
        return ('bound',name) if name else ('unknown','')
    except (OSError,RuntimeError):
        return 'unknown',''


def diagnostics(root=Path('/')):
    """Read only fixed kernel attributes. Never export device or network names."""
    classes = root/'sys/class'
    checks = {'Secure Boot': secure_boot(root)}
    for label, pattern in [('Storage','block/*/device'), ('Framebuffer','graphics/fb*'),
                           ('Wi-Fi','ieee80211/phy*'), ('Bluetooth','bluetooth/hci*'),
                           ('Audio output','sound/pcm*p'), ('Microphone input','sound/pcm*c'),
                           ('Input events','input/event*'), ('Backlight','backlight/*')]:
        directory, glob = pattern.split('/', 1)
        base = classes/directory
        checks[label] = ('Detected' if any(base.glob(glob)) else
                         'Not seen' if base.is_dir() else 'Unknown')
    links = [p for p in (classes/'net').glob('*') if (p/'device').exists()
             and not (p/'wireless').exists() and not (p/'phy80211').exists()
             and read(p/'type') == '1']
    checks['Ethernet'] = ('Link up' if any(read(p/'carrier')=='1' for p in links)
                          else 'Detected' if links else 'Unknown' if not (classes/'net').is_dir() else 'Not seen')
    batteries = [p for p in (classes/'power_supply').glob('*') if read(p/'type')=='Battery']
    checks['Battery'] = ('Detected' if batteries else 'Not seen' if (classes/'power_supply').is_dir() else 'Unknown')
    # Only inspect endpoint classes that normally need a driver. USB drivers
    # bind to interfaces, not necessarily to the parent device.
    for bus, field, groups in [
        ('pci','class',{'01':'storage','02':'network','03':'display','04':'media','0c':'bus'}),
        ('usb','bInterfaceClass',{'01':'audio','03':'input','08':'storage','0e':'video','e0':'wireless'})]:
        devices = root/'sys/bus'/bus/'devices'
        counts = {}
        uncertain = {}
        scanned = 0
        for node in devices.glob('*'):
            raw = read(node/field).lower().removeprefix('0x')
            if not re.fullmatch(r'[0-9a-f]{6}' if bus=='pci' else r'[0-9a-f]{2}', raw):
                continue
            code = raw[:2]
            if code not in groups:
                continue
            scanned += 1
            state, _ = driver_binding(node)
            group = groups[code]
            if state == 'unbound':
                counts[group] = counts.get(group,0)+1
            elif state == 'unknown':
                uncertain[group] = uncertain.get(group,0)+1
        label = bus.upper()
        checks[label+' endpoints'] = str(scanned) if devices.is_dir() else 'Unknown'
        for group, count in sorted(counts.items()):
            checks[label+' '+group] = f'{count} unbound; review'
        for group, count in sorted(uncertain.items()):
            checks[label+' '+group+' unknown'] = f'{count} binding(s); refresh'
    return checks



def device_inventory(root=Path('/')):
    """Individual PCI devices and USB interfaces; no serials or network addresses.

    This is a snapshot, not a health check. USB device parents are intentionally
    omitted because drivers normally bind to interfaces instead.
    """
    import re
    entries = []
    fields = (('pci', r'[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]', 'class'),
              ('usb', r'[0-9]+-[0-9]+(?:\.[0-9]+)*:[0-9]+\.[0-9]+', 'bInterfaceClass'))
    for bus, pattern, class_field in fields:
        for node in sorted((root/'sys/bus'/bus/'devices').glob('*')):
            if not re.fullmatch(pattern, node.name):
                continue
            # Remember the interface backing this row, not only its reusable
            # bus address. This remains a snapshot, not a physical identity.
            try:
                info = node.stat()
                identity = (info.st_dev, info.st_ino)
            except OSError:
                continue
            code = read(node/class_field).lower()
            # PCI class includes base, subclass and programming-interface bytes;
            # USB interface class is exactly one byte. Reject partial reads.
            if not re.fullmatch(r'(?:0x)?[0-9a-f]{6}' if bus=='pci' else r'(?:0x)?[0-9a-f]{2}', code):
                continue
            # The row may vanish while it is read; never present a broken
            # binding link as a confirmed driver or a confirmed absence.
            if not node.exists():
                continue
            state, binding = driver_binding(node)
            ids = []
            try:
                parent = node if bus == 'pci' else node.resolve(strict=True).parent
                for field in (('vendor','device') if bus=='pci' else ('idVendor','idProduct')):
                    value = read(parent/field).lower().removeprefix('0x')
                    ids.append(value if re.fullmatch(r'[0-9a-f]{4}', value) else '????')
            except (OSError, RuntimeError):
                # A USB interface can vanish as it is being enumerated.
                continue
            try:
                info = node.stat()
                if (info.st_dev, info.st_ino) != identity:
                    continue
            except OSError:
                continue
            description = ''
            if bus == 'usb':
                # USB descriptors are useful for identifying peripherals. Keep
                # them printable and bounded; never read or expose serials.
                labels = []
                for field in ('manufacturer', 'product'):
                    value = read(parent/field)
                    value = ' '.join(''.join(
                        char if char.isascii() and char.isprintable() else ' '
                        for char in value).split())[:34]
                    if value and value not in labels:
                        labels.append(value)
                description = ' '.join(labels)[:34]
            row = {'bus': bus.upper(), 'address': node.name, 'class': code,
                   'driver': binding, 'binding': state, 'ids': ':'.join(ids),
                   'description': description}
            if bus == 'usb':
                row['_identity'] = identity  # internal only; never exported
            entries.append(row)
    return entries



def device_class(device):
    """Return a broad class hint; subclasses and device models may vary."""
    code = device.get('class', '').removeprefix('0x')
    bus = device.get('bus')
    group = code[:2] if bus == 'PCI' and len(code) == 6 else code
    labels = {('PCI','01'):'Storage', ('PCI','02'):'Network',
              ('PCI','03'):'Display', ('PCI','04'):'Multimedia',
              ('PCI','0c'):'Serial bus', ('USB','01'):'Audio',
              ('USB','03'):'HID', ('USB','07'):'Printer',
              ('USB','08'):'Storage', ('USB','0e'):'Video',
              ('USB','e0'):'Wireless'}
    return labels.get((bus,group),'Other / unknown')


def device_advice(device):
    """Suggestions, not a diagnosis; an unbound endpoint may be intentional."""
    code = device.get('class', '').removeprefix('0x')
    # PCI class is the first byte of a six-digit code; USB interfaces expose
    # their one-byte class directly. A class is a hint, not identification.
    group = code[:2] if device.get('bus') == 'PCI' and len(code) == 6 else code
    advice = {
        ('PCI', '01'): 'Check storage connection and disk health.',
        ('PCI', '02'): 'Check network settings and radio power.',
        ('PCI', '03'): 'Check display connection and resolution.',
        ('PCI', '04'): 'Check media settings and device access.',
        ('USB', '01'): 'Check sound settings and input access.',
        ('USB', '03'): 'Check input settings and connections.',
        ('USB', '07'): 'Check printer queue and connection.',
        ('USB', '08'): 'Safely reconnect removable storage.',
        ('USB', '0e'): 'Check camera permissions and connection.',
        ('USB', 'e0'): 'Check network settings and radio power.',
    }.get((device.get('bus'), group), 'Check device power and connections.')
    if device.get('binding') == 'unknown':
        return ['Driver binding could not be read.', 'Refresh or reconnect the device.',
                'Check compatibility and kernel updates.', advice]
    if not device['driver']:
        return ['No driver binding is visible.', 'Some devices are intentionally unbound.',
                'Check compatibility and kernel updates.', advice]
    return ['A driver is bound; function is not tested.', advice,
            'Review permissions and app settings.', 'Use hardware reports for more detail.']


def snapshot(root=Path('/')):
    import time
    return {'schema':1, 'timestamp_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
            'scope':'Read-only detection, not physical verification',
            'checks':diagnostics(root), 'inventory':hardware(root)}


def save_snapshot(data, home):
    import tempfile
    # Exclusive creation, mode 0600; never follow or replace an existing report.
    with tempfile.NamedTemporaryFile(mode='w', dir=home, prefix='hardware-', suffix='.json', delete=False) as out:
        json.dump(data,out,indent=2)
        out.write('\n')
    return Path(out.name)



def mount_devices(root):
    """Snapshot mounted device numbers, without exporting mount paths.

    None means the table could not be trusted. This view is limited to the
    current mount namespace and is never an authorization to modify a disk.
    """
    try:
        lines=(root/'proc/self/mountinfo').read_text().splitlines()
        if not lines:
            return None
        devices=set()
        for line in lines:
            fields=line.split()
            separator=fields.index('-')
            if (separator<6 or len(fields)!=separator+4
                    or not re.fullmatch(r'[0-9]+',fields[0])
                    or not re.fullmatch(r'[0-9]+',fields[1])
                    or not re.fullmatch(r'[0-9]+:[0-9]+',fields[2])
                    or not fields[3].startswith('/') or not fields[4].startswith('/')):
                return None
            devices.add(fields[2])
        return devices
    except (OSError,UnicodeError,ValueError,IndexError):
        return None


def swap_devices(root):
    """Snapshot directly referenced swap devices/files, never their paths.

    Unreadable entries make the whole result unknown. A mapped swap device
    does not identify its underlying disks. This is not a safety check.
    """
    try:
        lines=(root/'proc/swaps').read_text().splitlines()
        if not lines or lines[0].split()!=['Filename','Type','Size','Used','Priority']:
            return None
        devices=set()
        for line in lines[1:]:
            fields=line.split()
            if (len(fields)!=5 or fields[1] not in ('partition','file') or
                    not fields[2].isascii() or not fields[2].isdecimal() or
                    not fields[3].isascii() or not fields[3].isdecimal() or
                    not re.fullmatch(r'-?[0-9]+',fields[4])):
                return None
            name=re.sub(r'\\([0-7]{3})',lambda m:chr(int(m.group(1),8)),fields[0])
            path=Path(name)
            if not path.is_absolute() or '..' in path.parts or '\0' in name:
                return None
            info=(root/name.lstrip('/')).stat()
            if fields[1]=='partition' and stat.S_ISBLK(info.st_mode):
                number=info.st_rdev
            elif fields[1]=='file' and stat.S_ISREG(info.st_mode):
                number=info.st_dev
            else:
                return None
            devices.add(f'{os.major(number)}:{os.minor(number)}')
        return devices
    except (OSError,UnicodeError,ValueError,OverflowError):
        return None


def partition_extent(part):
    """Return validated Linux sysfs geometry in 512-byte sectors.

    This is display metadata only. It is not a partition-table parser and
    must never be used as authority for a write or resize operation.
    """
    number=read(part/'partition')
    start=read(part/'start')
    size=read(part/'size')
    if (not number.isascii() or not number.isdecimal() or int(number)<1
            or not start.isascii() or not start.isdecimal()
            or not size.isascii() or not size.isdecimal() or int(size)<1):
        return None
    start=int(start)
    size=int(size)
    if start<1 or start+size-1>2**63-1:
        return None
    return {'number':int(number),'start':start,'size':size,'end':start+size-1}



def parse_blkid_export(output):
    """Accept only a small, bounded subset of util-linux blkid export data."""
    if not isinstance(output, str) or len(output) > 4096:
        return None
    fields = {}
    for line in output.splitlines():
        if not line or '=' not in line:
            return None
        key, value = line.split('=', 1)
        if key not in ('TYPE', 'USAGE', 'PTTYPE') or key in fields:
            return None
        if not re.fullmatch(r'[A-Za-z0-9_.+-]{1,32}', value):
            return None
        fields[key] = value
    return fields or None


def probe_block_metadata(name, root=Path('/'), executable=Path('/usr/sbin/blkid')):
    """Read signatures only after matching a /dev block node to sysfs identity.

    A probe is advisory metadata, not proof that a disk is safe to modify.
    """
    if not re.fullmatch(r'[a-zA-Z0-9]+', name):
        return None
    sysfs = root/'sys/class/block'/name
    number = read(sysfs/'dev')
    if not re.fullmatch(r'[0-9]+:[0-9]+', number):
        return None
    try:
        node = root/'dev'/name
        info = node.stat()
        if not stat.S_ISBLK(info.st_mode):
            return None
        if f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}' != number:
            return None
        result = subprocess.run(
            [str(executable), '-p', '-o', 'export', '-s', 'TYPE', '-s', 'USAGE', '-s', 'PTTYPE', '--', str(node)],
            check=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, timeout=3)
        if result.returncode != 0:
            return None
        return parse_blkid_export(result.stdout)
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None


def block_observations(part, mounts, swaps=None):
    """Report observed flags, not whether a block device is safe to change."""
    number=read(part/'dev')
    if mounts is None or not re.fullmatch(r'[0-9]+:[0-9]+',number):
        mounted='unknown'
    else:
        mounted='mounted' if number in mounts else 'not observed'
    ro={'0':'no','1':'yes'}.get(read(part/'ro'),'unknown')
    try:
        held='present' if any((part/'holders').iterdir()) else 'not seen'
    except OSError:
        held='unknown'
    swap=('unknown' if swaps is None or not re.fullmatch(r'[0-9]+:[0-9]+',number) else
          'observed' if number in swaps else 'not observed')
    return [f'  Mount: {mounted}', f'  Read-only: {ro} / Holders: {held}', f'  Swap: {swap}']


def report(page, root=Path('/'), home=None):
    home = home or Path.home()
    installed = (root/'etc/installed').exists()
    if page == 'Hardware':
        return hardware(root)
    if page == 'Storage':
        rows = ['Installed system' if installed else 'Live session / changes are temporary',
                'Read-only inventory; no partition writes.',
                'Resize: unavailable until offline safety checks exist.',
                'Snapshots are not safe-to-format checks.']
        mounts=mount_devices(root)
        swaps=swap_devices(root)
        for label, path in [('System', root), ('Home', home)]:
            total, _, free = shutil.disk_usage(path)
            rows.append(f'{label}: {free/2**30:.1f} of {total/2**30:.1f} GiB free')
        for disk in sorted((root/'sys/block').glob('*')):
            sectors = read(disk/'size')
            if disk.name.startswith(('sd','vd','nvme','mmcblk')) and sectors.isdecimal():
                flags = []
                if read(disk/'ro') == '1':
                    flags.append('read only')
                if read(disk/'removable') == '1':
                    flags.append('removable')
                rows.append(f'{disk.name}   /   {int(sectors)/2**21:.1f} GiB ' + ', '.join(flags))
                metadata = probe_block_metadata(disk.name, root)
                rows.append('  Partition table: ' + (metadata or {}).get('PTTYPE', 'Unknown'))
                rows.extend(block_observations(disk,mounts,swaps))
                for marker in sorted(disk.glob('*/partition')):
                    part=marker.parent
                    extent=partition_extent(part)
                    if extent is None:
                        rows.append(f'  {part.name}: geometry unavailable')
                        continue
                    suffix = ''
                    for holder in (part/'holders').glob('dm-*'):
                        if read(holder/'dm/uuid').startswith('CRYPT-LUKS'):
                            suffix = ' / LUKS open'
                    rows.append(
                        f"  {part.name}   {extent['size']/2048:.0f} MiB"
                        f" / start {extent['start']} / end {extent['end']}{suffix}")
                    rows.extend(block_observations(part,mounts,swaps))
                    part_metadata = probe_block_metadata(part.name, root)
                    rows.append('  Filesystem: ' + (part_metadata or {}).get('TYPE', 'Unknown'))
        return rows
    if page == 'Drivers':
        rows = ['Kernel   /   ' + platform.release()[:26]]
        for bus in ('pci','usb'):
            devices = list((root/'sys/bus'/bus/'devices').glob('*'))
            drivers = set()
            uncertain = 0
            for device in devices:
                link = device/'driver'
                try:
                    mode = link.lstat().st_mode
                    if not stat.S_ISLNK(mode):
                        uncertain += 1
                        continue
                    name = link.resolve(strict=True).name
                    name = ''.join(c if c.isascii() and (c.isalnum() or c in '_-.') else '?' for c in name)[:30]
                    if not name:
                        uncertain += 1
                    else:
                        drivers.add(name)
                except FileNotFoundError:
                    # Missing link is normally unbound; a broken target is unknown.
                    if link.is_symlink() or not device.exists():
                        uncertain += 1
                except (OSError, RuntimeError):
                    uncertain += 1
            rows.append(f'{bus.upper()}   /   {len(devices)} devices, {len(drivers)} drivers')
            if uncertain:
                rows.append(f'{uncertain} binding(s) unknown / refresh')
            rows.extend(sorted(drivers))
        return rows
    if page == 'Security':
        return ['Firewall startup: ' + ('Loaded' if (root/'run/firewall-ready').exists() else 'Not confirmed'),
                'UEFI Secure Boot: ' + secure_boot(root),
                'Root mapping: ' + ('Live' if not installed else ('dm-crypt' if read(root/'sys/dev/block'/f'{os.major(root.stat().st_dev)}:{os.minor(root.stat().st_dev)}'/'dm/uuid').startswith('CRYPT-LUKS') else 'Not confirmed')),
                'App sandbox: ' + ('Installed' if (root/'usr/bin/bwrap').is_file() else 'Missing'),
                'Core dumps: ' + ('Disabled' if resource.getrlimit(resource.RLIMIT_CORE)[0] == 0 else 'Allowed'),
                'Session: ' + ('Administrator' if not os.getuid() else 'Owner' if os.getuid()==1000 and (root/'etc/installed').exists() else 'Standard user')]
    if page == 'Updates':
        packages = list((home/'.local/share/bpm').glob('*/manifest.json'))
        clock = 'Off'
        if (root/'etc/bypasser-clock').exists():
            clock = 'Synced' if (root/'run/clock-synced').exists() else 'Waiting for agreement'
        return ['BPM apps and dependencies: ' + str(len(packages)),
                *[title + ('Configured' if (root/f'etc/bypasser/{name}.pub').is_file() else 'No key')
                  for title, name in [('Publisher: ', 'catalogue'), ('OS releases: ', 'release')]],
                'Auto-update subscriptions: ' + str(len(list((home/'.local/share/bpm/.automatic').glob('*.url')))),
                'Automatic time: ' + clock, 'Check ISO: verify-release FILE']
    raise ValueError(page)


def gui():
    page, start = 0, 0
    saved = None
    status = None
    while True:
        title = 'Hardware' if page==4 else PAGES[page]
        if page == 4:
            data = snapshot()
            rows = [saved or 'Detection only / not a device test',
                    *[f'{k}: {v}' for k,v in data['checks'].items()], *data['inventory']]
        else:
            rows = report(title)
        if page == 3 and status:
            rows[-1] = status
        start = min(start, (len(rows)-1)//6*6)
        body = '\n'.join(line[:42] for line in rows[start:start+6])
        result = subprocess.run(['/bin/desk','--prompt','manage',title,
                                 f'{start//6+1} / {(len(rows)+5)//6}',body], capture_output=True, text=True)
        key = result.stdout.strip()
        if result.returncode or not key:
            return
        if key in '1234':
            page, start = int(key)-1, 0
        elif key == 'd' and page in (1,4):
            page, start = (4 if page==1 else 1), 0
        elif key == 's' and page == 4 and os.getuid():
            try:
                saved = 'Saved ~/' + save_snapshot(data,Path.home()).name
            except OSError:
                saved = 'Cannot save report in home folder'
            start = 0
        elif key == 'b' and page == 0 and os.getuid():
            subprocess.run(['/usr/bin/python3','-I','/usr/lib/bypasser/recycle.py'])
        elif key == "s" and page == 2 and os.getuid():
            subprocess.run(["/bin/shield", "gui"])
        elif key == 'p' and page == 2 and os.getuid():
            subprocess.run(['/bin/app-permissions', 'brave', '--gui'])
        elif key == 'm' and page == 3 and os.getuid():
            subprocess.run(['/usr/bin/python3', '-I', '/usr/lib/bypasser/update_manager.py'])
        elif key == 'g' and page==3 and os.getuid():
            subprocess.run(['/bin/bypass-update','gui'])
        elif key == 's' and page == 3 and os.getuid():
            if not any((Path.home()/'.local/share/bpm/.automatic').glob('*.url')):
                status = 'No subscriptions. Use bpm auto-on.'
                continue
            try:
                result = subprocess.run(['/bin/bpm', 'sync'], timeout=120,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                status = 'Sync finished' if not result.returncode else 'Sync failed. Run bpm sync for details.'
            except subprocess.TimeoutExpired:
                status = 'Sync timed out. Check your connection.'
        elif key in '<>':
            start = max(0, start + (6 if key == '>' else -6))


if __name__ == '__main__':
    if sys.argv[1:] == ['--compare']:
        before = snapshot()
        try:
            print('Connect a peripheral or cable, then press Enter to rescan:',file=sys.stderr)
            input()
        except EOFError:
            raise SystemExit('Interactive terminal required')
        after = snapshot()
        old, new = before['checks'], after['checks']
        changes = {key:[old.get(key),new.get(key)] for key in sorted(old.keys() | new.keys())
                   if old.get(key)!=new.get(key)}
        print(json.dumps({'changes':changes, 'before':before, 'after':after},indent=2))
    elif sys.argv[1:] == ['--diagnose']:
        print(json.dumps(snapshot(),indent=2))
    elif sys.argv[1:] == ['--save']:
        if not os.getuid():
            raise SystemExit('Save reports as a regular user.')
        try:
            print(save_snapshot(snapshot(),Path.home()))
        except OSError:
            raise SystemExit('Cannot save report in home folder')
    elif sys.argv[1:] == ['--gui']:
        gui()
    else:
        for title in (*PAGES, 'Hardware'):
            print(title, *report(title), sep='\n  ')
