"""Real ISO and compressed root on temporary storage. No mounts or devices."""
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
from slot_store import extract

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)
    root=work/'root'
    (root/'etc').mkdir(parents=True)
    (root/'etc/os-release').write_text('ID=bypasser\nVERSION_ID=1.2.3\n')
    live=work/'tree/live'
    live.mkdir(parents=True)
    (live/'linux').write_bytes(bytes(0x202)+b'HdrS')
    (live/'root.gz').write_bytes(gzip.compress(b'installed'))
    (work/'tree/boot').mkdir()
    (work/'tree/boot/root.gz').write_bytes(gzip.compress(b'live'))
    subprocess.run(['mksquashfs',root,live/'system.sfs','-comp','zstd','-processors','1','-noappend'],check=True)
    for version in ('1.2.3','1.2.4'):
        dest=work/version
        dest.mkdir()
        subprocess.run(['xorriso','-as','mkisofs','-R','-o',dest/'bypasser.iso',work/'tree'],check=True)
        try:
            extract(dest,version)
        except ValueError as exc:
            assert version=='1.2.4' and 'does not match' in str(exc)
        else:
            assert version=='1.2.3'
            assert gzip.decompress((dest/'payload/root.gz').read_bytes())==b'installed'
            assert (dest/'payload/system.sfs').read_bytes()==(live/'system.sfs').read_bytes()
print('ISO payload extraction, installed initramfs selection and version mismatch passed.')
