"""No devices, EFI variables, boot files or elevated privileges."""
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
from boot_slots import image, transact

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    def step(*args):
        return transact(folder,*args)
    def reject(*args):
        try:
            step(*args)
        except (ValueError,OSError):
            return
        raise AssertionError(args)
    a,b = image('A','a'*40),image('B','b'*40)
    reject('boot')
    assert step('init',a)==a
    reject('init',b)
    reject('arm',a)
    reject('arm',image('B','a'*40))
    step('arm',b)
    reject('confirm',b)
    step('cancel',b)
    assert step('boot')==a
    step('arm',b)
    for call in ('os.replace','os.fsync'):
        with patch(call,side_effect=OSError('power loss')):
            reject('boot')
        assert step('status')['phase']=='ready'
    assert step('boot')==b
    reject('confirm',a)
    reject('reserve',a)
    assert step('boot')==a  # no health confirmation
    reject('confirm',b)
    step('arm',b)
    assert step('boot')==b
    step('confirm',b)
    assert step('boot')==b and step('status')['previous']==a
    reject('arm',image('A','c'*40))
    step('rollback',a)
    step('cancel',a)
    assert step('status')['previous']==a
    step('rollback',a)
    assert step('boot')==a and step('boot')==b
    step('rollback',a)
    assert step('boot')==a
    step('confirm',a)
    assert step('boot')==a
    step('reserve',a)
    reject('rollback',b)
    assert step('boot')==a  # interrupted inactive slot installation
    (folder/'slots.json').write_text('{')
    reject('boot')
print('Trial boot, failure fallback, confirmation, rollback and interrupted writes passed.')

from boot_slots import confirm_healthy
with tempfile.TemporaryDirectory() as tmp:
    store=Path(tmp)
    runtime=store/'run'
    runtime.mkdir()
    a,b=image('A','a'*40),image('B','b'*40)
    transact(store,'init',a)
    transact(store,'arm',b)
    assert transact(store,'boot')==b
    before=transact(store,'status')
    def refuse(target=b):
        try:
            confirm_healthy(store,target,runtime)
        except (OSError,ValueError):
            assert transact(store,'status')==before
            return
        raise AssertionError('Unexpected confirmation')
    for marker in ('startup-complete','firewall-ready','desktop-ready'):
        refuse()
        (runtime/marker).touch(mode=0o600)
    refuse(a)
    refuse(image('B','c'*40))
    (runtime/'recovery-mode').touch()
    refuse()
    (runtime/'recovery-mode').unlink()
    ready=runtime/'desktop-ready'
    ready.chmod(0o666)
    refuse()
    ready.unlink()
    ready.symlink_to('startup-complete')
    refuse()
    ready.unlink()
    ready.touch(mode=0o600)
    with patch('os.replace',side_effect=OSError('interrupted')):
        refuse()
    assert confirm_healthy(store,b,runtime)==b
    assert confirm_healthy(store,b,runtime)==b
    assert transact(store,'status')['previous']==a
    assert transact(store,'boot')==b
print('Guest health confirmation rejects incomplete, unsafe, stale and interrupted requests.')

from boot_slots import select_root
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    pins={'A':a['revision'],'B':b['revision']}
    step('init',a)
    step('arm',b)
    before=step('status')
    try:
        select_root(folder,{'B':b['revision']})
        raise AssertionError('Trial without a verified fallback')
    except ValueError:
        assert step('status')==before
    assert select_root(folder,{'A':a['revision']})==a
    assert step('status')['phase']=='stable'
    step('arm',b)
    assert select_root(folder,pins)==b
    assert select_root(folder,pins)==a
    step('arm',b)
    assert select_root(folder,pins)==b
    step('confirm',b)
    step('rollback',a)
    assert select_root(folder,pins)==a
    assert select_root(folder,pins)==b
    assert step('status')['previous']==a
print('Guest selection rejects unknown revisions, requires fallback and consumes each trial once.')

from boot_slots import manage
import json
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    runtime=folder/'run'
    runtime.mkdir()
    for marker in ('desktop-ready','firewall-ready','startup-complete','slot-confirmed'):
        (runtime/marker).touch(mode=0o600)
    step('init',a)
    def request(running,action,choice):
        manage(folder,running,pins,b,action,runtime)
        assert json.loads((runtime/'system-versions').read_text())['choice']==choice
    request(a,'confirm','install')
    try:
        manage(folder,a,pins,b,'install',runtime,expected='a'*64,manifest_id='b'*64)
        raise AssertionError('Stale reviewed revision accepted')
    except ValueError:
        assert step('status')['phase']=='stable'
    manage(folder,a,pins,b,'install',runtime,expected='b'*64,manifest_id='b'*64)
    request(a,'cancel','install')
    request(a,'install','cancel')
    assert select_root(folder,pins)==b
    request(b,'confirm','restore')
    request(b,'restore','cancel')
    request(b,'cancel','restore')
    # The public summary can never grant an action.
    (runtime/'system-versions').write_text('{"choice":"install"}')
    try:
        request(b,'install','cancel')
        raise AssertionError('Unreviewed action accepted')
    except ValueError:
        assert step('status')['previous']==a
    request(b,'restore','cancel')
    assert select_root(folder,pins)==a
    request(a,'confirm','restore')
print('Install, cancel and previous-system recovery requests passed.')

from boot_slots import boot_record
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    step('init',a)
    step('arm',b)
    env=boot_record(step('status'))
    assert len(env)==1024 and env.startswith(b'# GRUB Environment Block\nactive=A\ntrial=B\n')
    assert select_root(folder,pins,'A')==a  # trial failed before initramfs
    assert step('status')['phase']=='stable'
    step('arm',b)
    assert select_root(folder,pins,'B')==b
    assert b'trial=none\n' in boot_record(step('status'))
    step('confirm',b)
    step('rollback',a)
    assert select_root(folder,pins,'B')==b
    assert step('status')['previous']==a
    for invalid in ('A','X',''):
        try:
            select_root(folder,pins,invalid)
            raise AssertionError('Mismatched kernel allowed')
        except ValueError:
            assert step('status')['active']==b
print('UEFI one-shot records, kernel identity and pre-init failure fallback passed.')

# Gate clears PATH and supplies a bare argv[0]. CPython can then report an
# empty sys.executable. Exercise dispatch without touching host boot files.
import runpy
import boot_slots
from types import SimpleNamespace
script=boot_slots.__file__
token='c'*64
with patch.object(sys,'argv',[script,'install',token]), patch.object(sys,'executable',''), \
     patch('os.geteuid',return_value=0), patch('pathlib.Path.lstat',return_value=SimpleNamespace(st_uid=0,st_mode=0o600,st_size=100)), \
     patch('pathlib.Path.is_file',return_value=True), patch('pathlib.Path.is_symlink',return_value=False), \
     patch('pathlib.Path.read_bytes',side_effect=[b'{"slot":"A","revision":"'+b'a'*40+b'"}',b'{"verified":{},"installed":true}']), \
     patch('os.execv',side_effect=SystemExit(0)) as launch:
    try:
        runpy.run_path(script,run_name='__main__')
    except SystemExit as result:
        assert result.code==0
    launch.assert_called_once_with('/usr/bin/python3',['/usr/bin/python3','-I','/usr/lib/bypasser/installed_slots.py','install',token])
print('Installed update dispatch without PATH passed.')
