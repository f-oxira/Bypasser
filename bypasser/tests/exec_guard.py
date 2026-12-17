from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import os
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import exec_guard as guard

for code in (0,1,2):
    with patch.object(guard.subprocess,'run',return_value=SimpleNamespace(returncode=code)) as run:
        assert guard.inspect(42,Path('/home/test')) == (code==0)
        args=run.call_args.kwargs
        assert args['user']==args['group']==1000 and not args['extra_groups'] and args['stdin']==42
with patch.object(guard.subprocess,'run',side_effect=OSError):
    assert not guard.inspect(42,Path('/home/test'))
for allowed in (True,False):
    r,w=os.pipe()
    fd=os.open('/dev/null',os.O_RDONLY)
    guard.reply(w,fd,allowed)
    assert struct.unpack('=iI',os.read(r,8))==(fd,1 if allowed else 2)
    os.close(r)
    os.close(w)
print('Execution guard scanner identity, errors and permission replies passed.')
from tempfile import TemporaryFile
with TemporaryFile() as f, patch.object(guard,'inspect',side_effect=[True,False,False]) as scan:
    cache=guard.CleanCache()
    f.write(b'clean')
    f.flush()
    assert cache.check(f.fileno(),None) and cache.check(f.fileno(),None)
    assert scan.call_count==1
    os.pwrite(f.fileno(),b'other',0)
    assert not cache.check(f.fileno(),None) and not cache.check(f.fileno(),None)
    assert scan.call_count==3
assert list(guard.media_mounts(['/dev/vdb /mnt ext4 rw 0 0','/dev/vda / ext4 rw 0 0','none /mnt/test tmpfs rw 0 0']))==['/mnt']
print('Clean cache avoids repeat scans, rechecks changes and never caches errors.')
from unittest.mock import mock_open
with patch.object(guard.os,'readlink',side_effect=['/bin/busybox',b'/home/test/task']), patch('builtins.open',mock_open(read_data=b'sh\0task\0')):
    assert guard.script_open(123,42)
with patch.object(guard.os,'readlink',side_effect=['/bin/busybox',b'/home/test/data']), patch('builtins.open',mock_open(read_data=b'sh\0-c\0echo test\0')):
    assert not guard.script_open(123,42)
with patch.object(guard.os,'readlink',return_value='/bin/busybox'), patch('builtins.open',mock_open(read_data=b'cat\0task\0')):
    assert not guard.script_open(123,42)
assert list(guard.media_mounts([r'/dev/sdc1 /volumes/USB\040Drive ext4 rw 0 0']))==['/volumes/USB Drive']
for exe,name in [('python3.12','module.py'),('python3.13','module.pyc'),('node','app.mjs'),('java','app.jar'),('bash','config.sh')]:
    with patch.object(guard.os,'readlink',side_effect=['/bin/'+exe,name.encode()]), patch('builtins.open',mock_open(read_data=b'app\0-c\0fixture\0')):
        assert guard.script_open(99,42)
print('Alternate mount paths, escaped spaces and interpreted module checks passed.')
with TemporaryFile() as f:
    cache=guard.CleanCache()
    f.write(b'first version')
    f.flush()
    def changed(fd,home):
        os.pwrite(fd,b'second version',0)
        return True
    with patch.object(guard,'inspect',side_effect=changed):
        assert not cache.check(f.fileno(),None) and not cache.entries
print('A file changed during inspection cannot receive or cache a clean verdict.')
