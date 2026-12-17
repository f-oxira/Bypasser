"""Private release snapshots for the experimental two-slot policy.

The caller supplies an already opened download directory descriptor, trusted
key, running identity and current version. No device access or boot changes.
"""
import hashlib
import subprocess
import os
from pathlib import Path
import shutil
import stat
import tempfile

import boot_slots as slots
import updater


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def copy_asset(source_fd, dest, name, limit):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, dir_fd=source_fd)
    with os.fdopen(fd,'rb') as stream:
        entry = os.fstat(fd)
        if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or not 0 < entry.st_size <= limit:
            raise ValueError('Invalid source asset')
        with (dest/name).open('xb') as output:
            remaining = entry.st_size
            while remaining:
                block = stream.read(min(remaining, 1024**2))
                if not block:
                    raise ValueError('Short source asset')
                output.write(block)
                remaining -= len(block)
            if stream.read(1):
                raise ValueError('Source grew during staging')
            output.flush()
            os.fsync(output.fileno())


PAYLOAD = ('system.sfs','linux','root.gz')


def extract(snapshot, number):
    """Extract only the installed boot components, never the live initramfs."""
    payload = snapshot/'payload'
    payload.mkdir(mode=0o700)
    cmd = ['/usr/bin/xorriso','-no_rc','-abort_on','FAILURE','-osirrox','on',
           '-indev',str(snapshot/'bypasser.iso')]
    for name in PAYLOAD:
        cmd.extend(['-extract','/live/'+name,str(payload/name)])
    env = {'PATH':'/usr/bin:/bin','LC_ALL':'C'}
    subprocess.run(cmd,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,timeout=900,env=env)
    for name in PAYLOAD:
        path = payload/name
        entry = path.lstat()
        if not stat.S_ISREG(entry.st_mode) or entry.st_nlink!=1 or not entry.st_size:
            raise ValueError('Invalid system payload')
        with path.open('rb') as stream:
            if name=='root.gz' and stream.read(2)!=b'\x1f\x8b':
                raise ValueError('Invalid initramfs')
            if name=='linux':
                stream.seek(0x202)
                if stream.read(4)!=b'HdrS':
                    raise ValueError('Invalid x86 kernel')
            os.fsync(stream.fileno())
    # Keep the root compressed. No mounting or unpacking device nodes as root.
    release = subprocess.check_output(['/usr/bin/unsquashfs','-processors','1','-cat',
        str(payload/'system.sfs'),'etc/os-release'],env=env,stdin=subprocess.DEVNULL,timeout=60)
    lines = release.decode('utf-8').splitlines()
    for field, value in [('ID','bypasser'),('VERSION_ID',number)]:
        if [line for line in lines if line.startswith(field+'=')] != [field+'='+value]:
            raise ValueError('Root filesystem does not match release')
    sync_dir(payload)


def check_shared_boot(folder,payload):
    record=folder/'shared.sha256'
    if not os.path.lexists(record):
        return
    entry=record.lstat()
    if (not stat.S_ISREG(entry.st_mode) or entry.st_uid!=os.geteuid() or
            entry.st_mode&0o077 or entry.st_size>256):
        raise ValueError('Invalid shared boot identity')
    expected=''
    for name in ('linux','root.gz'):
        with (payload/name).open('rb') as stream:
            expected+=hashlib.file_digest(stream,'sha256').hexdigest()+'  '+name+'\n'
    if record.read_bytes()!=expected.encode('ascii'):
        raise ValueError('Requires a different boot image')


def same_payload(first, second):
    for name in PAYLOAD:
        left, right = first/'payload'/name, second/'payload'/name
        if right.parent.is_symlink() or right.is_symlink() or not right.is_file():
            return False
        with left.open('rb') as a, right.open('rb') as b:
            if hashlib.file_digest(a,'sha256').digest()!=hashlib.file_digest(b,'sha256').digest():
                return False
    return True


def stage(folder, source_fd, key, running, current, number, manifest_id=None):
    if updater.version(number) <= updater.version(current):
        raise ValueError('Expected a newer release')
    with slots.locked(folder) as root:
        state = slots.transition(root,'status')
        if state['phase']!='stable' or state['active']!=running:
            raise ValueError('Running system changed or trial pending')
        inactive = 'B' if running['slot']=='A' else 'A'
        with tempfile.TemporaryDirectory(dir=root, prefix='.incoming-') as tmp:
            dest = Path(tmp)/'image'
            dest.mkdir(mode=0o700)
            for name, limit in [('SHA512SUMS',4096), ('SHA512SUMS.sig',64),
                                ('release.json',4096), ('bypasser.iso.sig',64)]:
                copy_asset(source_fd,dest,name,limit)
            _, _, info = updater.authenticate(key,number,(dest/'SHA512SUMS').read_bytes(),
                (dest/'SHA512SUMS.sig').read_bytes(),(dest/'release.json').read_bytes())
            if manifest_id is not None and hashlib.sha256((dest/'SHA512SUMS').read_bytes()).hexdigest()!=manifest_id:
                raise ValueError('Reviewed manifest changed')
            target = slots.image(inactive,info['revision'])
            if target['revision']==running['revision']:
                raise ValueError('Already running this revision')
            # Installed slots need room for re-extraction at the next boot,
            # in addition to the signed snapshot and its boot components.
            copies=3 if manifest_id is not None else 2
            if shutil.disk_usage(root).free < copies*info['bytes'] + 256*1024**2:
                raise ValueError('Insufficient space')
            copy_asset(source_fd,dest,'bypasser.iso',info['bytes'])
            updater.verify_directory(dest,number,key)
            extract(dest,number)
            check_shared_boot(root,dest/'payload')
            if manifest_id is not None:
                abi=subprocess.check_output(['/usr/bin/unsquashfs','-processors','1','-cat',
                    str(dest/'payload/system.sfs'),'etc/bypasser-slot-abi'],timeout=60,
                    env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},stdin=subprocess.DEVNULL)
                if abi!=b'ext4-v1\n':
                    raise ValueError('Incompatible installed boot protocol')
            sync_dir(dest)
            final = root/(inactive+'-'+target['revision'])
            if os.path.lexists(final):
                # A crash or cancelled trial can leave an authenticated copy.
                updater.verify_directory(final,number,key)
                if ((final/'SHA512SUMS').read_bytes() != (dest/'SHA512SUMS').read_bytes()
                        or not same_payload(dest,final)):
                    raise ValueError('Conflicting release for revision')
            else:
                dest.rename(final)
            sync_dir(root)
            # One state write replaces the previous pointer and arms the trial.
            # No in-place writes to either referenced image are permitted.
            state.update(previous=None,trial=target,phase='ready')
            slots.persist(root,state)
            return target


def select_verified(folder, key):
    """Consume a trial before checking the selected snapshot. Fail closed.

    Compare every boot component with a fresh extraction of the signed ISO.
    This prototype requires space for one extra payload and a trusted store
    that stays private through boot. No device or firmware operations here.
    """
    with slots.locked(folder) as root:
        state = slots.transition(root,'status')
        selected = slots.transition(root,'boot')
        try:
            return verified_payload(root, key, selected)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as trial_error:
            if state['phase']!='ready':
                raise
            # A rejected trial should not cost a second restart. Consume the
            # failed attempt durably, then verify the known-good slot afresh.
            fallback = slots.transition(root,'boot')
            if fallback!=state['active']:
                raise ValueError('Unexpected recovery selection') from trial_error
            try:
                return verified_payload(root, key, fallback)
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                raise ValueError('Both trial and recovery verification failed') from exc


def verified_payload(root, key, selected):
    """Caller holds the slot lock and supplies a validated slot identity."""
    snapshot = root/(selected['slot']+'-'+selected['revision'])
    if snapshot.is_symlink() or not snapshot.is_dir():
        raise ValueError('Missing private slot')
    metadata = snapshot/'release.json'
    if metadata.is_symlink() or not metadata.is_file() or metadata.stat().st_size>4096:
        raise ValueError('Invalid slot metadata')
    import json
    number = json.loads(metadata.read_bytes())['version']
    updater.version(number)
    info = updater.verify_directory(snapshot,number,key)
    if info['revision']!=selected['revision']:
        raise ValueError('Unexpected slot revision')
    with tempfile.TemporaryDirectory(dir=root,prefix='.verify-') as tmp:
        reference = Path(tmp)
        os.link(snapshot/'bypasser.iso',reference/'bypasser.iso')
        extract(reference,number)
        if not same_payload(reference,snapshot):
            raise ValueError('Boot components differ from signed release')
    check_shared_boot(root,snapshot/'payload')
    return selected, snapshot/'payload'


def stage_saved(folder, home_fd, owner_uid, key, running, current, expected, manifest_id=None):
    """Stage the reviewed Update Manager version from a trusted owner home FD.

    The cache pointer is only a consistency check, never a trust anchor.
    stage() authenticates private copies before changing the trial ledger.
    """
    if expected is None and manifest_id is None:
        raise ValueError('Missing reviewed release')
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    directory = os.dup(home_fd)
    try:
        for component in (None, '.local', 'share', 'bypasser-updates'):
            if component:
                child = os.open(component, flags, dir_fd=directory)
                os.close(directory)
                directory = child
            entry = os.fstat(directory)
            if not stat.S_ISDIR(entry.st_mode) or entry.st_uid != owner_uid or entry.st_mode & 0o022:
                raise ValueError('Unsafe update directory')
            if component == 'bypasser-updates':
                fd = os.open('highest', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                with os.fdopen(fd, 'rb') as pointer:
                    info = os.fstat(fd)
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid != owner_uid or
                            info.st_nlink != 1 or info.st_size>26):
                        raise ValueError('Invalid release pointer')
                    number=pointer.read(32).decode('ascii')
                    if expected is not None and number!=expected:
                        raise ValueError('Reviewed release changed')
        if updater.version(number)<=updater.version(current):
            raise ValueError('Expected a newer release')
        child=os.open('v'+number,flags,dir_fd=directory)
        os.close(directory)
        directory=child
        entry=os.fstat(directory)
        if entry.st_uid!=owner_uid or entry.st_mode&0o022:
            raise ValueError('Unsafe version directory')
        return stage(folder, directory, key, running, current, number, manifest_id)
    finally:
        os.close(directory)
