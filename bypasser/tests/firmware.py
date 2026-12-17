import hashlib
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

stage = runpy.run_path(str(Path(__file__).resolve().parents[1]/'firmware.py'))['stage']
with TemporaryDirectory() as d:
    source, target = Path(d)/'input', Path(d)/'root'
    (source/'rtl_bt').mkdir(parents=True)
    (source/'iwlwifi-test.ucode.zst').write_bytes(b'compressed')
    (source/'rtl_bt/test.bin').write_bytes(b'bt')
    (source/'gpu.bin').write_bytes(b'not needed')
    (source/'LICENCE.test').write_text('example')
    (source/'rtl_bt/link.bin').symlink_to('test.bin')
    outside = Path(d)/'outside'
    outside.write_bytes(b'private')
    (source/'rtl_bt/escape.bin').symlink_to(outside)
    stage(source, target)
    docs = target/'usr/share/licenses/radio-firmware'
    assert (docs/'LICENCE.test').read_text() == 'example'
    entries = (docs/'SHA256SUMS').read_text().splitlines()
    assert len(entries) == 3
    for entry in entries:
        digest, name = entry.split('  ')
        path = target/'lib/firmware'/name
        assert path.is_file() and not path.is_symlink()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    assert not (target/'lib/firmware/rtl_bt/escape.bin').exists()
    assert not (target/'lib/firmware/gpu.bin').exists()
print('Radio firmware filtering, symlink handling and checksums passed.')
