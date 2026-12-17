from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import shield

with TemporaryDirectory() as tmp:
    home=Path(tmp)
    (home/'Downloads').mkdir()
    base=shield.state(home)
    assert shield.run(home,'auto')=='Disabled'
    assert 'before scanning' in shield.run(home,'quick')
    db=base/'definitions'
    for name in ('daily.cld','main.cvd'):
        (db/name).write_bytes(b'mock')
    def engine(cmd,**kw):
        assert '--official-db-only=yes' in cmd and '--follow-file-symlinks=0' in cmd
        assert not any(s.startswith(('--remove','--move')) for s in cmd)
        kw['stdout'].write(b'file: Test.Alert FOUND\nScanned files: 2\nInfected files: 1\n')
        return SimpleNamespace(returncode=1)
    with patch.object(shield.subprocess,'run',engine):
        assert '1 alerts' in shield.run(home,'home')
        assert 'Test.Alert' in (base/'result').read_text()
    with patch.object(shield.subprocess,'run',return_value=SimpleNamespace(returncode=2)):
        assert 'incomplete' in shield.run(home,'quick')
    (base/'automatic').touch()
    with patch.object(shield,'update') as update,patch.object(shield,'scan',return_value=('No alerts in 2 scanned files',[])):
        assert 'No alerts' in shield.run(home,'auto')
        assert shield.run(home,'auto')=='Already checked today'
        update.assert_called_once()
    assert not (base/'notice').read_text()
    (home/'Downloads').rmdir()
    (home/'Downloads').symlink_to(home)
    assert 'unsafe' in shield.run(home,'quick')
print('Shield missing definitions, alerts, errors, daily opt-in and symlink checks passed.')
with TemporaryDirectory() as tmp:
    home=Path(tmp)
    folder=home/'Downloads'
    folder.mkdir()
    before=shield.snapshot(folder)
    sample=folder/'sample'
    sample.write_bytes(b'fixture')
    assert before!=shield.snapshot(folder)
    with patch.object(shield.subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout=b'stdin: Test FOUND')):
        shield.isolate(home,'Downloads/sample: Test FOUND')
    item=next((shield.state(home)/'vault').iterdir())
    assert not sample.exists() and not (item/'payload').stat().st_mode & 0o777
    sample.touch()
    try:
        shield.restore(home,item)
        raise AssertionError('overwrote existing file')
    except FileExistsError:
        pass
    sample.unlink()
    shield.restore(home,item)
    assert sample.read_bytes()==b'fixture' and sample.stat().st_mode & 0o777==0o600
print('Watch snapshots, isolation and no-overwrite restore passed.')
with TemporaryDirectory() as tmp:
    home=Path(tmp)
    folder=home/'Downloads'
    folder.mkdir()
    flag=shield.state(home)/'watch'
    flag.touch()
    ticks=iter(range(3))
    def tick(seconds):
        n=next(ticks)
        if n==1:
            (folder/'new').touch()
        if n==2:
            flag.unlink()
    with patch.object(shield.time,'sleep',tick), patch.object(shield,'definitions',return_value='Present'), patch.object(shield,'run',return_value='No alerts') as scans:
        shield.watch(home)
        assert scans.call_count==2
        scans.assert_called_with(home,'quick')
print('Watch detects new downloads, skips unchanged folders and stops when disabled.')
with TemporaryDirectory() as tmp:
    home=Path(tmp)
    sample=home/'Downloads'/'sample'
    sample.parent.mkdir()
    sample.write_bytes(b'fixture')
    base=shield.state(home)
    alerts=['Downloads/sample: Test FOUND','Downloads/large: Heuristics.Limits.Exceeded FOUND','Documents/private: Test FOUND']
    with patch.object(shield,'scan',return_value=('3 alerts in 3 files',alerts)), patch.object(shield.subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout=b'stdin: Test FOUND')) as engine:
        shield.run(home,'quick')
        assert sample.exists()
        (base/'contain').touch()
        shield.run(home,'home')
        assert sample.exists()
        assert shield.run(home,'quick').startswith('1 isolated')
        assert not sample.exists() and engine.call_count==1
        shield.restore(home,next((base/'vault').iterdir()))
        assert sample.read_bytes()==b'fixture'
print('Opt-in Downloads isolation, recheck and restore passed.')
