"""Review signed GitHub package updates. No privileged installation or shell."""
import argparse
import base64
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import fcntl
from urllib.error import HTTPError
from http.client import HTTPException
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpm
import updater

ERRORS = (ValueError, OSError, KeyError, TypeError, AttributeError, HTTPException,
          zipfile.BadZipFile, RuntimeError, EOFError)


def release_url(tag):
    if not isinstance(tag, str) or not tag.startswith('v'):
        raise ValueError('Bad release tag')
    updater.version(tag[1:])
    return f'https://github.com/{updater.REPO}/releases/download/{tag}/'


def save_cache(base, source):
    # Only public, signed index bytes, never ZIPs, credentials or local app lists.
    tag, _, path, _ = source
    data = {'tag': tag, 'checked': int(time.time())}
    for name in ('index.json', 'index.json.sig'):
        data[name] = base64.b64encode((path.parent/name).read_bytes()).decode('ascii')
    updater.write(base/'.github-catalogue', json.dumps(data))


def cached(base, folder):
    with (base/'.github-catalogue').open('rb') as stream:
        raw = stream.read(2**21)
    if len(raw) >= 2**21:
        raise ValueError('Cache too large')
    data = json.loads(raw)
    if type(data['checked']) is not int or not 0 <= time.time()-data['checked'] < 86400:
        return None
    tag = data['tag']
    url = release_url(tag)
    for name in ('index.json', 'index.json.sig'):
        (folder/name).write_bytes(base64.b64decode(data[name], validate=True))
    path = folder/'index.json'
    index = bpm.catalogue(path)
    if not isinstance(index, dict):
        raise ValueError('Bad index')
    return tag, url, path, index


def remote(folder, fetch):
    if not bpm.TRUST.is_file():
        raise ValueError('Missing catalogue key')
    release = json.loads(updater.small(fetch, updater.LATEST, 1024**2))
    if release['draft'] is not False or release['prerelease'] is not False:
        raise ValueError('Not a stable release')
    tag = release['tag_name']
    url = release_url(tag)
    for filename, size in [('index.json', 1024**2), ('index.json.sig', 64)]:
        (folder/filename).write_bytes(updater.small(fetch, url+filename, size))
    path = folder/'index.json'
    index = bpm.catalogue(path)
    if not isinstance(index, dict):
        raise ValueError('Bad index')
    return tag, url, path, index


def scan(home, index):
    pending, blocked = [], []
    base = home/'.local/share/bpm'
    for manifest in sorted(base.glob('*/manifest.json')):
        pkg = manifest.parent.name
        if pkg.startswith('.') or pkg not in index:
            continue
        try:
            bpm.name(pkg)
            old = json.loads(manifest.read_text())
            new = index[pkg]
            if bpm.version(new) <= bpm.version(old):
                continue
            size = new.get('bytes', 1)
            if type(size) is not int or not 0 < size <= 1024**3:
                raise ValueError('Invalid package length')
            bpm.compatible(old, new)
            pending.append((pkg, old))
        except ERRORS:
            blocked.append(pkg)
    return pending, blocked


@contextmanager
def progress(message):
    # A private pipe keeps the framebuffer dialog open only while the
    # parent is working. EOF also restores the console if the parent dies.
    reader, writer = os.pipe()
    child = None
    with os.fdopen(reader, 'rb'):
        try:
            child = subprocess.Popen(['/bin/desk', '--prompt', 'manage', 'Updating',
                                      message, str(reader)], pass_fds=(reader,))
            yield
        finally:
            os.close(writer)
            if child is not None:
                child.wait()


def install(home, source, selected, fetch, busy=nullcontext):
    tag, url, path, index = source
    failed = []
    for position, (pkg, old) in enumerate(selected, 1):
        archive = path.parent/(bpm.name(pkg)+'.zip')
        try:
            with busy(f'{position} of {len(selected)}: {pkg[:24]}'):
                with fetch(url+archive.name) as stream, archive.open('xb') as out:
                    limit = index[pkg].get('bytes', 1024**3)
                    while block := stream.read(65536):
                        if out.tell()+len(block) > limit:
                            raise ValueError('Archive too large')
                        out.write(block)
                    if 'bytes' in index[pkg] and out.tell() != limit:
                        raise ValueError('Truncated package')
                # Recheck signature, reviewed versions and installed state under BPM's lock.
                bpm.manage(home, argparse.Namespace(command='update', package=pkg,
                           index=path, reviewed=index, expected=old))
        except ERRORS:
            failed.append(pkg)
        finally:
            archive.unlink(missing_ok=True)
    return failed


def prompt(page, status, lines):
    result = subprocess.run(['/bin/desk', '--prompt', 'manage', page, status,
                             '\n'.join(lines)], capture_output=True, text=True)
    return result.stdout.strip() if not result.returncode else ''


def auto(home, fetch=updater.request):
    # Never install packages from a notification check. Explicit BPM
    # subscriptions are independent and have their own publisher URLs.
    base = home/'.local/share/bpm'
    mode = base/'.github-notify'
    if not mode.is_file():
        return
    with (base/'.github-lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        now = int(time.time())
        if 0 <= now-int(updater.read(base/'.github-checked', '0')) < 86400:
            return
        with tempfile.TemporaryDirectory(dir=base, prefix='.updates-') as temp:
            source = remote(Path(temp), fetch)
            rows, _ = scan(home, source[3])
            if mode.is_file():
                save_cache(base, source)
        if mode.is_file():
            updater.write(base/'.github-status', f'App updates available: {len(rows)}' if rows else '')
            updater.write(base/'.github-checked', str(now))


def restore_gui(home, show):
    base = home/'.local/share/bpm'
    status, start = 'One saved version per package', 0
    while True:
        points = []
        for path in sorted((base/'.previous').glob('*/manifest.json')):
            try:
                pkg = bpm.name(path.parent.name)
                current = json.loads((base/pkg/'manifest.json').read_text())
                saved = json.loads(path.read_text())
                bpm.version(current)
                bpm.version(saved)
                bpm.compatible(current, saved)
                points.append((pkg, current, saved))
            except ERRORS:
                continue
        start = min(start, max(0, (len(points)-1)//4*4))
        visible = points[start:start+4]
        lines = [f"{pkg[:20]}  {cur['version']} > {saved['version']}"[:37]
                 for pkg, cur, saved in visible]
        title = f'{len(points)} saved | {start//4+1}/{max(1,(len(points)+3)//4)}'
        key = show('App restore', title, [status]+lines)
        if not key or key == 'b':
            return
        if key == '<':
            start = max(0, start-4)
        elif key == '>' and start+4 < len(points):
            start += 4
        elif key in ('1','2','3','4') and int(key)<=len(visible):
            pkg, cur, saved = visible[int(key)-1]
            if show('Confirm restore', pkg[:38], ['Restore version '+str(saved['version']),
                    'Turns off this BPM subscription']) != 's':
                continue
            try:
                bpm.manage(home, argparse.Namespace(command='rollback', package=pkg, expected=(cur,saved)))
                status = 'Restored '+pkg[:24]
                (base/'.github-checked').unlink(missing_ok=True)
                (base/'.github-status').unlink(missing_ok=True)
            except ERRORS:
                status = 'Restore failed; check package state'


def confirmation(source, selected, bulk):
    tag, _, _, index = source
    sizes = [index[pkg].get('bytes') for pkg, _ in selected]
    origin = 'GitHub '+tag
    if all(sizes):
        origin += f' | {(sum(sizes)+1023)//1024:,} KiB'
    if bulk:
        return f'All {len(selected)} listed packages', [origin, 'Includes every page, not the OS image.',
                'One restore point per package.', 'If one fails, the others continue.']
    pkg, old = selected[0]
    new = index[pkg]
    notes = new.get('changes') or new.get('description') or 'No release notes supplied.'
    notes = ' '.join(str(notes).split()).encode('ascii','replace').decode()[:120]
    lines = [origin, f"Version {old['version']} to {new['version']}"]
    lines.extend(textwrap.wrap(notes, 40, max_lines=3, placeholder='...'))
    return pkg[:40], lines


def gui(home, show=prompt, fetch=updater.request):
    base = home/'.local/share/bpm'
    base.mkdir(parents=True, exist_ok=True)
    busy = progress if show is prompt else nullcontext
    mode = base/'.github-notify'
    status = 'Check GitHub for installed app updates'
    with tempfile.TemporaryDirectory(dir=base, prefix='.updates-') as temp:
        source, start = None, 0
        if mode.is_file() and (base/'.github-catalogue').is_file():
            try:
                source = cached(base, Path(temp))
                if source:
                    status = 'Saved catalogue: '+source[0]
            except ERRORS:
                status = 'Saved index invalid; check again'
        while True:
            rows, blocked = scan(home, source[3]) if source else ([], [])
            start = min(start, max(0, (len(rows)-1)//4*4))
            visible = rows[start:start+4]
            lines = [f"{pkg[:20]}  {old['version']} > {source[3][pkg]['version']}"[:37]
                     for pkg, old in visible]
            subtitle = f'{len(rows)} available  |  {start//4+1}/{max(1,(len(rows)+3)//4)}' if source else 'GitHub Releases'
            subtitle += ' | Alerts: '+('on' if mode.is_file() else 'off')
            key = show('Update Manager', subtitle, [status]+lines)
            if not key or key == 'b':
                return
            if key == 'n':
                if mode.is_file():
                    mode.unlink()
                    (base/'.github-catalogue').unlink(missing_ok=True)
                    (base/'.github-status').unlink(missing_ok=True)
                    status = 'Automatic app checks off'
                elif not bpm.TRUST.is_file():
                    status = 'No trusted catalogue key installed'
                else:
                    updater.write(mode, 'notify')
                    (base/'.github-checked').unlink(missing_ok=True)
                    status = 'Daily sign-in checks; no auto-install'
            elif key == 'p':
                restore_gui(home, show)
                status = 'Check GitHub for installed app updates'
                source, start = None, 0
            elif key == 'g':
                if subprocess.run(['/bin/bypass-update', 'gui']).returncode==43:
                    raise SystemExit(43)
            elif key == 'r':
                source, start = None, 0
                try:
                    with busy('Checking GitHub Releases...'):
                        source = remote(Path(temp), fetch)
                    rows, blocked = scan(home, source[3])
                    if mode.is_file():
                        save_cache(base, source)
                        updater.write(base/'.github-checked', str(int(time.time())))
                        (base/'.github-status').unlink(missing_ok=True)
                    status = 'Verified catalogue: '+source[0]
                    if blocked:
                        status = f'{len(blocked)} incompatible; review in Software'
                    elif not rows:
                        status = 'No matching updates in '+source[0]
                except HTTPError as exc:
                    source = None
                    status = 'Release or catalogue missing' if exc.code == 404 else 'GitHub request failed'
                except ERRORS:
                    source = None
                    status = 'Check failed: network or signature' if bpm.TRUST.is_file() else 'No trusted catalogue key installed'
            elif key == '>':
                if start+4 < len(rows):
                    start += 4
            elif key == '<':
                start = max(0, start-4)
            elif rows and (key == 'a' or key in ('1','2','3','4') and int(key)<=len(visible)):
                selected = rows if key == 'a' else [visible[int(key)-1]]
                title, details = confirmation(source, selected, key == 'a')
                if show('Confirm updates', title, details) != 's':
                    continue
                failed = install(home, source, selected, fetch, busy)
                (base/'.github-status').unlink(missing_ok=True)
                (base/'.github-checked').unlink(missing_ok=True)
                status = f'Installed {len(selected)-len(failed)} of {len(selected)}'
                if failed:
                    status += ' | Failed: '+failed[0][:14]


if __name__ == '__main__':
    if not os.getuid():
        raise SystemExit('Use an installed account')
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--auto', action='store_true')
    if parser.parse_args().auto:
        if Path('/etc/installed').exists() and not Path('/run/recovery-mode').exists():
            try:
                auto(Path.home())
            except ERRORS:
                sys.exit(1)
    else:
        gui(Path.home())
