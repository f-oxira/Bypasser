"""Exercise installed ext4 slot publication without mounting disks."""
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import installed_slots as host
import boot_slots as slots

with tempfile.TemporaryDirectory() as tmp, patch.object(slots,'trusted_json',lambda path:json.loads(path.read_bytes())):
    root=Path(tmp)
    state=root/'boot-state/private'
    a=host.provision(root,'a'*40)
    assert host.select(state,'A')=='original'
    b=slots.image('B','b'*40)
    grub=state/'grubenv'
    assert b'imageA=original\nimageB=none\n' in grub.read_bytes()
    runtime=root/'run'
    runtime.mkdir()
    for marker in ('startup-complete','firewall-ready','desktop-ready','slot-confirmed'):
        (runtime/marker).touch(mode=0o600)
    payload=state/host.name(b)/'payload'
    payload.mkdir(parents=True)
    (payload/'system.sfs').touch()
    pins={'A':a['revision'],'B':b['revision']}
    slots.transact(state,'arm',b)
    slots.manage(state,a,pins,None,'refresh',runtime,installed=True)
    assert b'imageB=B-'+b'b'*40+b'\n' in grub.read_bytes() and grub.stat().st_size==1024
    assert json.loads((runtime/'system-versions').read_text())['choice']=='cancel'
    assert host.select(state,'A')=='original'
    slots.transact(state,'arm',b)
    with patch.object(host.slot_store,'verified_payload',side_effect=ValueError('damaged')):
        try:
            host.select(state,'B')
            raise AssertionError('Accepted damaged payload')
        except ValueError as exc:
            assert str(exc)=='damaged'
    assert host.select(state,'A')=='original'
    slots.transact(state,'arm',b)
    with patch.object(host.slot_store,'verified_payload') as verify:
        assert host.select(state,'B')==host.name(b)
        verify.assert_called_once_with(state,host.updater.KEY,b)
        layer=state/("layer-"+host.name(b))
        assert (layer/"upper").stat().st_mode & 0o777 == 0o755
        assert layer.stat().st_mode & 0o077 == 0
        assert (layer/"work").stat().st_mode & 0o077 == 0
    slots.manage(state,b,pins,None,'confirm',runtime,installed=True)
    assert json.loads((runtime/'system-versions').read_text())['choice']=='restore'
    grub.write_bytes(b'interrupted publication')
    with patch.object(host.os,'sync') as sync:
        try:
            host.select(state,'A')
            raise AssertionError('Accepted stale firmware selection')
        except ValueError as exc:
            assert 'repaired' in str(exc) and b'active=B' in grub.read_bytes()
            sync.assert_called_once_with()
    slots.manage(state,b,pins,None,'restore',runtime,installed=True)
    assert host.select(state,'A')=='original'
    slots.manage(state,a,pins,None,'confirm',runtime,installed=True)
    assert slots.transact(state,'status')['active']==a
print('Installed original, staged update, interruption, corruption, confirmation and restore passed.')

# A shared EFI pair must never allow a kernel or initramfs mismatch, and
# the LUKS path must consume trials even without a firmware slot variable.
import hashlib
with tempfile.TemporaryDirectory() as tmp, patch.object(slots,'trusted_json',lambda path:json.loads(path.read_bytes())):
    root=Path(tmp)
    state=root/'boot-state/private'
    a=host.provision(root,'a'*40)
    b=slots.image('B','b'*40)
    payload=state/host.name(b)/'payload'
    payload.mkdir(parents=True)
    (payload/'system.sfs').touch()
    record=state/'shared.sha256'
    pair={'linux':b'test kernel','root.gz':b'test initramfs'}
    record.write_text(''.join(f'{hashlib.sha256(content).hexdigest()}  {name}\n' for name,content in pair.items()))
    record.chmod(0o600)
    for name,content in pair.items():
        (payload/name).write_bytes(content)
    host.slot_store.check_shared_boot(state,payload)
    for name,content in pair.items():
        (payload/name).write_bytes(b'changed')
        try:
            host.slot_store.check_shared_boot(state,payload)
            raise AssertionError('Different shared boot pair accepted')
        except ValueError as exc:
            assert 'different boot image' in str(exc)
        (payload/name).write_bytes(content)
    assert host.select(state,'shared')=='original'
    slots.transact(state,'arm',b)
    try:
        host.select(state,'B')
        raise AssertionError('Firmware selected a private slot')
    except ValueError:
        assert slots.transact(state,'status')['phase']=='ready'
    with patch.object(host.slot_store,'verified_payload'):
        assert host.select(state,'shared')==host.name(b)
        assert host.select(state,'shared')=='original'
        slots.transact(state,'arm',b)
        assert host.select(state,'shared')==host.name(b)
        slots.transact(state,'confirm',b)
        assert host.select(state,'shared')==host.name(b)
        slots.transact(state,'rollback',a)
        assert host.select(state,'shared')=='original'
        slots.transact(state,'confirm',a)
        assert slots.transact(state,'status')['active']==a
print('Shared kernel and initramfs pinning, one-shot trial, confirmation and restore passed.')
