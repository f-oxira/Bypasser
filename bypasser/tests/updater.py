import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from urllib.error import HTTPError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import updater as u

with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    key=folder/'test.pub'
    signer=Ed25519PrivateKey.generate()
    image=b'fixture image'
    data=json.dumps(dict(name='Bypasser',version='0.10.0',revision='1'*40,architecture='x86_64',channel='development',bytes=len(image))).encode()
    sums=(hashlib.sha512(image).hexdigest()+'  bypasser.iso\n'+hashlib.sha512(data).hexdigest()+'  release.json\n').encode()
    assets={'latest':json.dumps(dict(tag_name='v0.10.0',draft=False,prerelease=False)).encode(),
            'release.json':data,'SHA512SUMS':sums,'SHA512SUMS.sig':signer.sign(b'Bypasser manifest v1\0'+sums),
            'bypasser.iso':image,'bypasser.iso.sig':signer.sign(b'Bypasser release v1\0'+hashlib.sha512(image).digest())}
    calls=[]
    def fetch(url):
        assert url==u.LATEST or url.startswith('https://github.com/f-oxira/Bypasser/releases/download/v0.10.0/')
        calls.append(url)
        return BytesIO(assets[url.split('/')[-1]])
    assert u.run(folder,'auto')=='Disabled'
    assert 'no trusted' in u.check(folder,'0.2.0',True,fetch,key) and len(calls)==1
    key.write_bytes(signer.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
    assert 'No newer' in u.check(folder,'0.11.0',True,fetch,key)
    assert 'available' in u.check(folder,'0.2.0',False,fetch,key)
    assert not any(url.endswith('.iso') for url in calls)
    for asset in ('release.json','SHA512SUMS','SHA512SUMS.sig','bypasser.iso','bypasser.iso.sig'):
        with patch.dict(assets,{asset:b'changed'}):
            try:
                u.check(folder,'0.2.0',True,fetch,key)
                raise AssertionError('tampered '+asset)
            except ValueError:
                assert not (folder/'v0.10.0').exists() and not list(folder.glob('.partial-*'))
    assert 'cancelled' in u.check(folder,'0.2.0',True,fetch,key,True)
    assert not (folder/'v0.10.0').exists()
    assert 'verified' in u.check(folder,'0.2.0',True,fetch,key)
    assert (folder/'v0.10.0/bypasser.iso').read_bytes()==image
    assert 'verified offline' in u.verify_saved(folder,'0.2.0',key)
    assert 'No newer' in u.verify_saved(folder,'0.10.0',key)
    info=folder/'os-release'
    info.write_text('VERSION_ID=0.2.0\n')
    with patch.object(u,'KEY',key), patch.object(u,'OS_INFO',info), patch.object(u,'check',side_effect=AssertionError):
        assert 'verified offline' in u.run(folder,'verify')
        with patch.object(u.subprocess,'run') as panel:
            panel.return_value.returncode=1
            u.gui(folder)
            assert panel.call_args.args[0][-1]=='v0.10.0 verified offline\nBuild 111111111111 / 1 MiB'
        assert not (folder/'checked').exists()
    assert 'already staged' in u.check(folder,'0.2.0',True,fetch,key)
    for asset in ('release.json','SHA512SUMS','SHA512SUMS.sig','bypasser.iso','bypasser.iso.sig'):
        path=folder/'v0.10.0'/asset
        original=path.read_bytes()
        for symlink in (False,True):
            if symlink:
                path.unlink()
                path.symlink_to(key)
            else:
                path.write_bytes(bytes(len(original)))
            try:
                u.check(folder,'0.2.0',True,fetch,key)
                raise AssertionError('accepted tampered cache: '+asset)
            except ValueError as exc:
                assert 'Staged files changed' in str(exc)
            try:
                u.verify_saved(folder,'0.2.0',key)
                raise AssertionError('accepted cached tamper: '+asset)
            except (ValueError,OSError):
                pass
            path.unlink()
            try:
                u.verify_saved(folder,'0.2.0',key)
                raise AssertionError('accepted missing '+asset)
            except FileNotFoundError:
                pass
            path.write_bytes(original)
    assert 'verified' in u.check(folder,'0.2.0',True,fetch,key)
    def missing(url):
        raise HTTPError(url,404,'missing',{},None)
    assert 'No public' in u.check(folder,'0.2.0',False,missing,key)
    try:
        u.Redirect().redirect_request(None,None,None,None,None,'https://example.invalid/asset')
        raise AssertionError('unexpected redirect')
    except ValueError:
        pass
print('Opt-in GitHub checks, metadata, downgrade, tampering and staging passed.')

# Exercise the handoff with a signed fixture, not a real boot device.
import os
import boot_slots as slots
import slot_store
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    key = root/'release.pub'
    key.write_bytes(signer.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
    source = root/'download'
    source.mkdir()
    for name, payload in assets.items():
        (source/name).write_bytes(payload)
    state = root/'state'
    state.mkdir(mode=0o700)
    old = slots.image('B','b'*40)
    active = slots.image('A','a'*40)
    slots.transact(state,'init',old)
    slots.transact(state,'arm',active)
    slots.transact(state,'boot')
    slots.transact(state,'confirm',active)
    before = slots.transact(state,'status')
    fd = os.open(source,os.O_RDONLY|os.O_DIRECTORY)
    def fixture_extract(dest, number):
        (dest/'payload').mkdir()
        for name in slot_store.PAYLOAD:
            (dest/'payload'/name).write_bytes(b'fixture')
    def stage(number='0.10.0'):
        return slot_store.stage(state,fd,key,active,'0.2.0',number)
    def refuse(number='0.10.0'):
        try:
            stage(number)
        except (ValueError,OSError):
            return
        raise AssertionError('Unexpected slot activation')
    try:
        refuse('0.1.0')
        refuse('0.11.0')
        iso = source/'bypasser.iso'
        iso.write_bytes(bytes(len(image)))
        refuse()
        iso.unlink()
        iso.symlink_to(key)
        refuse()
        iso.unlink()
        iso.write_bytes(image)
        with patch('slot_store.shutil.disk_usage') as usage:
            usage.return_value.free = 0
            refuse()
        with patch('slot_store.extract',side_effect=ValueError('invalid filesystem')):
            refuse()
        with patch('slot_store.extract',fixture_extract), patch('boot_slots.persist',side_effect=OSError('commit interrupted')):
            refuse()
        assert slots.transact(state,'status')==before
        assert not list(state.glob('.incoming-*'))
        with patch('slot_store.extract',fixture_extract):
            kernel = state/('B-'+'1'*40)/'payload/linux'
            kernel.write_bytes(b'altered')
            refuse()
            assert slots.transact(state,'status')==before
            kernel.write_bytes(b'fixture')
            target = stage()
        assert target==slots.image('B','1'*40)
        refuse()
        iso.write_bytes(b'changed after verification')
        assert (state/('B-'+'1'*40)/'bypasser.iso').read_bytes()==image
        with patch('slot_store.extract',fixture_extract):
            kernel.write_bytes(b'changed after staging')
            try:
                slot_store.select_verified(state,key)
                raise AssertionError('Modified kernel accepted')
            except ValueError as exc:
                assert 'Both trial and recovery' in str(exc)
            assert slots.transact(state,'status')['phase']=='stable'
            assert slots.transact(state,'boot')==active
            kernel.write_bytes(b'fixture')
            slots.transact(state,'arm',target)
            chosen, payload = slot_store.select_verified(state,key)
            assert chosen==target and payload==kernel.parent
            assert slots.transact(state,'boot')==active
    finally:
        os.close(fd)
print('Signed snapshot handoff, interrupted commit, retry and fallback passed.')
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    a,b=slots.image('A','a'*40),slots.image('B','b'*40)
    slots.transact(root,'init',a)
    slots.transact(root,'arm',b)
    with patch('slot_store.verified_payload',side_effect=[ValueError('invalid trial'),(a,root)]) as verify:
        assert slot_store.select_verified(root,key)==(a,root)
        assert [call.args[-1] for call in verify.call_args_list]==[b,a]
    assert slots.transact(root,'status')['phase']=='stable'
    with patch('slot_store.verified_payload',side_effect=ValueError('bad active')) as verify:
        try:
            slot_store.select_verified(root,key)
            raise AssertionError('Invalid active accepted')
        except ValueError as exc:
            assert str(exc)=='bad active' and verify.call_count==1
print('Immediate recovery re-verifies the active image and fails closed.')

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    cache=home/'.local/share/bypasser-updates'
    cache.mkdir(parents=True)
    state=home/'private'
    state.mkdir(mode=0o700)
    slots.transact(state,'init',active)
    fd=os.open(home,os.O_RDONLY|os.O_DIRECTORY)
    try:
        def install_saved():
            return slot_store.stage_saved(state,fd,os.getuid(),key,active,'0.2.0','0.10.0')
        def reject_saved():
            try:
                install_saved()
            except (ValueError,OSError):
                assert slots.transact(state,'status')['phase']=='stable'
                return
            raise AssertionError('Unexpected saved trial')
        key=home/'release.pub'
        key.write_bytes(signer.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
        u.check(cache,'0.2.0',True,fetch,key)
        pointer=cache/'highest'
        pointer.write_text('0.11.0')
        reject_saved()
        pointer.write_text('0.10.0')
        saved=cache/'v0.10.0'
        saved.rename(home/'other')
        saved.symlink_to(home/'other')
        reject_saved()
        saved.unlink()
        (home/'other').rename(saved)
        (saved/'bypasser.iso').write_bytes(b'corrupt')
        reject_saved()
        (saved/'bypasser.iso').write_bytes(image)
        def reviewed(token):
            return slot_store.stage_saved(state,fd,os.getuid(),key,active,'0.2.0',None,manifest_id=token)
        approved=hashlib.sha256(sums).hexdigest()
        with patch('slot_store.extract',fixture_extract), patch('slot_store.subprocess.check_output') as abi:
            for token,protocol in [('a'*64,b'ext4-v1\n'),(approved,b'unsupported\n')]:
                abi.return_value=protocol
                try:
                    reviewed(token)
                    raise AssertionError('Changed or incompatible release staged')
                except ValueError:
                    assert slots.transact(state,'status')['phase']=='stable'
            assert abi.call_count==1
            abi.return_value=b'ext4-v1\n'
            assert reviewed(approved)==target
            slots.transact(state,'cancel',target)
            assert install_saved()==target
        assert slots.transact(state,'status')['phase']=='ready'
    finally:
        os.close(fd)
print('Update Manager cache to signed trial: version change, link and tamper rejection passed.')

import recovery
import socket
from types import SimpleNamespace
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    cache=home/'.local/share/bypasser-updates'
    cache.mkdir(parents=True)
    key=home/'release.pub'
    key.write_bytes(signer.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
    u.check(cache,'0.2.0',True,fetch,key)
    release=home/'os-release'
    release.write_text('VERSION_ID=0.2.0\n')
    summary=home/'system-versions'
    manifest=hashlib.sha256(sums).hexdigest()
    def prepare(candidate,token=manifest):
        summary.write_text(json.dumps(dict(choice='install',running=active,target=candidate,manifest_id=token)))
    notices=[]
    def ask(kind,title,detail,body):
        notices.append(title)
        return {'manage':'2','system-review':'INSTALL RESTART'}.get(kind,'')
    left,right=socket.socketpair(type=socket.SOCK_SEQPACKET)
    dup=os.dup
    with left,right,patch.object(u,'KEY',key),patch.object(u,'OS_INFO',release),patch.object(os,'getuid',return_value=1000),patch.object(os,'dup',lambda fd:dup(left.fileno())),patch.object(recovery.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=b'fixture password\n')) as password:
        right.settimeout(2)
        prepare(active)
        recovery.saved_gui(home,ask,summary)
        assert notices[-1]=='Installation unavailable' and not password.called
        for token in (None,'a'*64):
            prepare(target,token)
            recovery.saved_gui(home,ask,summary)
            assert notices[-1]=='Installation unavailable' and not password.called
        prepare(target)
        right.send(b'\0')
        recovery.saved_gui(home,ask,summary)
        assert right.recv(132)==b'\0Jd'+manifest.encode()+b'fixture password\0'
        (cache/'v0.10.0/bypasser.iso').write_bytes(b'changed')
        recovery.saved_gui(home,ask,summary)
        assert notices[-1]=='Verification failed' and password.call_count==1
print('Saved OS review rejects mismatched and damaged downloads before authentication.')
