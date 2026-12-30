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
            # Exercise a real swapfile on this disposable VM disk only.
            # It has a space so /proc/swaps escaping is tested as well.
            swap=Path(tmp)/'private swap'
            with swap.open('wb') as output:
                output.write(bytes(16*1024*1024))
            swap.chmod(0o600)
            subprocess.run(['/bin/busybox','mkswap',str(swap)],check=True,stdout=subprocess.DEVNULL)
            active=False
            try:
                subprocess.run(['/bin/busybox','swapon',str(swap)],check=True)
                active=True
                swaps=manager.swap_devices(Path('/'))
                if swaps is None or number not in swaps:
                    raise SystemExit('Swap file backing device not observed')
                rows=manager.report('Storage')
                part_row=next(i for i,row in enumerate(rows) if row.startswith('  '+device.name+'   '))
                if '  Swap: observed' not in rows[part_row+1:part_row+4]:
                    raise SystemExit('Storage report missed swap use')
                if str(swap) in '\n'.join(rows):
                    raise SystemExit('Storage report exposed swap path')
            finally:
                if active:
                    subprocess.run(['/bin/busybox','swapoff',str(swap)],check=True)
                swap.unlink(missing_ok=True)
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
