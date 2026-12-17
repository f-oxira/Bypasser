"""Offline release, real Ed25519 catalogue, ZIPs and directory exchanges."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import update_manager as m

with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    base = home/'.local/share/bpm'
    m.bpm.TRUST = home/'key'
    signer = Ed25519PrivateKey.generate()
    m.bpm.TRUST.write_bytes(signer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    assets, index = {}, {}
    for pkg in ('alpha','beta','delta','gamma','omega','same','older'):
        folder = base/pkg
        folder.mkdir(parents=True)
        (folder/'manifest.json').write_text('{"version":"1.9"}')
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer,'w') as z:
            z.writestr('share/data',pkg)
        assets[pkg+'.zip'] = buffer.getvalue()
        index[pkg] = dict(version={'same':'1.9','older':'1'}.get(pkg,'1.10'),
                          sha256=hashlib.sha256(buffer.getvalue()).hexdigest())
    assets['index.json'] = json.dumps(index).encode()
    assets['index.json.sig'] = signer.sign(b'Bypasser catalogue v1\0'+assets['index.json'])
    downloads = []
    def fetch(url):
        if url == m.updater.LATEST:
            return io.BytesIO(b'{"tag_name":"v0.3.0","draft":false,"prerelease":false}')
        assert url.startswith('https://github.com/f-oxira/Bypasser/releases/download/v0.3.0/')
        filename = url.split('/')[-1]
        if filename.endswith('.zip'):
            downloads.append(filename)
        return io.BytesIO(assets[filename])
    def drive(keys):
        pages = []
        actions = iter(keys)
        def show(*args):
            pages.append(args)
            return next(actions)
        m.gui(home, show, fetch)
        return pages
    m.auto(home, lambda url: 1/0)
    drive("nb")
    m.auto(home,fetch)
    assert (base/".github-status").read_text() == "App updates available: 5"
    m.auto(home,lambda url: 1/0)
    assert '5 available' in drive('b')[0][1]
    cache = base/'.github-catalogue'
    saved = json.loads(cache.read_text())
    for key_name, changed in [('tag','../bad'), ('index.json.sig','AAAA'), ('index.json','e30=')]:
        cache.write_text(json.dumps({**saved,key_name:changed}))
        assert 'invalid' in drive('b')[0][2][0]
    cache.write_text(json.dumps({**saved,'checked':0}))
    assert 'available' not in drive('b')[0][1]
    drive("nb")
    assert not cache.exists()
    assert not (base/".github-status").exists()
    assert '5 available' in drive('raxb')[1][1] and not downloads
    assert '4 available' in drive('r>1sb')[-1][1]
    assert downloads == ['omega.zip']
    good = assets['beta.zip']
    assets['beta.zip'] = b'corrupt'
    assert 'Installed 3 of 4' in drive('rasb')[-1][2][0]
    assert (base/'beta/manifest.json').read_text() == '{"version":"1.9"}'
    assert (base/'alpha/share/data').read_text() == 'alpha'
    assert (base/'.previous/alpha/manifest.json').is_file()
    assets['beta.zip'] = good
    with tempfile.TemporaryDirectory() as staging:
        source = m.remote(Path(staging),fetch)
        pending,_ = m.scan(home,index)
        (base/'beta/manifest.json').write_text('{"version":"1.8"}')
        assert m.install(home,source,pending,fetch) == ['beta']
    assert '0 available' in drive('rasb')[-1][1]
    assert 'Restored alpha' in drive('p1sbb')[3][2][0]
    assert '1 available' in drive('rb')[1][1]
    drive('p1sbb')
    assert '0 available' in drive('rb')[1][1]
    assets['index.json.sig'] = bytes(64)
    assert 'failed' in drive('rb')[-1][2][0]
    assert not list(base.glob('.updates-*'))
print('GitHub individual, all pages, cancel, partial failure, retry and review race passed.')

# Exercise the actual offline release builder and actual bundled applications.
import subprocess
root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    assets = home/'assets'
    key = home/'publisher'
    subprocess.run([sys.executable, root/'security/sign.py','generate',key],check=True)
    m.bpm.TRUST = home/'publisher.pub'
    tool = [sys.executable,root/'software/release.py']
    subprocess.run([*tool,'sign',assets,key],check=True)
    subprocess.run([*tool,'verify',assets,m.bpm.TRUST],check=True)
    def published(url):
        if url == m.updater.LATEST:
            return io.BytesIO(b'{"tag_name":"v0.3.0","draft":false,"prerelease":false}')
        return (assets/url.split('/')[-1]).open('rb')
    base = home/'.local/share/bpm'
    stage = home/'temp'
    stage.mkdir()
    source = m.remote(stage,published)
    for pkg in ('calculator','timer'):
        (base/pkg).mkdir(parents=True)
        old = dict(source[3][pkg],version='1')
        (base/pkg/'manifest.json').write_text(json.dumps(old))
    rows,blocked = m.scan(home,source[3])
    assert len(rows)==2 and not blocked
    title,details=m.confirmation(source,rows[:1],False)
    assert title=='calculator' and 'KiB' in details[0] and 'calculations' in ' '.join(details)
    assert 'every page' in m.confirmation(source,rows,True)[1][1]
    assert not m.install(home,source,rows,published)
    assert not m.scan(home,source[3])[0]
    assert 'History' in (base/'calculator/share/index.html').read_text()
    assert 'Resume' in (base/'timer/share/index.html').read_text()
    (assets/'timer.zip').write_bytes(b'broken')
    assert subprocess.run([*tool,'verify',assets,m.bpm.TRUST],stderr=subprocess.DEVNULL).returncode
print('Offline release builder, package upgrade and tamper rejection passed.')
