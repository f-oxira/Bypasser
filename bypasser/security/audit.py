"""Fail the build on unsafe staged permissions, unlocked root or missing controls."""
from pathlib import Path
import stat
import sys


def audit(root):
    errors = []
    for path in root.rglob('*'):
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            continue
        if mode & 0o6002:
            errors.append(f'privileged or world-writable: {path}')
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
            errors.append(f'unexpected special file: {path}')
    for name, expected in [('etc/shadow', 0o600), ('root', 0o700)]:
        if stat.S_IMODE((root/name).lstat().st_mode) != expected:
            errors.append(f'incorrect permissions: {name}')
    if not (root/'etc/shadow').read_text().startswith('root:!:'):
        errors.append('root password is not locked')
    for name in ('bin/firewall', 'usr/sbin/nft', 'usr/sbin/cryptsetup', 'usr/bin/bwrap'):
        path = root/name
        if not path.is_file() or not path.stat().st_mode & 0o111:
            errors.append(f'missing executable: {name}')
    for name in ['release', 'catalogue']:
        key = root/f'etc/bypasser/{name}.pub'
        if key.exists() and key.stat().st_size != 32:
            errors.append(f'expected a raw Ed25519 {name} public key')
    if errors:
        raise SystemExit('\n'.join(errors))
    print('Staged permission and security component checks passed.')


if __name__ == '__main__':
    audit(Path(sys.argv[1]))
