"""One reversible home-folder exchange. Run by gate or early boot, never setuid."""
import ctypes
import json
import os
from pathlib import Path
import pwd
import stat
import sys
import tempfile


def sync(directory):
    fd=os.open(directory,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def exchange(a,b):
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.renameat2(-100,os.fsencode(a),-100,os.fsencode(b),2):
        raise OSError(ctypes.get_errno(),'Home exchange failed')


def identity(path,uid):
    entry=path.lstat()
    if not stat.S_ISDIR(entry.st_mode) or entry.st_uid!=uid or entry.st_mode & 0o077:
        raise ValueError('Unsafe profile')
    return [entry.st_dev,entry.st_ino]


def switch(home,action,uid=1000):
    parent=home.parent
    info=parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o022:
        raise ValueError('Untrusted home parent')
    base=parent/'.bypasser-profiles'
    if action=='apply' and not base.exists():
        return
    base.mkdir(mode=0o700,exist_ok=True)
    identity(base,os.geteuid())
    saved=base/'previous'
    request=base/'pending'
    if action=='apply' and not request.exists():
        return
    if action=='cancel':
        name,before,after,kind=json.loads(request.read_text())
        if name!=home.name or identity(home,uid)!=before or identity(saved,uid)!=after:
            raise ValueError('Profile exchange already started')
        request.unlink()
        sync(base)
        if kind=='reset':
            # Only remove the unactivated empty directory made by this request.
            saved.rmdir()
        sync(base)
        return
    if action in ('reset','restore'):
        if request.exists():
            raise ValueError('Already scheduled')
        before=identity(home,uid)
        if action=='reset':
            # Never overwrite a previous home, even if it appears empty.
            saved.mkdir(mode=0o700)
            os.chown(saved,uid,uid)
        after=identity(saved,uid)
        if before[0]!=after[0] or before[0]!=base.stat().st_dev:
            raise ValueError('Separate mount unsupported')
        with tempfile.NamedTemporaryFile(dir=base,mode='w',delete=False) as f:
            json.dump([home.name,before,after,action],f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name,request)
        sync(base)
        return
    if action!='apply':
        raise ValueError('Unknown action')
    name,before,after,kind=json.loads(request.read_text())
    if name!=home.name:
        raise ValueError('Account changed')
    pair=identity(home,uid),identity(saved,uid)
    if pair==(before,after):
        exchange(home,saved)
    elif pair!=(after,before):
        raise ValueError('Profile changed since scheduling')
    # A power loss after exchange must not switch the profiles back.
    sync(parent)
    sync(base)
    request.unlink()
    sync(base)


if __name__=='__main__':
    if os.geteuid()!=0 or len(sys.argv)!=2:
        sys.exit(1)
    account=pwd.getpwuid(1000)
    home=Path(account.pw_dir)
    if home.parent!=Path('/home') or home.name!=account.pw_name or not home.name.isalnum():
        sys.exit(1)
    if sys.argv[1]=='apply' and not (home.parent/'.bypasser-profiles/pending').exists():
        sys.exit(0)
    if sys.argv[1]!='cancel' and Path('/etc/shield-guard').exists():
        sys.exit(1)
    switch(home,sys.argv[1])
