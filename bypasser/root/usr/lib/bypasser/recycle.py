"""A bounded view of Atlas trash folders under the installed account's home."""
from contextlib import contextmanager
import ctypes
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import subprocess

TRASH = '.atlas-trash'
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


@dataclass(frozen=True)
class Item:
    folder: tuple
    filename: str
    folder_id: tuple
    bin_id: tuple
    identity: tuple
    directory: bool
    size: int

    def original(self):
        return '/'.join((*self.folder, self.filename))


def identity(info):
    return info.st_dev, info.st_ino


def describe(folder, parent, trash, filename):
    parent_info, bin_info = os.fstat(parent), os.fstat(trash)
    if (bin_info.st_uid != os.getuid() or bin_info.st_mode & 0o077
            or parent_info.st_dev != bin_info.st_dev):
        raise ValueError('Not a private trash directory')
    if not filename or filename.startswith('.') or '/' in filename or '\x00' in filename:
        raise ValueError('Not an Atlas item')
    info = os.stat(filename, dir_fd=trash, follow_symlinks=False)
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise ValueError('Use folder trash for special items')
    return Item(folder, filename, identity(parent_info), identity(bin_info),
                (*identity(info), info.st_ctime_ns), stat.S_ISDIR(info.st_mode), info.st_size)


@contextmanager
def directory(name, parent=None):
    fd = os.open(name, DIRECTORY, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def scan(home, limit=20000):
    rows = []
    partial = False
    visited = set()

    def visit(parent, folder):
        nonlocal limit, partial
        parent_id = identity(os.fstat(parent))
        if parent_id in visited or parent_id[0]!=device:
            return
        visited.add(parent_id)
        if len(folder)>12:
            partial = True
            return
        try:
            with directory(TRASH, parent) as trash, os.scandir(trash) as entries:
                for entry in entries:
                    if limit<=0 or len(rows)>=2048:
                        partial = True
                        return
                    limit -= 1
                    try:
                        rows.append(describe(folder, parent, trash, entry.name))
                    except (OSError, ValueError):
                        partial = True
        except FileNotFoundError:
            pass
        except OSError:
            partial = True
        with os.scandir(parent) as entries:
            for entry in entries:
                if limit<=0:
                    partial = True
                    return
                limit -= 1
                if entry.name.startswith('.'):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        with directory(entry.name, parent) as child:
                            visit(child, folder+(entry.name,))
                except OSError:
                    partial = True

    with directory(home) as root:
        device = os.fstat(root).st_dev
        visit(root, ())
    return sorted(rows, key=Item.original), partial


def apply(home, item, operation):
    if operation not in ('restore','delete'):
        raise ValueError('Unknown operation')
    parent = os.open(home, DIRECTORY)
    try:
        for part in item.folder:
            if not part or part.startswith('.') or '/' in part:
                raise ValueError('Invalid directory')
            child = os.open(part, DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
        with directory(TRASH, parent) as trash:
            if describe(item.folder, parent, trash, item.filename)!=item:
                raise ValueError('Item changed. Refresh first.')
            name = os.fsencode(item.filename)
            if operation=='restore':
                rename = ctypes.CDLL(None, use_errno=True).renameat2
                if rename(trash, name, parent, name, 1):  # RENAME_NOREPLACE
                    error = ctypes.get_errno()
                    raise OSError(error, os.strerror(error))
            elif item.directory:
                # Never recursively erase a tree, even with confirmation.
                os.rmdir(name, dir_fd=trash)
            else:
                os.unlink(name, dir_fd=trash)
    finally:
        os.close(parent)


def prompt(kind, title, detail, body):
    result=subprocess.run(['/bin/desk','--prompt',kind,title,detail,body],
                          capture_output=True,text=True)
    return '' if result.returncode else result.stdout.rstrip('\n')


def display(path):
    return ''.join(c if 32<=ord(c)<=126 else '?' for c in path)


def gui(home, ask=prompt):
    start = 0
    rows, partial = scan(home)
    status = ''
    while True:
        start = min(start, max(0,(len(rows)-1)//3*3))
        header = status or f'{len(rows)} items  /  Page {start//3+1}' + ('  /  Limited scan' if partial else '')
        lines = []
        for item in rows[start:start+3]:
            folder = '/'.join(item.folder) or 'Home'
            size = 'Folder' if item.directory else f'{item.size:,} B'
            lines.append(f'{display(item.filename)[:32]}\t{size}  /  {display(folder)[-24:]}')
        key = ask('manage','Recycle Bin',header,'\n'.join(lines))
        if not key:
            return
        status = ''
        if key in ('<','>'):
            start = max(0,start+(3 if key=='>' else -3))
            continue
        if key in ('1','2','3') and start+int(key)<=len(rows):
            item = rows[start+int(key)-1]
            path = item.original()
            if len(path)>136 or display(path)!=path:
                status='Use folder trash for this path.'
                continue
            text='\n'.join(path[i:i+34] for i in range(0,len(path),34))
            choice=ask('manage','Restore item','Original location in Home',text)
            if choice not in ('r','d'):
                continue
            if choice=='d' and ask('review','Delete permanently','Cannot undo. Type DELETE to continue.',item.filename[:32])!='DELETE':
                status='Deletion cancelled.'
                continue
            try:
                apply(home,item,'restore' if choice=='r' else 'delete')
                status='Restored.' if choice=='r' else 'Deleted.'
            except FileExistsError:
                status='Name exists. Nothing replaced.'
            except (OSError,ValueError):
                status='Changed, unavailable or not empty.'
        rows, partial = scan(home)


if __name__=='__main__':
    if not os.getuid():
        raise SystemExit('Use an installed user account')
    gui(Path.home())
