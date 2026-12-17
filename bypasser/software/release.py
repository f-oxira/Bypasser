#!/usr/bin/env python3
"""Build and verify a flat set of BPM release assets on an offline signer."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import build

SIGN = Path(__file__).resolve().parents[1]/'security/sign.py'


def verify(folder, public):
    if folder.is_symlink() or public.is_symlink() or folder.resolve() in public.resolve().parents:
        raise ValueError('Keep trusted key separate from assets')
    for path in folder.iterdir():
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError('Require regular, unlinked assets')
    if (folder/'index.json.sig').stat().st_size != 64:
        raise ValueError('Incorrect signature size')
    with tempfile.TemporaryDirectory() as tmp:
        reference = Path(tmp)
        build(reference)
        for asset in reference.iterdir():
            candidate = folder/asset.name
            if not candidate.is_file() or candidate.stat().st_size != asset.stat().st_size or candidate.read_bytes() != asset.read_bytes():
                raise ValueError('Asset does not match checked-out sources: '+asset.name)
        expected = {p.name for p in reference.iterdir()} | {'index.json.sig'}
        if {p.name for p in folder.iterdir()} != expected:
            raise ValueError('Unexpected or missing release assets')
    subprocess.run([sys.executable, SIGN, 'verify', public, 'catalogue', folder/'index.json'], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['sign','verify'])
    parser.add_argument('folder', type=Path)
    parser.add_argument('key', type=Path)
    args = parser.parse_args()
    if args.action == 'verify':
        verify(args.folder, args.key)
        return
    if args.key.is_symlink() or not args.key.is_file():
        parser.error('Use a regular signing key file')
    if args.folder.exists() or args.folder.is_symlink():
        parser.error('Use a new output directory')
    args.folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.folder.parent) as tmp:
        staging = Path(tmp)/'assets'
        build(staging)
        subprocess.run([sys.executable, SIGN, 'sign', args.key, 'catalogue', staging/'index.json'], check=True)
        verify(staging, Path(str(args.key)+'.pub'))
        staging.rename(args.folder)
    print('Verified app assets:', args.folder)


if __name__ == '__main__':
    main()
