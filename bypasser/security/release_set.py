"""Preflight and assemble flat GitHub release assets. Never publish or handle secrets."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import release


def assemble(os_assets, app_assets, output, os_public, app_public, revision, tag):
    if tag != 'v'+release.version():
        raise ValueError('Tag does not match the checked-out OS version')
    head = subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip()
    if revision != head:
        raise ValueError('Check out the expected revision before assembling assets')
    if output.exists() or output.is_symlink():
        raise ValueError('Use a fresh output directory')
    for key in (os_public, app_public):
        if key.is_symlink() or not key.is_file() or key.stat().st_size != 32:
            raise ValueError('Expected a raw Ed25519 public key')
    if os_public.read_bytes() == app_public.read_bytes():
        raise ValueError('Use separate OS and app keys')
    # Verify the private copies, not just input paths which might change.
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        location = Path(tmp)
        for folder, dest in ((os_assets,location/'os'),(app_assets,location/'apps')):
            if folder.is_symlink() or not folder.is_dir():
                raise ValueError('Expected a regular input directory')
            dest.mkdir()
            for asset in folder.iterdir():
                if asset.is_symlink() or not asset.is_file() or asset.stat().st_nlink != 1:
                    raise ValueError('Expected regular, unlinked files')
                shutil.copyfile(asset, dest/asset.name)
        subprocess.run([sys.executable,'-I',ROOT/'security/candidate.py','verify',
                        os_public,location/'os',revision],check=True)
        subprocess.run([sys.executable,'-I',ROOT/'software/release.py','verify',
                        location/'apps',app_public],check=True)
        data = json.loads((location/'os/release.json').read_bytes())
        if tag != 'v'+data['version'] or data['bytes'] >= 2**31:
            raise ValueError('Unexpected image version or GitHub asset size')
        for file in (location/'apps').iterdir():
            target = location/'os'/file.name
            if target.exists():
                raise ValueError('Conflicting asset names')
            file.rename(target)
        (location/'os').rename(output)
    print('Verified assets ready for manual review:',tag,output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('os_assets','app_assets','output','os_public','app_public'):
        parser.add_argument(name, type=Path)
    parser.add_argument('revision')
    parser.add_argument('tag')
    args = parser.parse_args()
    try:
        assemble(**vars(args))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
