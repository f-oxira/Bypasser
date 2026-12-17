import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'root/usr/lib/bypasser'))
import bpm
from bpm import manage, resolve
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

with tempfile.TemporaryDirectory() as path:
    home = Path(path)
    index = home / 'index.json'
    data = {}
    for pkg, member in [('core', 'lib/core'), ('tools', 'lib/tools'), ('demo', 'bin/demo')]:
        archive = home / (pkg + '.zip')
        with zipfile.ZipFile(archive, 'w') as f:
            f.writestr(member, 'sample')
        data[pkg] = {'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}
    data['demo'].update(version='1', app='demo', requires=['tools'])
    data['tools']['requires'] = ['core']
    assert resolve(data, 'demo', {}) == ['core', 'tools', 'demo']
    index.write_text(json.dumps(data))
    def run(command, package):
        manage(home, SimpleNamespace(command=command, package=package, index=index))
    bpm.TRUST = home / 'publisher.pub'
    signer = Ed25519PrivateKey.generate()
    bpm.TRUST.write_bytes(signer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    signature = home / 'index.json.sig'
    for bad in (None, bytes(64)):
        if bad is not None:
            signature.write_bytes(bad)
        try:
            run('install', 'demo')
            assert False, 'Unsigned catalogue accepted'
        except (ValueError, FileNotFoundError):
            pass
    signature.write_bytes(signer.sign(b'Bypasser catalogue v1\0' + index.read_bytes()))
    run('install', 'demo')
    entry = home / '.local/share/applications/bpm-demo.desktop'
    assert entry.exists()
    def download(url, timeout):
        return (home / url.split('/')[-1]).open('rb')
    remote = 'https://example.invalid/index.json'
    try:
        bpm.fetch(home, 'demo', remote.replace('https:', 'http:'), download)
        assert False
    except ValueError:
        pass
    cached = bpm.fetch(home, 'demo', remote, download)
    assert sorted(p.name for p in cached.parent.glob('*.zip')) == ['core.zip','demo.zip','tools.zip']
    data['demo']['version'] = '2'
    index.write_text(json.dumps(data))
    signature.write_bytes(signer.sign(b'Bypasser catalogue v1\0' + index.read_bytes()))
    run('update', 'demo')
    manifest = home/'.local/share/bpm/demo/manifest.json'
    assert json.loads(manifest.read_text())['version']=='2'
    manage(home, SimpleNamespace(command='auto-on', package='demo', url=remote))
    data['demo']['version']='3'
    index.write_text(json.dumps(data))
    try:
        bpm.sync(home, download)
        assert False
    except ValueError:
        assert json.loads(manifest.read_text())['version']=='2'
    signature.write_bytes(signer.sign(b'Bypasser catalogue v1\0' + index.read_bytes()))
    bpm.sync(home, download)
    assert json.loads(manifest.read_text())['version']=='3'
    previous = manifest.parents[1]/'.previous/demo/manifest.json'
    assert json.loads(previous.read_text())['version']=='2'
    from unittest.mock import patch
    real_exchange = bpm.exchange
    def fail_live(left, right):
        if right==manifest.parent:
            raise OSError('mocked live exchange failure')
        real_exchange(left, right)
    data['demo']['version']='4'
    index.write_text(json.dumps(data))
    signature.write_bytes(signer.sign(b'Bypasser catalogue v1\0' + index.read_bytes()))
    with patch.object(bpm,'exchange',fail_live):
        try:
            run('update','demo')
            assert False
        except OSError:
            pass
    assert json.loads(previous.read_text())['version']=='2'
    before=json.loads(manifest.read_text())
    assert before['version']=='3'
    sequence=iter([('Available','i'),('Installed','2'),('Manage','r'),('Restore',''),
                   ('Installed','2'),('Manage','r'),('Restore','y'),('Installed','')])
    def review(tab,title,body):
        expected, key=next(sequence)
        assert tab==expected,(tab,title,body)
        if tab=='Restore': assert json.loads(manifest.read_text())['version']=='3'
        return key
    bpm.gui(home,review,index)
    assert json.loads(manifest.read_text())['version']=='2' and entry.exists()
    assert not (manifest.parents[1]/'.automatic/demo.url').exists()
    manage(home, SimpleNamespace(command='update', package='demo', index=index,
                                 current=before, subscription=remote))
    assert json.loads(manifest.read_text())['version']=='2'
    run('rollback','demo')
    assert json.loads(manifest.read_text())==before
    run('auto-off', 'demo')
    bpm.sync(home, lambda *_: (_ for _ in ()).throw(AssertionError()))
    try:
        manage(home, SimpleNamespace(command='update',package='demo',index=cached))
        assert False
    except ValueError as exc:
        assert 'newer' in str(exc)
    try:
        run('remove', 'core')
        assert False
    except ValueError as e:
        assert 'Required' in str(e)
    for pkg in ('demo', 'tools', 'core'):
        run('remove', pkg)
    assert not entry.exists() and not previous.exists()
    (home / 'demo.zip').write_bytes(b'changed')
    try:
        run('install', 'demo')
        assert False
    except ValueError as e:
        assert 'Checksum' in str(e)
    assert not (home / '.local/share/bpm/core').exists()
    data['core']['requires'] = ['demo']
    try:
        resolve(data, 'demo', {})
        assert False
    except ValueError as e:
        assert 'Circular' in str(e)
print('Package dependency, integrity, rollback and removal checks passed.')

from bpm import gui
import subprocess
with tempfile.TemporaryDirectory() as path:
    home = Path(path)
    dest = home / 'catalogue'
    subprocess.run([sys.executable, Path(__file__).resolve().parents[1] / 'software/build.py', dest],check=True)
    entry = home / '.local/share/applications/bpm-calculator.desktop'
    sequence = iter([('Available','1'), ('Install',''), ('Available','1'), ('Install','y'),
                     ('Available','i'), ('Installed','1'), ('Remove','y'), ('Installed','')])
    def show(tab, title, body):
        expected,key = next(sequence)
        assert tab==expected, (tab,title,body)
        if tab=='Install': assert not entry.exists()
        if tab=='Remove': assert entry.exists()
        return key
    bpm.BUILTIN = dest/'index.json'
    gui(home, show, bpm.BUILTIN)
    assert not entry.exists()
print('Bundled catalogue and graphical cancel/install/remove flow passed.')
