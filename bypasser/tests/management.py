import socket
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
from account import change
from manager import report, secure_boot

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    assert secure_boot(root) == 'Unknown'
    variables = root/'sys/firmware/efi/efivars'
    variables.mkdir(parents=True)
    for name, flag in [('SecureBoot',1),('SetupMode',0)]:
        path = variables/(name+'-8be4df61-93ca-11d2-aa0d-00e098032b8c')
        path.write_bytes(bytes(4)+bytes([flag]))
    assert secure_boot(root) == 'Enabled'
    path.write_bytes(bytes(4)+b'\x01')
    assert secure_boot(root) == 'Disabled'
    assert 'Not confirmed' in report('Security', root, root)[0]
    assert 'No key' in report('Updates', root, root)[1]
    assert 'Live session' in report('Storage', root, root)[0]
    assert 'Kernel' in report('Drivers', root, root)[0]

# A hot-unplugged, malformed or looping driver link must not crash Driver Manager.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    devices=root/'sys/bus/pci/devices'
    for name in ('bound','broken','loop','unbound','malformed'):
        (devices/name).mkdir(parents=True)
    driver=root/'drivers/example'
    driver.mkdir(parents=True)
    (devices/'bound/driver').symlink_to(driver)
    (devices/'broken/driver').symlink_to(root/'missing')
    (devices/'loop/driver').symlink_to(devices/'loop/driver')
    (devices/'malformed/driver').write_text('not a link')
    rows=report('Drivers',root,root)
    assert 'PCI   /   5 devices, 1 drivers' in rows
    assert '3 binding(s) unknown / refresh' in rows and 'example' in rows
    assert 'missing' not in rows
print('Driver report tolerates broken and malformed binding links.')

left,right=socket.socketpair(type=socket.SOCK_SEQPACKET)
with left,right:
    def show(title, message, info=False):
        if info:
            messages.append(title)
        else:
            return next(inputs)
    messages=[]
    inputs=iter([b'original test',b'different test',b'bad confirm'])
    change(left,show)
    assert messages==['Not changed']
    right.send(b'\0')
    inputs=iter([b'original test',b'different test',b'different test'])
    change(left,show)
    assert messages[-1]=='Password changed'
    assert right.recv(132)==b'\0Poriginal test\0different test\0'
print('Security status, system inventory and account change flow passed.')

from recovery import recover
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    prefs = home/'.bypasser-desktop'
    notes = home/'Notes.txt'
    notes.write_text('keep')
    prefs.write_bytes(b'old')
    saved = recover(home,'reset')
    assert not prefs.exists() and saved in recover(home,'list')
    prefs.write_bytes(b'new')
    rollback = recover(home,'restore',saved)
    assert prefs.read_bytes()==b'old' and notes.read_text()=='keep'
    recover(home,'restore',rollback)
    assert prefs.read_bytes()==b'new'
    (home/'.bypasser-avatar').symlink_to(notes)
    try:
        recover(home,'reset')
        assert False
    except OSError:
        assert notes.read_text()=='keep' and prefs.read_bytes()==b'new'
print('Desktop recovery, rollback and symlink refusal passed.')

from permissions import policy, sandbox
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    assert policy(home,'brave')['downloads'] and not policy(home,'notion')['downloads']
    for permission in ('network','playback','downloads'):
        policy(home,'brave',permission,False)
    args = sandbox(home,'brave',['/bin/true'],None)
    assert '--share-net' not in args and '--dev-bind' not in args and '/home/app/Downloads' not in args
    assert str(home) not in args and '/etc/shadow' not in args
    assert policy(home,'discord')['network']
    assert "/tmp/app-gain" not in args
    playback=sandbox(home,"discord",["/bin/true"],None)
    assert str(home/".volume-discord") in playback and "/tmp/app-gain" in playback
    assert "/usr/share/bypasser/volume.conf" in playback
    (home/'.local/share/bypasser-clients/notion').symlink_to(home)
    try:
        sandbox(home,'notion',['/bin/true'],None)
        assert False
    except ValueError:
        pass
print('Per-app capabilities and symlink checks passed.')

from permissions import gui
from types import SimpleNamespace
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp).resolve()
    keys=iter(['2','n','a','d',''])
    gui(home,'brave',lambda *a,**kw: SimpleNamespace(returncode=0,stdout=next(keys)))
    assert policy(home,'notion')==dict(network=False,playback=False,downloads=True,microphone=False,camera=False)
    assert not policy(home,'brave')['camera'] and policy(home,'brave')['downloads']
print('Graphical app permission selection and persistence passed.')

from clock_sync import sync, SOURCES


def simulate(a, b, now, ticks=(0,1,2), flags=(True,True,True)):
    changes=[]
    times=iter(ticks)
    allowed=iter(flags)
    values=dict(zip(SOURCES,[a,b]))
    ok=sync(lambda:next(allowed), values.__getitem__, lambda:now, lambda:next(times),
            lambda clock, target: changes.append(target))
    return ok,changes


assert simulate(100,101,81)==(True,[101])
assert simulate(100,101,102)==(True,[])
assert simulate(100,101,125)==(True,[101])
assert simulate(100,101,500)==(False,[])
assert simulate(100,120,90)==(False,[])
assert simulate(100,101,90,(0,12,13))==(False,[])
for flags in [(False,), (True,False), (True,True,False)]:
    assert simulate(100,101,90,flags=flags)==(False,[])
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    disk=root/'sys/block/vda'
    part=disk/'vda2'
    holder=part/'holders/dm-0/dm'
    holder.mkdir(parents=True)
    (holder/'uuid').write_text('CRYPT-LUKS2-DO-NOT-DISPLAY')
    (disk/'size').write_text('20971520')
    (part/'partition').write_text('2')
    (part/'start').write_text('2048')
    (part/'size').write_text('10485760')
    (disk/'ro').write_text('1')
    (disk/'dev').write_text('254:0')
    (disk/'holders').mkdir()
    rows='\n'.join(report('Storage',root,root))
    assert 'read only' in rows and '5120 MiB / LUKS open' in rows and 'DO-NOT' not in rows
    assert 'Snapshots are not safe-to-format checks.' in rows
    assert 'Mount: unknown' in rows and 'Read-only: unknown / Holders: present' in rows
    (part/'dev').write_text('254:2')
    (part/'ro').write_text('1')
    mountinfo=root/'proc/self/mountinfo'
    mountinfo.parent.mkdir(parents=True)
    mountinfo.write_text('30 21 254:2 /private /secret-mount rw - ext4 /dev/vda2 rw\n')
    rows='\n'.join(report('Storage',root,root))
    assert 'Mount: mounted' in rows and 'Read-only: yes / Holders: present' in rows
    assert '/private' not in rows and '/secret-mount' not in rows and '/dev/vda2' not in rows
    # A filesystem can be mounted directly on a whole disk; keep its state
    # separate from the state of each partition.
    mountinfo.write_text('30 21 254:0 / /direct rw - ext4 /dev/vda rw\n')
    rows=report('Storage',root,root)
    disk_row=next(i for i,row in enumerate(rows) if row.startswith('vda   /'))
    part_row=next(i for i,row in enumerate(rows) if row.startswith('  vda2'))
    assert rows[disk_row+1]=='  Mount: mounted'
    assert rows[part_row+1]=='  Mount: not observed'
    assert '/direct' not in '\n'.join(rows)
    mountinfo.write_text('30 21 254:2 / /mnt rw - ext4 /dev/vda2 rw\ninvalid\n')
    rows='\n'.join(report('Storage',root,root))
    assert 'Mount: unknown' in rows and 'Read-only: yes / Holders: present' in rows
    mountinfo.write_text('30 21 254:3 / /mnt rw - ext4 /dev/vda3 rw\n')
    (part/'ro').write_text('0')
    import shutil
    shutil.rmtree(part/'holders')
    (part/'holders').mkdir()
    rows='\n'.join(report('Storage',root,root))
    assert 'Mount: not observed' in rows and 'Read-only: no / Holders: not seen' in rows
    shutil.rmtree(part/'holders')
    rows='\n'.join(report('Storage',root,root))
    assert 'Read-only: no / Holders: unknown' in rows
    assert all(len(row)<=42 for row in report('Storage',root,root) if row.startswith(('  Mount:', '  Read-only:')))
print('Clock agreement, drift limits, cancellation and disk inventory passed.')

# A malformed mountinfo record cannot support an absence claim, even when a
# separate valid record happens to contain a known disk. Optional propagation
# fields and kernel-escaped spaces remain valid and never reveal paths.
from manager import mount_devices
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    table=root/'proc/self/mountinfo'
    table.parent.mkdir(parents=True)
    valid='30 21 254:2 /private\\040root /secret\\040mount rw shared:2 - ext4 /dev/vda2 rw\n'
    table.write_text(valid)
    assert mount_devices(root)=={'254:2'}
    for malformed in (
        '٣٠ 21 254:3 / /mnt rw - ext4 /dev/vda3 rw',
        '30 ٢١ 254:3 / /mnt rw - ext4 /dev/vda3 rw',
        '30 21 254:3 relative /mnt rw - ext4 /dev/vda3 rw',
        '30 21 254:3 / relative rw - ext4 /dev/vda3 rw',
        '30 21 254:3 / /mnt rw - ext4 /dev/vda3 rw extra',
        '30 21 254:3 / /mnt rw - ext4 /dev/vda3',
    ):
        table.write_text(valid+malformed+'\n')
        assert mount_devices(root) is None
print('Mount observations reject malformed records and accept propagation fields.')

from recovery import gui as recovery_gui
from unittest.mock import patch
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    prefs=home/'.bypasser-desktop'
    avatar=home/'.bypasser-avatar'
    prefs.write_bytes(b'original preferences')
    avatar.write_bytes(b'original avatar')
    saved=recover(home,'backup')
    prefs.write_bytes(b'edited preferences')
    avatar.write_bytes(b'edited avatar')
    original=Path.replace
    def fail_second(path,dest):
        if dest==avatar:
            raise OSError('simulated replacement error')
        return original(path,dest)
    with patch.object(Path,'replace',fail_second):
        try:
            recover(home,'restore',saved)
            assert False
        except OSError:
            assert prefs.read_bytes()==b'edited preferences' and avatar.read_bytes()==b'edited avatar'
    (home/'.bypasser-recovery'/saved/avatar.name).unlink()
    try:
        recover(home,'restore',saved)
        assert False
    except ValueError:
        assert prefs.read_bytes()==b'edited preferences'
    # Old snapshot is deliberately corrupt; do not depend on filesystem timestamp granularity.
    import os
    os.utime(home/'.bypasser-recovery'/saved,(1,1))
    replies=iter(['b','d','cancel',''])
    assert recovery_gui(home,lambda *_:next(replies))==0 and prefs.exists()
    replies=iter(['d','RESET',''])
    assert recovery_gui(home,lambda *_:next(replies))==42 and not prefs.exists()
    replies=iter(['1','RESTORE',''])
    assert recovery_gui(home,lambda *_:next(replies))==42
    assert prefs.read_bytes()==b'edited preferences' and avatar.read_bytes()==b'edited avatar'
print('Snapshot integrity, interrupted replacement rollback and graphical reset/restore passed.')

from permissions import devices
import json
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    old=home/'.config/bypasser-permissions/discord.json'
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps(dict(network=True,playback=True,downloads=False)))
    flags=policy(home,'discord')
    assert not flags['microphone'] and not flags['camera']
    (home/'snd').mkdir()
    for name in ('video0','video1bad','snd/pcmC0D0c','snd/pcmC0D0p','snd/controlC0','snd/timer'):
        (home/name).touch()
    with patch.object(Path,'is_char_device',return_value=True):
        assert '/dev/snd/timer' in devices(flags,home)
        assert '/dev/snd/timer' not in devices(dict(flags,playback=False,microphone=False),home)
        assert '/dev/snd/timer' in devices(dict(flags,playback=False,microphone=True),home)
        assert '/dev/video0' not in devices(flags,home)
        assert '/dev/snd/pcmC0D0c' not in devices(flags,home)
        flags=policy(home,'discord','microphone',True)
        assert '/dev/snd/pcmC0D0c' in devices(flags,home)
        flags=policy(home,'discord','camera',True)
        assert '/dev/video0' in devices(flags,home) and '/dev/video1bad' not in devices(flags,home)
        assert not policy(home,'notion')['microphone']
    cmd=sandbox(home,'prism',['/opt/PrismLauncher/AppRun'],None)
    assert 'JAVA_HOME' in cmd and '/usr/lib/jvm/java-21-openjdk-amd64' in cmd
print('Device grant isolation, legacy permissions and Prism Java passed.')

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    assert 'RAM: Unknown' in report('Hardware', root)
    for key, value in {'proc/meminfo':'MemTotal: 4194304 kB\nMemAvailable: 1048576 kB\n',
                       'proc/cpuinfo':'processor : 0\nprocessor : 1\nSerial : private',
                       'proc/loadavg':'0.10 0.20 0.30 2/40 123',
                       'sys/class/drm/card0-HDMI-A-1/status':'connected',
                       'sys/class/drm/card0-DP-1/status':'disconnected',
                       'sys/class/sound/pcmC0D0c/dev':'116:1',
                       'sys/class/power_supply/BAT0/type':'Battery',
                       'sys/class/power_supply/BAT0/status':'Charging',
                       'sys/class/power_supply/BAT0/capacity':'71'}.items():
        path = root/key
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(value)
    rows = report('Hardware', root)
    assert 'Logical CPUs: 2' in rows and 'RAM: 1.0 of 4.0 GiB available' in rows
    assert 'Connected outputs: 1' in rows and 'Battery: 71% / Charging' in rows
    assert 'Capture devices: 1' in rows and 'private' not in str(rows)
print('Read-only hardware and memory inventory passed.')

from account import add_user
left,right=socket.socketpair(type=socket.SOCK_SEQPACKET)
with left,right:
    inputs=iter([b'original test',b'different test',b'different test'])
    add_user(left,b'../root',show)
    assert messages[-1]=='Not added'
    right.send(b'\0')
    add_user(left,b'sam',show)
    assert messages[-1]=='User added'
    assert right.recv(160)==b'\0Aoriginal test\0sam\0different test\0'

from manager import snapshot, save_snapshot
import json
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    assert snapshot(root)['checks']['Wi-Fi']=='Unknown'
    for bus, field, code in [('pci','class','0x020000'),('usb','bInterfaceClass','03')]:
        device=root/'sys/bus'/bus/'devices/private-id'
        device.mkdir(parents=True)
        (device/field).write_text(code)
    net=root/'sys/class/net/private-name'
    (net/'device').mkdir(parents=True)
    (net/'type').write_text('1')
    (net/'carrier').write_text('1')
    first=snapshot(root)
    assert first['checks']['Ethernet']=='Link up'
    assert first['checks']['PCI network']=='1 unbound; review'
    assert first['checks']['USB input']=='1 unbound; review'
    (device/'driver').symlink_to(root)
    (net/'wireless').mkdir()
    second=snapshot(root)
    assert 'USB input' not in second['checks'] and second['checks']['Ethernet']=='Not seen'
    path=save_snapshot(first,root)
    assert path!=save_snapshot(second,root) and path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text())==first and 'private-' not in path.read_text()
print('Driver binding, link detection and private hardware reports passed.')

# Broken links and unreadable bindings are not silently reported as healthy
# or confidently unbound. Incomplete class reads do not become endpoints.
with tempfile.TemporaryDirectory() as tmp:
    from unittest.mock import patch
    from manager import diagnostics, device_inventory
    root=Path(tmp)
    base=root/'sys/bus/pci/devices'
    for slot in range(5):
        node=base/f'0000:00:0{slot}.0'
        node.mkdir(parents=True)
        (node/'class').write_text('0x020000' if slot<4 else '0x02')
    (base/'0000:00:00.0/driver').symlink_to(root/'missing')
    (base/'0000:00:01.0/driver').write_text('not a symlink')
    (base/'0000:00:02.0/driver').symlink_to(root)
    rows=diagnostics(root)
    assert rows['PCI endpoints']=='4'
    assert rows['PCI network']=='1 unbound; review'
    assert rows['PCI network unknown']=='2 binding(s); refresh'
    assert all(len(f'{key}: {value}')<=42 for key,value in rows.items() if key.startswith('PCI network'))
    states=[d['binding'] for d in device_inventory(root)]
    assert states==['unknown','unknown','bound','unbound']
    link=base/'0000:00:03.0/driver'
    original=Path.lstat
    def denied(path,*args,**kwargs):
        if path==link: raise PermissionError('denied')
        return original(path,*args,**kwargs)
    with patch.object(Path,'lstat',denied):
        assert diagnostics(root)['PCI network unknown']=='3 binding(s); refresh'
        assert 'PCI network' not in diagnostics(root)
        assert device_inventory(root)[-1]['binding']=='unknown'
print('Hardware reports distinguish unknown binding from unbound and ignore incomplete classes.')

# Swap observations are conservative and omit both block paths and swapfile
# names. Unreadable or malformed entries make absence unknown, not safe.
from manager import swap_devices, block_observations
from unittest.mock import patch
from types import SimpleNamespace
import os
import stat
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    swaps=root/'proc/swaps'
    swaps.parent.mkdir()
    header='Filename\tType\tSize\tUsed\tPriority\n'
    assert swap_devices(root) is None
    swaps.write_text(header)
    assert swap_devices(root)==set()
    block=root/'dev/test'
    block.parent.mkdir()
    block.touch()
    file=root/'hidden swap'
    file.write_text('fixture')
    swaps.write_text(header+'/dev/test partition 100 0 -2\n/hidden\\040swap file 200 0 -3\n')
    original=Path.stat
    def fake_stat(path,*args,**kwargs):
        if path==block:
            return SimpleNamespace(st_mode=stat.S_IFBLK|0o600,st_rdev=os.makedev(254,2))
        return original(path,*args,**kwargs)
    with patch.object(Path,'stat',fake_stat):
        observed=swap_devices(root)
    file_stat=file.stat()
    assert observed=={'254:2',f'{os.major(file_stat.st_dev)}:{os.minor(file_stat.st_dev)}'}
    part=root/'sys/block/vda/vda2'
    part.mkdir(parents=True)
    (part/'dev').write_text('254:2')
    (part/'ro').write_text('0')
    (part/'holders').mkdir()
    assert '  Swap: observed' in block_observations(part,set(),observed)
    assert '  Swap: not observed' in block_observations(part,set(),set())
    assert '  Swap: unknown' in block_observations(part,set(),None)
    swaps.write_text(header+'/dev/missing partition 100 0 -2\n')
    assert swap_devices(root) is None
    for bad in ('/../escape partition 100 0 -2','relative file 100 0 -2',
                '/dev/test partition invalid 0 -2','/dev/test unknown 100 0 -2',
                '/dev/test partition 100 0 -2 extra'):
        swaps.write_text(header+bad+'\n')
        assert swap_devices(root) is None
    swaps.write_text('bad header\n')
    assert swap_devices(root) is None
print('Swap observations reject uncertain inputs and omit source names.')
