"""Offline signing or verification of an entire development release directory."""
import argparse
from pathlib import Path
import json
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release


SIGN = Path(__file__).with_name('sign.py').resolve()


def run(action, key, kind, path):
    subprocess.run([sys.executable, '-I', SIGN, action, key, kind, '--', path], check=True)


def candidate(action, key, folder, revision):
    if not re.fullmatch('[0-9a-f]{40}', revision):
        raise ValueError('Specify the expected full Git revision')
    folder = folder.resolve(strict=True)
    if folder in key.resolve(strict=True).parents or key.is_symlink():
        raise ValueError('Supply a separate trusted key outside the release directory')
    # Do not follow links to the signing machine or sign unrelated files.
    files = {'bypasser.iso', 'release.json', 'SHA512SUMS'}
    if action == 'verify':
        files.update(['bypasser.iso.sig', 'SHA512SUMS.sig'])
    if set(p.name for p in folder.iterdir()) != files:
        raise ValueError('Unexpected, missing or already signed release files')
    for file in files:
        path = folder/file
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1:
            raise ValueError('Require regular, unlinked files: '+file)
        if file!='bypasser.iso' and path.stat().st_size>4096:
            raise ValueError('Oversized release metadata')
    sums = folder/'SHA512SUMS'
    image = folder/'bypasser.iso'
    if action == 'verify':
        run('verify', key, 'manifest', sums)
    release.verify(folder)
    data = json.loads((folder/'release.json').read_bytes())
    if data['revision']!=revision:
        raise ValueError('Wrong source revision')
    if action == 'sign':
        if data['version']!=release.version():
            raise ValueError('Use the signing tools from the matching version')
        run('sign', key, 'release', image)
        try:
            run('sign', key, 'manifest', sums)
        except subprocess.CalledProcessError:
            (folder/'bypasser.iso.sig').unlink()
            raise
    else:
        run('verify', key, 'release', image)
    print(f"{action}: Bypasser {data['version']} development {revision}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['sign','verify'])
    parser.add_argument('key', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('revision')
    args = parser.parse_args()
    try:
        candidate(args.action, args.key, args.folder, args.revision)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
