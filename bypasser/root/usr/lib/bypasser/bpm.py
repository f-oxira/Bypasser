"""Bypasser per-user packages: one version per name in a trusted local index."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import textwrap
import tempfile
import zipfile


BUILTIN = Path('/usr/share/bpm/index.json')
TRUST = Path('/etc/bypasser/catalogue.pub')


def catalogue(path):
    with path.open('rb') as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('Catalogue too large')
    # Only the literal, system-owned built-in path is trusted without a signature.
    if path != BUILTIN:
        os.environ['CRYPTOGRAPHY_OPENSSL_NO_LEGACY'] = '1'
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        if not TRUST.is_file():
            raise ValueError('External catalogues disabled: no trusted publisher key')
        key = Ed25519PublicKey.from_public_bytes(TRUST.read_bytes())
        with path.with_name(path.name + '.sig').open('rb') as stream:
            signature = stream.read(65)
        try:
            key.verify(signature, b'Bypasser catalogue v1\0' + raw)
        except InvalidSignature as exc:
            raise ValueError('Invalid catalogue signature') from exc
    return json.loads(raw)


def sandbox(base, deps, exe):
    # No host HOME, network, runtime bus, physical devices or writable system.
    cmd = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session',
           '--clearenv', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/dev/shm', '--tmpfs', '/tmp',
           '--dir', '/home/app', '--chdir', '/home/app', '--setenv', 'HOME', '/home/app']
    for folder in ('/bin', '/usr', '/lib', '/lib64', '/opt/brave.com', '/etc/fonts',
                   '/etc/ld.so.cache', '/etc/localtime'):
        cmd.extend(['--ro-bind-try', folder, folder])
    dest = Path('/home/app/.local/share/bpm')
    for dep in deps:
        cmd.extend(['--ro-bind', str(base / dep), str(dest / dep)])
    for var, folder in [('PATH', 'bin'), ('LD_LIBRARY_PATH', 'lib')]:
        paths = [str(dest / dep / folder) for dep in deps]
        if var == 'PATH':
            paths.extend(['/bin', '/usr/bin'])
        cmd.extend(['--setenv', var, ':'.join(paths)])
    if os.getenv('DISPLAY') == ':12':
        socket = '/tmp/.X11-unix/X12'
        cmd.extend(['--ro-bind', socket, socket, '--setenv', 'DISPLAY', ':12',
                    '--ro-bind', os.environ['XAUTHORITY'], '/tmp/auth',
                    '--setenv', 'XAUTHORITY', '/tmp/auth'])
    cmd.extend(['--', str(dest / exe.relative_to(base))])
    return cmd


def name(value):
    if not isinstance(value, str) or not re.fullmatch('[a-z0-9][a-z0-9._-]{0,62}', value):
        raise ValueError('Invalid package name')
    return value


def resolve(index, requested, installed):
    order, visiting = [], set()

    def visit(pkg):
        name(pkg)
        if pkg in visiting:
            raise ValueError('Circular dependency: ' + pkg)
        if pkg in order:
            return
        if pkg not in index:
            raise ValueError('Missing dependency: ' + pkg)
        if pkg in installed:
            if installed[pkg] != index[pkg]:
                raise ValueError('Conflicting installed version: ' + pkg)
            return
        visiting.add(pkg)
        for dep in index[pkg].get('requires', []):
            visit(dep)
        visiting.remove(pkg)
        order.append(pkg)

    visit(requested)
    return order


def unpack(source, dest, metadata):
    # Authenticate the same private snapshot we unpack, even if Downloads changes.
    with tempfile.TemporaryFile(dir=dest) as stream, source.open('rb') as incoming:
        while chunk := incoming.read(1024 * 1024):
            if stream.tell() + len(chunk) > 1024**3:
                raise ValueError('Compressed package exceeds 1 GiB')
            stream.write(chunk)
        stream.seek(0)
        if hashlib.file_digest(stream, 'sha256').hexdigest() != metadata['sha256']:
            raise ValueError('Checksum mismatch: ' + source.name)
        with zipfile.ZipFile(stream) as archive:
            if sum(i.file_size for i in archive.infolist()) > 1024**3:
                raise ValueError('Package exceeds 1 GiB')
            for item in archive.infolist():
                rel = Path(item.filename)
                if rel.is_absolute() or '..' in rel.parts or not rel.parts or rel.parts[0] not in ('bin', 'lib', 'share'):
                    raise ValueError('Invalid archive path')
                if item.is_dir():
                    continue
                out = dest / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                # No symlinks, special files, owner metadata or install scripts.
                with archive.open(item) as src, out.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
                if rel.parts[0] == 'bin':
                    out.chmod(0o700)
    if 'app' in metadata and not (dest / 'bin' / name(metadata['app'])).is_file():
        raise ValueError('Missing app executable')
    (dest / 'manifest.json').write_text(json.dumps(metadata))


def version(data):
    value = str(data.get('version', ''))
    if not re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,9}){0,3}', value):
        raise ValueError('Updates require numeric versions')
    parts = list(map(int, value.split('.')))
    return tuple(parts + [0] * (4-len(parts)))


def fetch(home, pkg, url, request=None, current=None):
    """Publish a local catalogue only after authenticating its dependency closure."""
    from urllib.parse import urlsplit
    from urllib.request import build_opener, HTTPRedirectHandler
    parts = urlsplit(url)
    if (parts.scheme != 'https' or not parts.hostname or parts.username is not None
            or parts.query or parts.fragment or not parts.path.endswith('/index.json')):
        raise ValueError('Expected an HTTPS URL ending in /index.json')
    name(pkg)
    if not TRUST.is_file():
        raise ValueError('No trusted publisher key')
    if request is None:
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, *args):
                return None
        request = build_opener(NoRedirect()).open
    downloads = home / 'Downloads'
    downloads.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=downloads) as tmp:
        folder = Path(tmp)
        remaining = 1024**3

        def download(filename, limit):
            nonlocal remaining
            digest = hashlib.sha256()
            with request(url.rsplit('/', 1)[0] + '/' + filename, timeout=20) as response, \
                    (folder / filename).open('xb') as output:
                while block := response.read(65536):
                    remaining -= len(block)
                    limit -= len(block)
                    if min(limit, remaining) < 0:
                        raise ValueError('Download limit exceeded')
                    digest.update(block)
                    output.write(block)
            return digest.hexdigest()

        download('index.json', 1024**2)
        download('index.json.sig', 64)
        index = catalogue(folder / 'index.json')
        if current is not None and version(index[pkg]) <= version(current):
            return None
        plan = resolve(index, pkg, {})
        if len(plan) > 128:
            raise ValueError('Too many dependencies')
        for dep in plan:
            if download(dep + '.zip', remaining) != index[dep]['sha256']:
                raise ValueError('Checksum mismatch: ' + dep)
        final = downloads / ('bpm-' + pkg + '-' + os.urandom(5).hex())
        folder.rename(final)
        return final / 'index.json'


def sync(home, request=None):
    base = home / '.local/share/bpm'
    failures = []
    for source in sorted((base/'.automatic').glob('*.url')):
        pkg = name(source.stem)
        try:
            current = json.loads((base/pkg/'manifest.json').read_text())
            with tempfile.TemporaryDirectory(dir=base, prefix='.stage-') as temp:
                subscription = source.read_text()
                index = fetch(Path(temp), pkg, subscription, request, current)
                if index:
                    manage(home, argparse.Namespace(command='update', package=pkg, index=index, subscription=subscription, current=current))
        except (ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile):
            failures.append(pkg)
    if failures:
        raise ValueError('Could not update: ' + ', '.join(failures))


def exchange(left, right):
    import ctypes
    swap = ctypes.CDLL(None, use_errno=True).renameat2
    if swap(-100, os.fsencode(left), -100, os.fsencode(right), 2):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def compatible(old, new):
    for field in ('app', 'requires', 'title', 'description'):
        if old.get(field) != new.get(field):
            raise ValueError('Package contract changed; review and reinstall')


def restore_point(base, pkg):
    folder = base/'.previous'
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or (folder/pkg).is_symlink() or (base/pkg).is_symlink():
        raise ValueError('Unexpected package link')
    return folder/pkg


def update(base, pkg, installed, index, path):
    """Keep one previous tree outside the executable package namespace."""
    old, new = installed[pkg], index[pkg]
    if version(new) <= version(old):
        raise ValueError('Not a newer version')
    compatible(old, new)
    resolve(index, pkg, {k:v for k,v in installed.items() if k != pkg})
    previous = restore_point(base, pkg)
    with tempfile.TemporaryDirectory(dir=base, prefix='.stage-') as tmp:
        staged = Path(tmp)
        unpack(path.parent / (pkg + '.zip'), staged, new)
        if 'app' in new:
            launcher(staged, pkg)
        # Always leave the live directory in place. If the final exchange
        # fails, restore the prior rollback point as well.
        replace = previous.exists()
        if replace:
            exchange(staged, previous)
        else:
            staged.rename(previous)
        try:
            exchange(previous, base/pkg)
        except OSError:
            if replace:
                exchange(staged, previous)
            else:
                previous.rename(staged)
            raise


def rollback(base, pkg, installed, source, expected=None):
    previous = restore_point(base, pkg)
    if not previous.is_dir() or pkg not in installed:
        raise ValueError('No restore point for ' + pkg)
    saved = json.loads((previous/'manifest.json').read_text())
    if expected is not None and expected != (installed[pkg], saved):
        raise ValueError('Package changed. Review again.')
    compatible(installed[pkg], saved)
    version(saved)
    if 'app' in saved and not (previous/'bin'/name(saved['app'])).is_file():
        raise ValueError('Restore point missing executable')
    resolve({**installed, pkg:saved}, pkg, {})
    # Prevent a concurrent sync from silently undoing the user's choice.
    source.unlink(missing_ok=True)
    exchange(previous, base/pkg)
    print('Restored:', pkg, saved['version'], '(automatic updates off)')


def launcher(dest, pkg):
    wrapper = dest / 'launch'
    wrapper.write_text('#!/bin/sh\nexec /bin/bpm run ' + pkg + '\n')
    wrapper.chmod(0o700)


def manage(home, args):
    base = home / '.local/share/bpm'
    entries = home / '.local/share/applications'
    base.mkdir(parents=True, exist_ok=True)
    entries.mkdir(parents=True, exist_ok=True)
    with (base / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        installed = {p.parent.name: json.loads(p.read_text()) for p in base.glob('*/manifest.json')
                     if not p.parent.name.startswith('.')}
        if args.command == 'list':
            for pkg, data in sorted(installed.items()):
                print(pkg, data.get('version', ''), ', '.join(data.get('requires', [])))
            return
        pkg = name(args.package)
        entry = entries / ('bpm-' + pkg + '.desktop')
        source = base / '.automatic' / (pkg + '.url')
        if args.command == 'rollback':
            rollback(base, pkg, installed, source, getattr(args, 'expected', None))
            return
        if args.command == 'auto-off':
            source.unlink(missing_ok=True)
            return
        if args.command == 'auto-on':
            if pkg not in installed or not TRUST.is_file():
                raise ValueError('Requires installed package and publisher key')
            if not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?/(?:[a-zA-Z0-9_-]+/)*index\.json', args.url):
                raise ValueError('Expected HTTPS catalogue URL')
            version(installed[pkg])
            source.parent.mkdir(exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=source.parent, delete=False, mode='w') as stream:
                stream.write(args.url)
            os.replace(stream.name, source)
            return
        if args.command == 'remove':
            if pkg not in installed:
                raise ValueError('Not installed: ' + pkg)
            for other, data in installed.items():
                if pkg in data.get('requires', []):
                    raise ValueError('Required by ' + other)
            source.unlink(missing_ok=True)
            previous = restore_point(base, pkg)
            if previous.exists():
                shutil.rmtree(previous)
            entry.unlink(missing_ok=True)
            shutil.rmtree(base / pkg)
            return
        if args.command == 'run':
            data = installed[pkg]
            deps = resolve(installed, pkg, {})[::-1]
            exe = base / pkg / 'bin' / name(data['app'])
            cmd = sandbox(base, deps, exe)
            # A GUI app must not inherit a console capable of terminal ioctls.
            if os.getenv('DISPLAY') == ':12':
                with open('/dev/null', 'r+b') as null:
                    for fd in (0, 1, 2):
                        os.dup2(null.fileno(), fd)
            os.closerange(3, 65536)
            os.execv(cmd[0], cmd)
        index = catalogue(args.index)
        if getattr(args, 'reviewed', index) != index:
            raise ValueError('Catalogue changed. Please review again.')
        if args.command == 'update':
            if hasattr(args, 'expected') and installed.get(pkg) != args.expected:
                raise ValueError('Installed version changed. Review again.')
            if hasattr(args, 'subscription') and (not source.is_file() or source.read_text()!=args.subscription
                                                   or installed.get(pkg)!=args.current):
                return
            update(base, pkg, installed, index, args.index)
            print('Updated:', pkg, index[pkg]['version'])
            return
        plan = resolve(index, pkg, installed)
        if getattr(args, 'approved', plan) != plan:
            raise ValueError('Dependency plan changed. Please review again.')
        if not hasattr(args, 'reviewed'):
            print('Install:', ', '.join(plan) or 'already installed')
        if args.command == 'plan':
            return
        with tempfile.TemporaryDirectory(dir=base, prefix='.stage-') as temp:
            staging = Path(temp)
            for dep in plan:
                if (base / dep).exists():
                    raise ValueError('Existing package directory: ' + dep)
                dest = staging / dep
                dest.mkdir()
                data = index[dep]
                unpack(args.index.parent / (dep + '.zip'), dest, data)
                if 'app' in data:
                    # Fixed wrapper, never interpret catalog-provided shell commands.
                    launcher(dest, dep)
                    title = ' '.join(data.get('title', dep).split())
                    comment = ' '.join(data.get('description', '').split())
                    (dest / 'entry').write_text(f'[Desktop Entry]\nType=Application\nName={title}\n'
                        f'Comment={comment}\nExec={base / dep}/launch\nIcon={base / dep}/share/icon.png\n')
            added = []
            try:
                for dep in plan:
                    dest = base / dep
                    (staging / dep).rename(dest)
                    added.append(dest)
                    if (dest / 'entry').exists():
                        (dest / 'entry').replace(entries / ('bpm-' + dep + '.desktop'))
            except OSError:
                for dest in reversed(added):
                    (entries / ('bpm-' + dest.name + '.desktop')).unlink(missing_ok=True)
                    shutil.rmtree(dest)
                raise


def page(tab, title, body):
    result = subprocess.run(['/bin/desk', '--prompt', 'software', tab, title, body],
                            stdout=subprocess.PIPE, text=True)
    return result.stdout.strip() if result.returncode == 0 else ''


def clean(value):
    return ' '.join(str(value).replace('\0', '').split())[:64]


def gui(home, show=page, builtin=Path('/usr/share/bpm/index.json')):
    base = home / '.local/share/bpm'
    tab, start, catalog = 'Available', 0, builtin
    while True:
        try:
            installed = {p.parent.name: json.loads(p.read_text()) for p in base.glob('*/manifest.json')
                         if not p.parent.name.startswith('.')}
            rows = []
            if tab == 'Catalogues':
                paths = [builtin] + sorted((home / 'Downloads').glob('*/index.json'))
                for path in paths:
                    rows.append(('Bypasser' if path == builtin else clean(path.parent.name),
                                 'Bundled apps' if path == builtin else 'Local / Downloads', 'Select'))
            else:
                index = installed if tab == 'Installed' else catalogue(catalog)
                if not isinstance(index, dict):
                    raise ValueError('Invalid catalogue')
                packages = sorted(name(p) for p in index if tab == 'Installed' or p not in installed)
                for pkg in packages:
                    data = index[pkg]
                    rows.append((clean(data.get('title', pkg)), clean(data.get('description', pkg)),
                                 'Manage' if tab == 'Installed' else 'Install'))
            start = min(start, max(0, (len(rows)-1)//3*3))
            source = ('Bypasser' if catalog == builtin else clean(catalog.parent.name)[:18]) if tab == 'Available' else tab
            key = show(tab, f'{source}   /   {len(rows)} items   /   Page {start//3+1}',
                       '\n'.join('\t'.join(r) for r in rows[start:start+3]))
            if not key:
                return
            if key in ('a','i','c'):
                tab, start = {'a':'Available', 'i':'Installed', 'c':'Catalogues'}[key], 0
            elif key in ('<','>'):
                start = max(0, start + (3 if key == '>' else -3))
            elif key in ('1','2','3') and start+int(key)<=len(rows):
                pos = start+int(key)-1
                if tab == 'Catalogues':
                    catalog, tab, start = paths[pos], 'Available', 0
                    continue
                pkg = packages[pos]
                args = argparse.Namespace(package=pkg, index=catalog)
                if tab == 'Installed':
                    point = base/'.previous'/pkg/'manifest.json'
                    current = clean(installed[pkg].get('version', '?'))
                    if point.is_file():
                        saved = json.loads(point.read_text())
                        before = clean(saved.get('version', '?'))
                        prompt = f'Current: {current}   /   Saved: {before}\nRestore pauses automatic updates.\nOnly use a trusted previous version.'
                        choice = show('Manage', pkg[:36], prompt)
                        if choice not in ('r', 'y'):
                            continue
                        if choice == 'r':
                            if show('Restore', pkg[:36], f'Exchange {current} for {before}?\nThis may revert security fixes.') != 'y':
                                continue
                            args.command = 'rollback'
                            args.expected = installed[pkg], saved
                            manage(home, args)
                            continue
                    if show('Remove', pkg[:36], 'Remove this package and its restore\npoint from your account?') != 'y':
                        continue
                    args.command = 'remove'
                else:
                    args.approved = resolve(index, pkg, installed)
                    args.reviewed = index
                    lines = textwrap.wrap(', '.join(args.approved), 38)
                    if len(lines)>4:
                        raise ValueError('Plan too long. Review with bpm plan in Terminal.')
                    if show('Install', pkg[:36], 'Only install from trusted sources.\nPackages and dependencies:\n'+'\n'.join(lines)) != 'y':
                        continue
                    args.command = 'install'
                manage(home, args)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as exc:
            show('Message', 'Unable to complete action', '\n'.join(textwrap.wrap(clean(exc),38)))
            if tab == 'Available' and catalog == builtin:
                tab = 'Installed'
            else:
                tab, catalog = 'Catalogues', builtin
            start = 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for cmd in ('gui', 'list', 'plan', 'install', 'run', 'remove', 'fetch', 'update', 'auto-on', 'auto-off', 'sync', 'rollback'):
        sub = commands.add_parser(cmd)
        if cmd not in ('list', 'gui', 'sync'):
            sub.add_argument('package')
        if cmd in ('fetch', 'auto-on'):
            sub.add_argument('url')
        if cmd in ('install', 'plan', 'update'):
            sub.add_argument('index', type=Path)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Use a non-root installed account')
    try:
        if args.command == 'gui':
            gui(Path.home())
        elif args.command == 'sync':
            sync(Path.home())
        elif args.command == 'fetch':
            print(fetch(Path.home(), args.package, args.url))
        else:
            manage(Path.home(), args)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
