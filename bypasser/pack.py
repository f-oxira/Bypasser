"""Stream a root-owned newc initramfs, including the early console, without sudo."""
import gzip
import os
from pathlib import Path
import shutil
import stat
import sys


def entry(name, mode, data=b'', device=(0, 0), file=None):
    name = os.fsencode(name) + b'\0'
    size = file.stat().st_size if file else len(data)
    if size > 0xffffffff:
        raise ValueError('File too large for newc')
    fields = (inode, mode, 0, 0, 1, 0, size, 0, 0, *device, len(name), 0)
    header = b'070701' + b''.join(b'%08x' % value for value in fields) + name
    archive.write(header + bytes(-len(header) % 4))
    if file:
        with file.open('rb') as source:
            shutil.copyfileobj(source, archive, length=1024 * 1024)
            if source.tell() != size:
                raise ValueError('Input changed during archiving')
    else:
        archive.write(data)
    archive.write(bytes(-size % 4))


os.chdir(sys.argv[1])
with gzip.GzipFile(fileobj=sys.stdout.buffer, mode='wb', mtime=0, compresslevel=1) as archive:
    inode = 0
    for inode, path in enumerate(sorted(Path('.').rglob('*')), 1):
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            entry(path, mode, os.fsencode(os.readlink(path)))
        elif stat.S_ISREG(mode):
            entry(path, mode, file=path)
        elif stat.S_ISDIR(mode):
            entry(path, mode)
        else:
            raise ValueError(path)
    inode += 1
    entry('dev/console', stat.S_IFCHR | 0o600, device=(5, 1))
    inode += 1
    entry('TRAILER!!!', 0)
