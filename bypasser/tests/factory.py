"""Factory generation failure and confirmation tests on synthetic data only."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import factory
import recovery

with tempfile.TemporaryDirectory() as folder, patch('factory.os.chown') as chown:
    root=Path(folder)
    store=root/'.factory'
    store.mkdir(mode=0o700)
    image=b'fixture factory system'
    factory.store(store/'system.sfs',image)
    factory.store(store/'sha256',hashlib.sha256(image).hexdigest().encode())
    etc=root/'etc'
    etc.mkdir()
    (etc/'installed').touch()
    passwd='alex:x:1000:1000:Bypasser user:/home/alex:/bin/workspace\n'
    (etc/'passwd').write_text(passwd+'sam:x:1001:1000:Standard user:/home/sam:/bin/workspace\n')
    password='$6$rounds=100000$fixture$'+'x'*86
    (etc/'shadow').write_text('alex:'+password+':0:0:99999:7:::\nsam:!:0:0:99999:7:::\n')
    (etc/'bypasser-recovery').touch()
    original=root/'home/alex/notes'
    original.parent.mkdir(parents=True)
    original.write_text('private')
    pending=store/'pending'
    def refuse():
        try:
            factory.prepare(root,'schedule')
        except (ValueError,OSError):
            return
        raise AssertionError('Unsafe reset accepted')
    for name in ('run/recovery-mode','etc/bypasser-running-slot','home/.bypasser-profiles/pending'):
        marker=root/name
        marker.parent.mkdir(parents=True,exist_ok=True)
        marker.touch()
        refuse()
        marker.unlink()
    (store/'system.sfs').write_bytes(b'corrupt')
    refuse()
    (store/'system.sfs').write_bytes(image)
    (store/'system.sfs').chmod(0o644)
    refuse()
    (store/'system.sfs').chmod(0o600)
    (etc/'passwd').write_text(passwd.replace('alex','../alex'))
    refuse()
    (etc/'passwd').write_text(passwd)
    with patch('factory.sync',side_effect=OSError('power loss')):
        refuse()
    assert not pending.exists() and not list(store.glob('.incoming-*'))
    factory.prepare(root,'schedule')
    refuse()
    first=pending.read_text().strip()
    layer=store/first/'upper'
    assert (layer/'etc/factory-reset').exists() and not (layer/'etc/bypasser-recovery').exists()
    assert (layer/'etc/shadow').stat().st_mode&0o777==0o600
    assert password in (layer/'etc/shadow').read_text() and 'sam:' not in (layer/'etc/shadow').read_text()
    assert not list((layer/'home/alex').iterdir()) and chown.call_args.args[1:]==(1000,1000)
    factory.prepare(root,'cancel')
    assert not pending.exists() and original.read_text()=='private'
    factory.prepare(root,'schedule')
    assert pending.read_text().strip()!=first
    pending.rename(store/'active')
    factory.prepare(root,'schedule')
    assert pending.read_text()!=(store/'active').read_text()
    assert original.read_text()=='private'
print('Clean factory generations, interruption, cancellation, damaged image and isolated owner passed.')

with patch('os.getuid',return_value=1000), patch.object(Path,'is_file',return_value=True), \
     patch('recovery.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=b'fixture password\n')) as auth, \
     patch('os.dup',return_value=99), patch('socket.socket') as socket:
    channel=socket.return_value.__enter__.return_value
    channel.recv.return_value=b'\0'
    for replies in (['wrong'],['BACKED UP','wrong']):
        recovery.factory_gui(False,lambda *_:replies.pop(0))
        assert not auth.called and not channel.sendall.called
    for cancel,keys,code in [(False,['BACKED UP','FACTORY RESET',''],b'F'),(True,['CANCEL FACTORY',''],b'U')]:
        recovery.factory_gui(cancel,lambda *_:keys.pop(0))
        channel.sendall.assert_called_with(b'\0J'+code+b'fixture password\0')
        assert 'fixture password' not in str(auth.call_args)
print('Factory reset requires both typed confirmations and a private password channel.')
