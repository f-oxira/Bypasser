"""Run only inside the disposable two-file QEMU test guest."""
from pathlib import Path
import sys
import subprocess
import tempfile
import os

if not Path('/disposable-disks').is_file() or not Path('/live/linux').exists():
    raise SystemExit('Missing guest marker')
sys.path.insert(0, '/')
import prepare as storage
import manager

for name in ['nvme0n1','sda']:
    path = storage.BLOCK/name
    print(name, path.resolve(), (path/'device/driver').resolve())
    info = storage.identity(name)
    if info[0] != 7*1024**3:
        raise SystemExit('Unexpected test disk size')
    print('Preparing',storage.transport(name))
    storage.format_disk(name,info,b'')
    for number, fs in [(1,'vfat'),(2,'ext4')]:
        device = str(storage.DEV/storage.partition(name,number))
        result = subprocess.check_output(['/bin/busybox','blkid',device],text=True)
        if f'TYPE="{fs}"' not in result:
            raise SystemExit('Unexpected filesystem: '+result)
    # Observe the actual mounted ext4 partition without exporting its path.
    device=storage.DEV/storage.partition(name,2)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['/bin/busybox','mount','-t','ext4',str(device),tmp],check=True)
        try:
            info=device.stat()
            number=f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}'
            mounts=manager.mount_devices(Path('/'))
            if mounts is None or number not in mounts:
                raise SystemExit('Mounted partition not observed')
            part=storage.BLOCK/storage.partition(name,2)
            if '  Mount: mounted' not in manager.block_observations(part,mounts):
                raise SystemExit('Storage report missed mounted partition')
            rows=manager.report('Storage')
            disk_row=next(i for i,row in enumerate(rows) if row.startswith(name+'   /'))
            part_row=next(i for i,row in enumerate(rows) if row.startswith('  '+device.name+'   '))
            if rows[disk_row+1] != '  Mount: not observed' or rows[part_row+1] != '  Mount: mounted':
                raise SystemExit('Disk and partition observations not distinct')
            report='\n'.join(rows)
            if tmp in report or str(device) in report:
                raise SystemExit('Storage report exposed mount details')
        finally:
            subprocess.run(['/bin/busybox','umount',tmp],check=True)
    if number in (manager.mount_devices(Path('/')) or set()):
        raise SystemExit('Unmounted partition still observed')
    try:
        storage.identity(name)
    except ValueError:
        continue
    raise SystemExit('Partitioned disk still eligible')
print('BYPASSER_DISKS_OK')
