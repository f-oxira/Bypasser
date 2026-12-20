"""Opt-in GPT preparation of *zero-filled*, unpartitioned disks on live media."""
from pathlib import Path
import os
import re
import stat
import subprocess
import time

BLOCK = Path('/sys/class/block')
DEV = Path('/dev')
MIB = 1024**2
CRYPT = '/usr/sbin/cryptsetup'


def value(path):
    return path.read_text().strip()


def partition(name, number):
    return name+('p' if name.startswith('nvme') else '')+str(number)


def transport(name):
    path = BLOCK/name
    if re.fullmatch('vd[a-z]', name):
        if (path/'device/driver').resolve(strict=True).name == 'virtio_blk':
            return 'virtio'
        raise ValueError('Unexpected virtual disk driver.')
    if not re.fullmatch(r'sd[a-z]|nvme[0-9]{1,3}n[1-9][0-9]{0,2}', name):
        raise ValueError('Unsupported disk name.')
    # Native disk support is deliberately opt-in, including in VM tests.
    if 'bypasser.native-disks=1' not in value(Path('/proc/cmdline')).split():
        raise ValueError('Native disks disabled.')
    location = path.resolve(strict=True)
    if any(part.startswith('usb') or part == 'virtual' for part in location.parts):
        raise ValueError('External or virtual transport.')
    if name.startswith('nvme'):
        controller = location.parent
        if (controller.name == name.rsplit('n',1)[0] and value(controller/'transport')=='pcie'
                and (controller/'device/driver').resolve(strict=True).name=='nvme'):
            return 'nvme'
    elif ((path/'device/driver').resolve(strict=True).name=='sd'
          and value(path/'device/type')=='0' and value(path/'device/vendor')=='ATA'
          and any(re.fullmatch('ata[0-9]+', part) for part in location.parts)
          and any((parent/'driver').resolve().name=='ahci' for parent in location.parents)):
        return 'sata'
    raise ValueError('Only PCIe NVMe and AHCI SATA supported.')


def identity(name, partitioned=False):
    transport(name)
    path = BLOCK/name
    if any(value(path/k)!='0' for k in ('ro','removable')) or any((path/'holders').iterdir()):
        raise ValueError('Disk is not available.')
    if (path/'partition').exists() or value(path/'queue/logical_block_size')!='512':
        raise ValueError('Unsupported disk layout.')
    if not partitioned and any(path.glob('*/partition')):
        raise ValueError('Disk already has partitions.')
    size = int(value(path/'size'))*512
    if not 7*1024*MIB <= size <= 128*1024*MIB:
        raise ValueError('Use a 7 to 128 GiB test disk.')
    device = (DEV/name).lstat()
    if not stat.S_ISBLK(device.st_mode) or value(path/'dev') != f'{os.major(device.st_rdev)}:{os.minor(device.st_rdev)}':
        raise ValueError('Unexpected device identity.')
    return (size,device.st_rdev,value(path/'diskseq'))


def zero_check(stream, length):
    blank = bytes(4*MIB)
    while length:
        count = min(length,len(blank))
        if stream.read(count) != blank[:count]:
            raise ValueError('Not fully blank. No changes made.')
        length -= count
    if stream.read(1):
        raise ValueError('Disk size changed.')


def verify_blank(name, original):
    fd=os.open(DEV/name,os.O_EXCL|os.O_NOFOLLOW|os.O_RDONLY)
    with os.fdopen(fd,'rb') as disk:
        if os.fstat(fd).st_rdev!=original[1] or identity(name)!=original:
            raise ValueError('Disk changed. Setup stopped.')
        zero_check(disk,original[0])


def run(*args,key=b''):
    subprocess.run(args, input=key, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=240)



def mounted(device, source=Path('/proc/self/mountinfo')):
    """Check this mount namespace; this cannot detect mounts in other namespaces."""
    identity=f'{os.major(device)}:{os.minor(device)}'
    lines=source.read_text().splitlines()
    if not lines:
        raise ValueError('Mount inventory unavailable.')
    found=False
    for line in lines:
        fields=line.split()
        try:
            separator=fields.index('-')
            valid=(separator>=6 and len(fields)>=separator+4
                   and fields[0].isdecimal() and fields[1].isdecimal()
                   and re.fullmatch(r'[0-9]+:[0-9]+',fields[2]))
        except (ValueError, IndexError):
            valid=False
        if not valid:
            raise ValueError('Mount inventory unavailable.')
        found |= fields[2]==identity
    return found


def format_disk(name, original, phrase):
    verify_blank(name,original)
    if identity(name)!=original:
        raise ValueError('Disk changed. Setup stopped.')
    run('/usr/sbin/sgdisk','-n','1:2048:+1536M','-t','1:ef00','-n','2:0:0',
        '-t','2:8309' if phrase else '2:8300',str(DEV/name))
    esp,system = (str(DEV/partition(name,n)) for n in ('1','2'))
    for _ in range(100):
        if Path(esp).is_block_device() and Path(system).is_block_device():
            break
        time.sleep(.1)
    def recheck():
        if identity(name,True)!=original:
            raise ValueError('Disk changed. Setup stopped.')
        for number, start in [('1',2048),('2',3147776)]:
            path=BLOCK/partition(name,number)
            node=(DEV/path.name).lstat()
            sectors=int(value(path/'size'))
            # Verify the actual extent, not just the start: a replaced or
            # resized partition must not redirect a formatter across GPT or
            # onto the neighbouring filesystem. GPT reserves its final 33 sectors.
            extent_ok=(sectors==1536*MIB//512 if number=='1' else
                       5*1024**3//512<=sectors<=original[0]//512-33-start)
            if (not stat.S_ISBLK(node.st_mode) or path.resolve().parent!=(BLOCK/name).resolve()
                    or value(path/'dev') != f'{os.major(node.st_rdev)}:{os.minor(node.st_rdev)}'
                    or int(value(path/'start'))!=start or value(path/'partition')!=number
                    or value(path/'ro')!='0' or any((path/'holders').iterdir())
                    or mounted(node.st_rdev) or not extent_ok):
                raise ValueError('Partition layout changed.')
    recheck()
    run('/usr/sbin/mkfs.fat','-F','32',esp)
    recheck()
    if not phrase:
        run('/usr/sbin/mke2fs','-q','-t','ext4',system)
        return
    run(CRYPT,'luksFormat','--batch-mode','--type','luks2','--pbkdf','argon2id',
        '--pbkdf-memory','262144','--pbkdf-parallel','1','--pbkdf-force-iterations','4',
        '--key-file=-',system,key=phrase)
    recheck()
    run(CRYPT,'open','--type','luks2','--key-file=-',system,'bypasser-prepare',key=phrase)
    try:
        run('/usr/sbin/mke2fs','-q','-t','ext4','/dev/mapper/bypasser-prepare')
    finally:
        run(CRYPT,'close','bypasser-prepare')


def prompt(kind,title,detail,body=''):
    response=subprocess.run(['/bin/desk','--prompt',kind,title,detail,body],stdout=subprocess.PIPE)
    if response.returncode:
        raise SystemExit(2)
    return response.stdout.rstrip(b'\n')


def prepare(disks, ask=prompt, apply=format_disk):
    if not disks:
        raise ValueError('No eligible unpartitioned disk.')
    options=' '.join(f'{n}:{info[0]//MIB}' for n,info in disks.items())
    name=ask('disk','Blank disk','Only a new zero-filled test disk.',options).decode('ascii')
    if name not in disks:
        raise ValueError('Select a listed disk.')
    mode=ask('layout','Disk protection',name,'')
    if mode not in (b'e',b'p'):
        raise ValueError('No storage mode selected.')
    phrase=b''
    if mode==b'e':
        phrase=ask('secret','Disk password','16 to 64 printable ASCII characters.','Keep this key offline. No recovery.')
        if not re.fullmatch(rb'[ -~]{16,64}',phrase) or phrase!=ask('secret','Repeat disk password','Confirm your separate LUKS2 key.'):
            raise ValueError('Disk passwords invalid or different.')
    confirm=('PREPARE '+name).encode()
    if ask('review','Create partitions','New GPT and filesystems. Type:',confirm.decode())!=confirm:
        raise ValueError('Confirmation mismatch. No writes.')
    ask('message','Prepare disk','Continue to scan every byte first.','Formatting follows only on a blank disk.')
    apply(name,disks[name],phrase)
    ask('message','Disk prepared',f'System: {partition(name,2)} / EFI: {partition(name,1)}','Continue with the normal installer.')


if __name__=='__main__':
    if os.getuid() or not Path('/live/linux').is_file() or Path('/etc/installed').exists():
        raise SystemExit('Live setup required')
    disks={}
    for path in sorted(BLOCK.iterdir()):
        try:
            disks[path.name]=identity(path.name)
        except (ValueError,OSError):
            continue
    try:
        prepare(disks)
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        reason=str(exc) if isinstance(exc,ValueError) else 'Storage operation failed. Inspect disk.'
        prompt('message','Setup stopped',reason[:49])
        raise SystemExit(1)
