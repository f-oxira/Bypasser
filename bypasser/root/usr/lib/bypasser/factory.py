"""Prepare a fresh writable system over the installation image. Owner gate only."""
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import tempfile


def sync(path):
    fd=os.open(path,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def store(path,data,mode=0o600):
    with path.open('xb') as stream:
        os.fchmod(stream.fileno(),mode)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def private(path,directory=False):
    entry=path.lstat()
    kind=stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(entry.st_mode) or entry.st_uid!=os.geteuid() or entry.st_mode&0o077:
        raise ValueError('Unsafe factory storage')


def prepare(root,action):
    base=root/'.factory'
    private(base,True)
    if not (root/'etc/installed').is_file() or any(os.path.lexists(root/name) for name in
            ('etc/bypasser-running-slot','run/recovery-mode')):
        raise ValueError('Unsupported system')
    pending=base/'pending'
    if action=='cancel':
        private(pending)
        pending.unlink()
        sync(base)
        return
    if action!='schedule' or any(os.path.lexists(p) for p in (pending,root/'home/.bypasser-profiles/pending')):
        raise ValueError('Change pending')
    for name in ('system.sfs','sha256'):
        private(base/name)
    with (base/'system.sfs').open('rb') as image:
        if hashlib.file_digest(image,'sha256').hexdigest()!=(base/'sha256').read_text().strip():
            raise ValueError('Factory image damaged')
    users=[line.split(':') for line in (root/'etc/passwd').read_text().splitlines()
           if line.split(':')[2:3]==['1000']]
    if len(users)!=1:
        raise ValueError('Missing owner')
    name=users[0][0]
    if not re.fullmatch('[a-z][a-z0-9]{0,23}',name) or name=='root' or users[0][3:]!=[
            '1000','Bypasser user','/home/'+name,'/bin/workspace']:
        raise ValueError('Invalid owner')
    hashes=[line.split(':')[1] for line in (root/'etc/shadow').read_text().splitlines()
            if line.startswith(name+':')]
    if len(hashes)!=1 or not re.fullmatch(r'\$6\$(?:rounds=[0-9]+\$)?[./a-zA-Z0-9]{1,16}\$[./a-zA-Z0-9]{86}',hashes[0]):
        raise ValueError('Invalid owner password record')
    # Publish only after every new file and directory is durable. No old
    # settings, recovery codes, software or user-controlled paths are copied.
    with tempfile.TemporaryDirectory(dir=base,prefix='.incoming-') as temp:
        path=Path(temp)
        upper=path/'upper'
        upper.mkdir()
        (path/'work').mkdir()
        etc=upper/'etc'
        etc.mkdir()
        (upper/'home').mkdir()
        home=upper/'home'/name
        home.mkdir(mode=0o700)
        os.chown(home,1000,1000)
        (upper/'.factory').mkdir(mode=0o700)
        for folder in (upper,etc,upper/'home'):
            folder.chmod(0o755)
        store(etc/'installed',b'',0o644)
        store(etc/'factory-reset',b'',0o644)
        store(etc/'passwd',('root:x:0:0:root:/root:/bin/sh\n'+':'.join(users[0])+'\n').encode(),0o644)
        store(etc/'shadow',f'root:!:0:0:99999:7:::\n{name}:{hashes[0]}:0:0:99999:7:::\n'.encode())
        for directory in (home,upper/'home',etc,upper/'.factory',upper,path/'work',path):
            sync(directory)
        generation='reset-'+os.urandom(16).hex()
        path.rename(base/generation)
        sync(base)
    marker=base/('.'+generation)
    store(marker,(generation+'\n').encode())
    marker.rename(pending)
    sync(base)


if __name__=='__main__':
    if os.geteuid()!=0 or len(sys.argv)!=2:
        raise SystemExit(1)
    prepare(Path('/'),sys.argv[1])
