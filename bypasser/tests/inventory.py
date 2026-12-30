"""Review evidence is explicit about omissions and tied to inputs and ISO."""
import hashlib
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

file = Path(__file__).resolve().parents[1]/'inventory.py'
spec = importlib.util.spec_from_file_location('inventory', file)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with TemporaryDirectory() as directory:
    out = Path(directory)
    (out/'root').mkdir()
    for name in module.INPUTS:
        (out/name).write_bytes(name.encode())
    (out/'bypasser.iso').write_bytes(b'development image')
    (out/'linux-6.18').mkdir()
    (out/'linux-6.18/.config').write_bytes(b'CONFIG_TEST=y\n')
    packages = 'z:amd64\t1.0\tamd64\tinstalled\tz-src\na\t2\tall\tinstalled\t\nold\t1\tamd64\tconfig-files\told\n'
    report = module.make_report(out, 'a'*40, packages)
    assert [p['name'] for p in report['host_packages']] == ['a', 'z:amd64']
    assert report['host_packages'][0]['source'] is None
    assert report['kernel_config_sha256'] == hashlib.sha256(b'CONFIG_TEST=y\n').hexdigest()
    assert report['iso_sha256'] == hashlib.sha256(b'development image').hexdigest()
    assert report['firmware_manifest'] is None and not report['optional_discord_staged']
    assert 'not an image package manifest' in report['scope']
    assert len(report['downloaded_inputs']) == len(module.INPUTS)
    docs = out/'root/usr/share/licenses/radio-firmware'
    docs.mkdir(parents=True)
    (docs/'SHA256SUMS').write_text('digest  radio.bin\n')
    (out/'root/opt/Discord').mkdir(parents=True)
    (out/'root/opt/Discord/Discord').write_bytes(b'application')
    try:
        module.make_report(out, 'a'*40, packages)
    except ValueError as exc:
        assert 'archive is missing' in str(exc)
    else:
        raise AssertionError('Unrecorded Discord archive')
    (out/'Discord.tar.gz').write_bytes(b'archive')
    report = module.make_report(out, 'a'*40, packages, userspace=True)
    assert report['optional_discord_staged'] and report['iso_sha256'] is None and report['kernel_config_sha256'] is None
    assert report['firmware_manifest'] == 'digest  radio.bin\n'
    assert report['firmware_manifest_sha256'] == hashlib.sha256(b'digest  radio.bin\n').hexdigest()
    assert report['downloaded_inputs'][-1]['name'] == 'Discord.tar.gz'
    (out/module.INPUTS[0]).unlink()
    try:
        module.make_report(out, 'a'*40, packages)
    except ValueError as exc:
        assert 'Missing build input' in str(exc)
    else:
        raise AssertionError('Missing input not detected')
    for text in ('incomplete\trow', '\t1\tall\tinstalled\t'):
        try:
            module.parse_packages(text)
        except ValueError:
            pass
        else:
            raise AssertionError('Malformed package metadata accepted')
print('Redistribution inventory evidence and missing-input checks passed.')
