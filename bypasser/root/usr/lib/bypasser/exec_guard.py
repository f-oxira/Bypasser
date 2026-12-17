"""Installed root filesystem execution checks. Never load user databases as root."""
import ctypes
import hashlib
import time
from collections import OrderedDict
import os
import pwd
import select
import stat
import struct
import subprocess
import threading
from pathlib import Path

UID = 1000
ALLOW, DENY = 1, 2
EVENT = struct.Struct('=IBBHQii')
EXEC_PERM = 0x40000
OPEN_PERM = 0x10000
STATUS = Path('/run/shield-guard')
DEGRADED = Path('/run/shield-media-incomplete')


def inspect(fd, home):
    # Pass the kernel-opened file, not a potentially replaced pathname.
    db = home/'.local/share/bypasser-shield/definitions'
    try:
        result = subprocess.run(['/usr/bin/clamscan', '--database='+str(db),
                                 '--official-db-only=yes', '--alert-exceeds-max=yes',
                                 '--no-summary', '-'], stdin=fd, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, user=UID, group=UID, extra_groups=[],
                                env={'HOME':str(home),'PATH':'/usr/bin:/bin'}, cwd='/',
                                timeout=30, umask=0o077)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def reply(group, fd, allowed):
    try:
        os.write(group, struct.pack('=iI', fd, ALLOW if allowed else DENY))
    finally:
        os.close(fd)


class CleanCache:
    """Single-worker, short-lived clean verdicts keyed by file content."""
    def __init__(self):
        self.entries = OrderedDict()

    def check(self, fd, home):
        before = os.fstat(fd)
        size = before.st_size
        def stable():
            now = os.fstat(fd)
            return (now.st_size,now.st_mtime_ns,now.st_ctime_ns)==(size,before.st_mtime_ns,before.st_ctime_ns)
        if size > 32*1024*1024:
            return inspect(fd, home) and stable()
        digest = hashlib.sha256()
        offset = 0
        while offset < size:
            block = os.pread(fd, min(size-offset, 131072), offset)
            if not block:
                return False
            digest.update(block)
            offset += len(block)
        key = digest.digest()
        if self.entries.get(key, 0) > time.monotonic():
            return stable()
        if not inspect(fd, home) or not stable():
            return False
        self.entries[key] = time.monotonic()+30
        if len(self.entries)>128:
            self.entries.popitem(last=False)
        return True


def media_mounts(lines):
    # /proc/self/mounts escapes whitespace and backslashes. Device-backed
    # volumes may be mounted anywhere, not just the desktop's default paths.
    for line in lines:
        fields = line.split()
        if len(fields)<6 or not fields[0].startswith('/dev/') or fields[1]=='/':
            continue
        yield (fields[1].replace(r'\040',' ').replace(r'\011','\t')
               .replace(r'\012','\n').replace(r'\134','\\'))


SCRIPT_TYPES = {
    'sh': (b'.sh',b'.bash',b'.bashrc',b'.profile',b'.zsh'),
    'python': (b'.py',b'.pyc',b'.pyw',b'.zip',b'.so'),
    'node': (b'.js',b'.cjs',b'.mjs',b'.node'),
    'perl': (b'.pl',b'.pm'), 'ruby': (b'.rb',), 'php': (b'.php',),
    'java': (b'.jar',b'.class',b'.java'), 'lua': (b'.lua',),
}


def script_open(pid, fd):
    # Never open a pathname supplied by the process. Check module files as
    # well as explicit operands; the actual scan uses the kernel event fd.
    try:
        exe=os.path.basename(os.readlink(f'/proc/{pid}/exe'))
        if exe.startswith(('python','pypy')):
            exe='python'
        if exe in ('dash','bash','ash','zsh','ksh'):
            exe='sh'
        if exe=='nodejs':
            exe='node'
        if exe not in SCRIPT_TYPES and exe!='busybox':
            return False
        with open(f'/proc/{pid}/cmdline','rb') as stream:
            command,*args=stream.read(65536).split(b'\0')
        if exe=='busybox':
            applet=os.path.basename(command)
            if applet==b'busybox' and args:
                applet,*args=args
            if applet not in (b'sh',b'ash'):
                return False
            exe='sh'
        name=os.path.basename(os.readlink(os.fsencode(f'/proc/self/fd/{fd}')))
        if name.lower().endswith(SCRIPT_TYPES[exe]):
            return True
        for arg in args:
            if arg in (b'-c',b'-m',b'-e'):
                break
            if arg and not arg.startswith(b'-') and os.path.basename(arg)==name:
                return True
    except OSError:
        return False
    return False


def serve(home):
    libc = ctypes.CDLL(None, use_errno=True)
    # Open before registering permissions; never synchronously open a file
    # on a marked filesystem from the event loop itself.
    ready = STATUS.with_suffix('.starting').open('w')
    group = libc.fanotify_init(0x01 | 0x04, os.O_RDONLY | os.O_CLOEXEC)
    if group < 0 or libc.fanotify_mark(group, 0x101, ctypes.c_uint64(EXEC_PERM | OPEN_PERM), -100, b'/') < 0:
        raise OSError(ctypes.get_errno(), 'Shield execution monitor unavailable')
    root_device = os.stat('/').st_dev
    mounts=open('/proc/self/mounts',encoding='utf-8',errors='surrogateescape')
    changes=select.poll()
    changes.register(mounts,select.POLLPRI)

    def refresh():
        mounts.seek(0)
        failed=False
        for path in media_mounts(mounts):
            if libc.fanotify_mark(group, 0x101, ctypes.c_uint64(EXEC_PERM | OPEN_PERM), -100, os.fsencode(path)) < 0:
                failed=True
        if failed:
            DEGRADED.touch()
        else:
            DEGRADED.unlink(missing_ok=True)

    def media():
        while True:
            try:
                changes.poll(3000)
                refresh()
            except OSError:
                DEGRADED.touch()
                time.sleep(3)
    refresh()
    threading.Thread(target=media, daemon=True).start()
    cache = CleanCache()
    slots = threading.BoundedSemaphore(1)
    def check(fd):
        allowed = False
        try:
            allowed = cache.check(fd, home)
        finally:
            reply(group, fd, allowed)
            slots.release()
    ready.write('ready')
    ready.close()
    os.replace(ready.name,STATUS)
    # Keep servicing system binary events while the unprivileged scanner starts.
    while True:
        data = os.read(group, 8192)
        offset = 0
        while offset < len(data):
            size, version, _, _, mask, fd, pid = EVENT.unpack_from(data, offset)
            if size < EVENT.size or version != 3:
                raise RuntimeError('Unexpected fanotify ABI')
            offset += size
            if fd < 0:
                continue
            st = os.fstat(fd)
            eligible = st.st_uid == UID or st.st_dev != root_device
            if not eligible or not stat.S_ISREG(st.st_mode) or not (mask & EXEC_PERM or script_open(pid,fd)):
                reply(group, fd, True)
            elif st.st_uid != UID and not st.st_mode & stat.S_IROTH:
                # Never transfer a private file from another account to UID 1000.
                reply(group, fd, False)
            elif not slots.acquire(False):
                reply(group, fd, False)
            else:
                threading.Thread(target=check, args=(fd,), daemon=True).start()


if __name__ == '__main__':
    try:
        serve(Path(pwd.getpwuid(UID).pw_dir))
    finally:
        STATUS.unlink(missing_ok=True)
        DEGRADED.unlink(missing_ok=True)
