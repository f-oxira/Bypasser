"""Exercise the shipped release checker in a networkless, unprivileged chroot."""
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, '/usr/lib/bypasser')
import updater

# Sign in an isolated subprocess. The checker itself must initialise crypto
# without inheriting the signer's OpenSSL setup or its ephemeral key.
import subprocess
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    tool = [sys.executable, '-I', '/usr/lib/bypasser/sign.py']
    subprocess.run([*tool, 'generate', 'fixture'], cwd=folder, check=True)
    (folder/'bypasser.iso').write_bytes(b'not bootable')
    (folder/'release.json').write_text(json.dumps(dict(name='Bypasser',version='1.0.0',
        bytes=12,revision='a'*40,channel='development',architecture='x86_64')))
    import hashlib
    sums = ''.join(hashlib.sha512((folder/file).read_bytes()).hexdigest()+'  '+file+'\n'
                   for file in ('bypasser.iso','release.json'))
    (folder/'SHA512SUMS').write_text(sums)
    for kind, file in [('release','bypasser.iso'), ('manifest','SHA512SUMS')]:
        subprocess.run([*tool,'sign','fixture',kind,file],cwd=folder,check=True)
    def fetch(url):
        if url == updater.LATEST:
            return BytesIO(b'{"draft":false,"prerelease":false,"tag_name":"v1.0.0"}')
        return (folder/url.split('/')[-1]).open('rb')
    # The CI tmpfs is deliberately smaller than the 256 MiB production reserve.
    with patch.object(updater.shutil,'disk_usage') as usage:
        usage.return_value.free=1024**3
        status=updater.check(folder,'0.2.0',True,fetch,folder/'fixture.pub')
        assert 'verified and staged' in status, status
        assert "verified offline" in updater.verify_saved(folder,"0.2.0",folder/"fixture.pub")
        assert (folder/'v1.0.0/bypasser.iso').read_bytes()==b'not bootable'
print('Runtime release verification and staging passed.')
