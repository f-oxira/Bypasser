"""Run only inside the disposable two-file QEMU test guest."""
from pathlib import Path
import sys
import subprocess

if not Path('/disposable-disks').is_file() or not Path('/live/linux').exists():
    raise SystemExit('Missing guest marker')
sys.path.insert(0, '/')
import prepare as storage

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
    try:
        storage.identity(name)
    except ValueError:
        continue
    raise SystemExit('Partitioned disk still eligible')
print('BYPASSER_DISKS_OK')
