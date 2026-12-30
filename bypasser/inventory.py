"""Record build inputs for redistribution review; not a complete SBOM or approval."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess

HERE = Path(__file__).resolve().parent
INPUTS = (
    'linux-6.18.tar.xz', 'busybox-1.38.0.tar.bz2', '25.01', 'v4.3.1',
    'PrismLauncher-Linux-x86_64.AppImage', 'brave-browser_1.101.63_amd64.deb',
    'dbus_next-0.2.3-py3-none-any.whl',
)


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def parse_packages(text):
    """Inventory the host, not an assertion that each package is in the image."""
    packages = []
    for row in text.splitlines():
        fields = row.split('\t')
        if len(fields) != 5:
            raise ValueError('Unexpected dpkg-query output')
        name, version, arch, status, source = fields
        if status != 'installed':
            continue
        if not all((name, version, arch)):
            raise ValueError('Incomplete installed-package metadata')
        packages.append(dict(name=name, version=version, architecture=arch,
                             source=source or None))
    return sorted(packages, key=lambda p: (p['name'], p['architecture'], p['version']))


def make_report(out, revision, packages, userspace=False):
    if not re.fullmatch(r'[0-9a-f]{40}|source-archive', revision):
        raise ValueError('Invalid revision')
    root = out/'root'
    if not root.is_dir():
        raise ValueError('Staged root is missing')
    inputs = []
    for name in INPUTS:
        path = out/name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Missing build input: {name}')
        inputs.append(dict(name=name, sha256=file_hash(path)))
    discord = out/'Discord.tar.gz'
    present = (root/'opt/Discord/Discord').is_file()
    if present:
        if discord.is_symlink() or not discord.is_file():
            raise ValueError('Discord is staged but its archive is missing')
        inputs.append(dict(name=discord.name, sha256=file_hash(discord)))
    firmware = root/'usr/share/licenses/radio-firmware/SHA256SUMS'
    firmware_digest = file_hash(firmware) if firmware.is_file() and not firmware.is_symlink() else None
    config = out/'linux-6.18/.config'
    if not userspace and (config.is_symlink() or not config.is_file()):
        raise ValueError('Built kernel configuration is missing')
    iso = out/'bypasser.iso'
    if not userspace and (iso.is_symlink() or not iso.is_file() or not iso.stat().st_size):
        raise ValueError('Expected ISO is missing')
    return {
        'schema': 1,
        'revision': revision,
        'scope': 'host package candidates, not an image package manifest or licence approval',
        'userspace_only': userspace,
        'iso_sha256': None if userspace else file_hash(iso),
        'kernel_config_sha256': None if userspace else file_hash(config),
        'downloaded_inputs': inputs,
        'optional_discord_staged': present,
        'firmware_manifest_sha256': firmware_digest,
        'firmware_manifest': firmware.read_text() if firmware_digest else None,
        'host_packages': parse_packages(packages),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--userspace-only', action='store_true')
    args = parser.parse_args()
    try:
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=HERE, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = 'source-archive'
    packages = subprocess.check_output(
        ['dpkg-query', '-W', '-f=${binary:Package}\t${Version}\t${Architecture}\t${db:Status-Status}\t${source:Package}\n'],
        text=True)
    report = make_report(args.out, revision, packages, args.userspace_only)
    if not args.userspace_only:
        (args.out/'redistribution-kernel.config').write_bytes((args.out/'linux-6.18/.config').read_bytes())
    path = args.out/'redistribution-inventory.json'
    path.write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
    print(f'Wrote {path}: {len(report["host_packages"])} host package candidates; manual review required.')


if __name__ == '__main__':
    main()
