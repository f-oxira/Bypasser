"""Disk preparation safety checks; no devices, subprocesses or elevated privileges."""
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import os
import stat
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import prepare as disk


def refuses(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('unsafe preparation accepted')


length=4*disk.MIB+3
empty=bytes(length)
disk.zero_check(BytesIO(empty),length)
for pos in (0,length//2,length-1):
    refuses(disk.zero_check,BytesIO(empty[:pos]+b'x'+empty[pos+1:]),length)
for changed in (length-1,length+1):
    refuses(disk.zero_check,BytesIO(empty),changed)

with tempfile.TemporaryDirectory() as temp:
    disk.BLOCK=Path(temp)/'sys'
    disk.DEV=Path(temp)/'dev'
    disk.DEV.mkdir()
    drive=disk.BLOCK/'vda'
    (drive/'device/virtio_blk').mkdir(parents=True)
    (drive/'device/driver').symlink_to('virtio_blk')
    (drive/'queue').mkdir()
    (drive/'holders').mkdir()
    attrs={'ro':'0','removable':'0','dev':'254:0','queue/logical_block_size':'512',
           'size':str(7*1024**3//512),'diskseq':'902'}
    for k,v in attrs.items():
        (drive/k).write_text(v)
    for bad in ['sda','vda1','../vda','vdz/','nvme0n1']:
        refuses(disk.identity,bad)
    (disk.DEV/'vda').touch()
    refuses(disk.identity,'vda')
    lstat=Path.lstat
    def device(path):
        if path.parent==disk.DEV:
            return SimpleNamespace(st_mode=stat.S_IFBLK,st_rdev=os.makedev(254,int(path.name[3:] or '0')))
        return lstat(path)
    with patch.object(Path,'lstat',device):
        original=disk.identity('vda')
        for key,bad in [('ro','1'),('removable','1'),('queue/logical_block_size','4096'),
                        ('dev','254:1'),('size','1024')]:
            (drive/key).write_text(bad)
            refuses(disk.identity,'vda')
            (drive/key).write_text(attrs[key])
        (drive/'holders/dm-0').touch()
        refuses(disk.identity,'vda')
        (drive/'holders/dm-0').unlink()
        calls=[]
        def fake(*args,key=b''):
            calls.append((args,key))
            if args[0].endswith('/sgdisk'):
                for n,start in [(1,2048),(2,3147776)]:
                    part=drive/f'vda{n}'
                    part.mkdir()
                    (part/'partition').write_text(str(n))
                    (part/'ro').write_text('0')
                    (part/'holders').mkdir()
                    (part/'dev').write_text(f'254:{n}')
                    (part/'start').write_text(str(start))
                    sectors=1536*disk.MIB//512 if n==1 else original[0]//512-33-start
                    (part/'size').write_text(str(sectors))
                    (disk.BLOCK/part.name).symlink_to(part)
        with patch.object(disk,'verify_blank'),patch.object(disk,'run',fake),patch.object(Path,'is_block_device',return_value=True):
            (drive/'diskseq').write_text('903')
            refuses(disk.format_disk,'vda',original,b'')
            assert not calls
            (drive/'diskseq').write_text('902')
            disk.format_disk('vda',original,b'sample-test-password')
            assert [Path(args[0]).name for args,key in calls]==['sgdisk','mkfs.fat','cryptsetup','cryptsetup','mke2fs','cryptsetup']
            assert all('sample-test-password' not in str(args) for args,key in calls)
            assert calls[2][1]==calls[3][1]==b'sample-test-password'
            assert calls[-1][0][1]=='close'
            refuses(disk.identity,'vda')

        # The disk identity is checked between destructive steps. If it changes
        # after EFI formatting, no system formatting or encryption may follow.
        import shutil
        for n in (1,2):
            (disk.BLOCK/f'vda{n}').unlink()
            shutil.rmtree(drive/f'vda{n}')
        calls.clear()
        def swap_after_efi(*args,key=b''):
            fake(*args,key=key)
            if args[0].endswith('/mkfs.fat'):
                (drive/'diskseq').write_text('903')
        with patch.object(disk,'verify_blank'),patch.object(disk,'run',swap_after_efi),patch.object(Path,'is_block_device',return_value=True):
            refuses(disk.format_disk,'vda',original,b'test-password-long')
        assert [Path(args[0]).name for args,key in calls]==['sgdisk','mkfs.fat']
        (drive/'diskseq').write_text('902')
        for n in (1,2):
            (disk.BLOCK/f'vda{n}').unlink()
            shutil.rmtree(drive/f'vda{n}')
        calls.clear()
        # A changed partition extent must stop before the first filesystem write.
        for number,bad in [(1,1536*disk.MIB//512+1), (2,0), (2,original[0]//512)]:
            def bad_extent(*args,key=b''):
                fake(*args,key=key)
                if args[0].endswith('/sgdisk'):
                    (drive/f'vda{number}/size').write_text(str(bad))
            with patch.object(disk,'verify_blank'),patch.object(disk,'run',bad_extent),patch.object(Path,'is_block_device',return_value=True):
                refuses(disk.format_disk,'vda',original,b'')
            assert [Path(args[0]).name for args,key in calls]==['sgdisk']
            for n in (1,2):
                (disk.BLOCK/f'vda{n}').unlink()
                shutil.rmtree(drive/f'vda{n}')
            calls.clear()
        # Refuse read-only, held or locally mounted partitions before mkfs.
        for problem in ('readonly','holder','mount'):
            def held_partition(*args,key=b''):
                fake(*args,key=key)
                if args[0].endswith('/sgdisk'):
                    if problem=='readonly':
                        (drive/'vda1/ro').write_text('1')
                    elif problem=='holder':
                        (drive/'vda1/holders/dm-0').touch()
            with patch.object(disk,'verify_blank'),patch.object(disk,'run',held_partition), \
                 patch.object(Path,'is_block_device',return_value=True), \
                 patch.object(disk,'mounted',side_effect=lambda dev: problem=='mount'):
                refuses(disk.format_disk,'vda',original,b'')
            assert [Path(args[0]).name for args,key in calls]==['sgdisk']
            for n in (1,2):
                (disk.BLOCK/f'vda{n}').unlink()
                shutil.rmtree(drive/f'vda{n}')
            calls.clear()
        # If filesystem creation fails after opening LUKS, the mapping closes.
        def fail_format(*args,key=b''):
            fake(*args,key=key)
            if args[0].endswith('/mke2fs'):
                raise OSError('fixture formatting failure')
        with patch.object(disk,'verify_blank'),patch.object(disk,'run',fail_format),patch.object(Path,'is_block_device',return_value=True):
            try:
                disk.format_disk('vda',original,b'test-password-long')
                raise AssertionError('formatting failure ignored')
            except OSError:
                pass
        assert calls[-1][0][1:]==('close','bypasser-prepare')
        assert all('test-password-long' not in str(args) for args,key in calls)

writes=[]
def wizard(*replies):
    answers=iter(replies)
    disk.prepare({'vda':original},lambda *args:next(answers),lambda *args:writes.append(args))
for answers in [(b'vdb',),(b'vda',b'unknown'),(b'vda',b'p',b'PREPARE vdb'),
                (b'vda',b'e',b'short'),(b'vda',b'e',b'x'*16,b'y'*16)]:
    refuses(wizard,*answers)
assert not writes
wizard(b'vda',b'e',b'x'*16,b'x'*16,b'PREPARE vda',b'',b'')
assert writes==[('vda',original,b'x'*16)]
print('Blank-device guards, disk identity, passphrase validation and mocked LUKS2 layout passed.')


with tempfile.TemporaryDirectory() as tmp:
    table=Path(tmp)/'mountinfo'
    table.write_text('30 21 254:1 / /mnt rw - ext4 /dev/vda1 rw\n')
    assert disk.mounted(os.makedev(254,1),table)
    assert not disk.mounted(os.makedev(254,2),table)
    for bad in ('', 'invalid\n', '30 21 unknown / /mnt rw - ext4 /dev/vda1 rw\n',
                '30 21 254:1 / /mnt rw ext4 /dev/vda1 rw\n',
                '30 21 254:1 / /mnt rw - ext4\n',
                '30 21 254:1 / /mnt rw - ext4 /dev/vda1 rw\ninvalid\n'):
        table.write_text(bad)
        refuses(disk.mounted,os.makedev(254,1),table)
print('Read-only, held and mounted partition guards passed.')

assert disk.partition('nvme0n1',1)=='nvme0n1p1'
assert disk.partition('sda',2)=='sda2'
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    disk.BLOCK = root/'block'
    disk.BLOCK.mkdir()
    pci = root/'pci0000:00/0000:00:04.0'
    ctrl = pci/'nvme/nvme0'
    (ctrl/'nvme0n1').mkdir(parents=True)
    (ctrl/'transport').write_text('pcie')
    (ctrl/'device').symlink_to(pci)
    (pci/'driver').symlink_to(pci/'nvme')
    (disk.BLOCK/'nvme0n1').symlink_to(ctrl/'nvme0n1')
    ahci = root/'pci0000:00/0000:00:06.0'
    scsi = ahci/'ata1/host0/target0:0:0/0:0:0:0'
    drive = scsi/'block/sda'
    drive.mkdir(parents=True)
    (drive/'device').symlink_to(scsi)
    (root/'sd').mkdir()
    (scsi/'driver').symlink_to(root/'sd')
    (scsi/'type').write_text('0')
    (scsi/'vendor').write_text('ATA   ')
    (ahci/'driver').symlink_to(root/'ahci')
    (disk.BLOCK/'sda').symlink_to(drive)
    real=disk.value
    def native(path):
        return 'quiet bypasser.native-disks=1' if path==Path('/proc/cmdline') else real(path)
    with patch.object(disk,'value',native):
        assert disk.transport('nvme0n1')=='nvme' and disk.transport('sda')=='sata'
        for bad in ['nvme0n1p1','nvme0n0','sda1','sdz/','../sda','loop0']:
            refuses(disk.transport,bad)
        (ctrl/'transport').write_text('tcp')
        refuses(disk.transport,'nvme0n1')
        (scsi/'vendor').write_text('USB')
        refuses(disk.transport,'sda')
print('Opt-in PCIe NVMe and AHCI transport selection passed.')
