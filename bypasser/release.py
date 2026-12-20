"""Produce or check a portable integrity manifest for a Bypasser ISO."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent


def version():
    info = (ROOT/'root/etc/os-release').read_text()
    return re.search(r'^VERSION_ID=(\d+\.\d+\.\d+)$', info, re.M)[1]


def digest(path):
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError('Missing or empty release file')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha512').hexdigest()


def checksums(folder):
    return ''.join(f'{digest(folder/name)}  {name}\n' for name in ('bypasser.iso', 'release.json'))


def validate(data, iso):
    if (not isinstance(data, dict) or data.get('architecture') != 'x86_64'
            or data.get('channel') != 'development' or data.get('name') != 'Bypasser'
            or type(data.get('bytes')) is not int or data.get('bytes') != iso.stat().st_size
            or not re.fullmatch(r'\d+\.\d+\.\d+', str(data.get('version')))
            or not re.fullmatch(r'[0-9a-f]{40}|source-archive', str(data.get('revision')))):
        raise ValueError('Invalid release metadata')


def package(folder, revision):
    iso = folder/'bypasser.iso'
    if any((folder/name).exists() for name in ('bypasser.iso.sig','SHA512SUMS.sig')):
        raise ValueError('Refusing to regenerate metadata in a signed directory')
    data = dict(name='Bypasser', version=version(), channel='development',
                architecture='x86_64', bytes=iso.stat().st_size, revision=revision)
    validate(data, iso)
    for name in ('release.json', 'SHA512SUMS'):
        (folder/name).unlink(missing_ok=True)
    with (folder/'release.json').open('x') as out:
        json.dump(data, out, indent=2, sort_keys=True)
        out.write('\n')
    with (folder/'SHA512SUMS').open('x') as out:
        out.write(checksums(folder))


def verify(folder, expected_revision=None):
    for name in ('SHA512SUMS', 'release.json'):
        path = folder/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size>4096:
            raise ValueError('Invalid metadata file')
    if (folder/'SHA512SUMS').read_bytes() != checksums(folder).encode():
        raise ValueError('Release checksum mismatch')
    data = json.loads((folder/'release.json').read_bytes())
    validate(data, folder/'bypasser.iso')
    if expected_revision is not None:
        if not re.fullmatch(r'[0-9a-f]{40}', expected_revision):
            raise ValueError('Expected revision must be a full lowercase Git commit')
        if data['revision'] != expected_revision:
            raise ValueError('Release revision does not match expected commit')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['package','verify'])
    parser.add_argument('directory', type=Path, default=ROOT/'out', nargs='?')
    parser.add_argument('--revision', help='expected full lowercase Git commit (verify only)')
    args = parser.parse_args()
    if args.action == 'package':
        if args.revision is not None:
            parser.error('--revision is only valid with verify')
        try:
            revision = subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip()
        except (OSError, subprocess.CalledProcessError):
            revision = 'source-archive'
        package(args.directory, revision)
    else:
        verify(args.directory, args.revision)
        print('ISO and metadata match SHA512SUMS. This is not signature verification.')
