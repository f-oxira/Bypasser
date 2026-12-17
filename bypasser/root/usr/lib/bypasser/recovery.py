"""Reversible per-user desktop reset, never a disk wipe or password reset."""
import argparse
from contextlib import nullcontext
import json
import hashlib
import subprocess
import time
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

FILES = ('.bypasser-desktop', '.bypasser-avatar', '.bypasser-wallpaper')


def copy_settings(source, destination):
    for name in FILES:
        path = source / name
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            continue
        with os.fdopen(fd, 'rb') as src:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 32*1024**2:
                raise ValueError('Unexpected settings file')
            with (destination/name).open('xb') as out:
                shutil.copyfileobj(src, out)
                out.flush()
                os.fsync(out.fileno())



def fingerprints(folder):
    result={}
    for name in FILES:
        path=folder/name
        if path.exists():
            with path.open('rb') as f:
                result[name]=hashlib.file_digest(f,'sha256').hexdigest()
    return result


def backup(home, base):
    # A killed process should never leave a partial snapshot in the picker.
    stage = Path(tempfile.mkdtemp(dir=base,prefix='.saving-'))
    try:
        copy_settings(home,stage)
        with (stage/'checksums.json').open('x') as f:
            json.dump(fingerprints(stage),f,sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        final=base/('saved-'+stage.name[-8:])
        stage.rename(final)
        return final.name
    except BaseException:
        shutil.rmtree(stage)
        raise


def install_settings(home, staged):
    # Keep an independent reference to every existing inode while applying
    # changes. On a write failure undo every completed replacement in reverse.
    undo=staged/'undo'
    undo.mkdir()
    for name in FILES:
        try:
            os.link(home/name,undo/name,follow_symlinks=False)
        except FileNotFoundError:
            continue
    applied=[]
    try:
        for name in FILES:
            if (staged/name).exists():
                (staged/name).replace(home/name)
            else:
                (home/name).unlink(missing_ok=True)
            applied.append(name)
    except OSError:
        for name in reversed(applied):
            if (undo/name).exists():
                (undo/name).replace(home/name)
            else:
                (home/name).unlink(missing_ok=True)
        raise


def snapshots(base):
    return sorted((p for p in base.glob('saved-*') if not p.is_symlink() and p.is_dir()
                   and re.fullmatch('saved-[a-z0-9_]{8}',p.name)),
                  key=lambda p:(p.stat().st_mtime_ns,p.name), reverse=True)


def recover(home, operation, snapshot=None):
    base = home / '.bypasser-recovery'
    base.mkdir(mode=0o700, exist_ok=True)
    if base.is_symlink() or base.stat().st_uid!=os.getuid() or base.stat().st_mode&0o077:
        raise ValueError('Invalid recovery directory')
    if operation == 'list':
        return '\n'.join(p.name for p in snapshots(base))
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        staged = Path(tmp)
        if operation == 'restore':
            if not re.fullmatch(r'saved-[a-z0-9_]{8}', snapshot or ''):
                raise ValueError('Choose a snapshot from recover-desktop list')
            source = base / snapshot
            if not source.is_dir() or source.is_symlink():
                raise ValueError('Snapshot not found')
            copy_settings(source, staged)
            checks=source/'checksums.json'
            if checks.is_symlink():
                raise ValueError('Unexpected checksum link')
            if checks.exists():
                if (not checks.is_file() or checks.stat().st_size>1024
                        or json.loads(checks.read_text())!=fingerprints(staged)):
                    raise ValueError('Snapshot changed or incomplete')
        elif operation not in ('backup','reset'):
            raise ValueError('Unknown recovery action')
        saved=backup(home,base)
        if operation!='backup':
            install_settings(home,staged)
        return saved


def prompt(kind,title,detail,body):
    result=subprocess.run(['/bin/desk','--prompt',kind,title,detail,body],capture_output=True,text=True)
    return '' if result.returncode else result.stdout.strip()


def waiting(ask,message):
    # As with app updates, close the progress window on EOF. Never pass the
    # authentication socket to a framebuffer subprocess.
    if ask is not prompt or not message:
        return nullcontext()
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from update_manager import progress
    return progress(message)


def factory_available():
    return os.getuid()==1000 and any(Path(p).is_file() for p in ('/etc/factory-available','/etc/factory-reset'))


def factory_gui(cancel,ask=prompt):
    import socket
    if not factory_available():
        ask('system-message','Reset unavailable','Requires owner and installation image.','Nothing changed.')
        return
    if cancel:
        phrase='CANCEL FACTORY'
        detail='Keep this system at next restart.'
    else:
        phrase='FACTORY RESET'
        detail='Fresh OS. Only owner login is kept.'
        if ask('system-review','Factory reset','All homes, apps and settings go offline.',
               'Not a secure erase. Type BACKED UP.')!='BACKED UP':
            return
    if ask('system-review','Confirm reset',detail,'Type '+phrase+' to confirm.')!=phrase:
        return
    result=subprocess.run(['/bin/desk','--prompt','account','Owner password',
                           'Enter your password. Verification may take time.',''],capture_output=True)
    password=result.stdout.rstrip(b'\n')
    if result.returncode or not 1<=len(password)<=64:
        return
    with socket.socket(fileno=os.dup(3)) as channel:
        with waiting(ask,None if cancel else 'Checking the factory image...'):
            channel.sendall((b'\0JU' if cancel else b'\0JF')+password+b'\0')
            ok=channel.recv(1)==b'\0'
    if not ok:
        ask('system-message','Request failed','Check password, free space and image.',
            'Cancel any pending profile change first.')
    elif cancel:
        ask('system-message','Reset cancelled','No factory reset pending.','Continue using this system.')
    else:
        ask('system-message','Reset scheduled','Restart to use the original OS.',
            'Password changes paused until restart.')


def profile_gui(ask=prompt):
    import socket
    status='Factory reset available. Restart manually.' if factory_available() else 'Changes take effect at next normal boot.'
    key=ask('manage','Profile recovery',status,
            'Profile reset starts a blank home.\nSwitch exchanges both homes.\nDisable Shield exec for profile changes.\nFactory reset starts a clean OS. No wipe.')
    if key in ('4','b'):
        factory_gui(key=='b',ask)
        return
    if key not in ('1','2','3'):
        return
    verb,code={'1':('RESET',b'N'),'2':('SWITCH',b'S'),'3':('CANCEL',b'C')}[key]
    if ask('review',verb.title()+' profile','Keep both homes. Restart manually.',
           'Type '+verb+' to confirm.')!=verb:
        return
    result=subprocess.run(['/bin/desk','--prompt','account','Confirm profile change',
                           'Enter current account password.',''],capture_output=True)
    password=result.stdout.rstrip(b'\n')
    if result.returncode or not 1<=len(password)<=64:
        return
    with socket.socket(fileno=os.dup(3)) as channel:
        channel.sendall(b'\0J'+code+password+b'\0')
        ok=channel.recv(1)==b'\0'
    if ok:
        ask('message','Profile recovery','Cancelled.' if key=='3' else 'Scheduled for next normal boot.',
            'Neither profile will be erased.')
    else:
        ask('message','Not scheduled','Check password and Shield exec.',
            'Only one saved home is supported.')


def saved_gui(home,ask=prompt,summary=Path('/run/system-versions')):
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import updater
    if os.getuid()!=1000 or not summary.is_file():
        ask('system-message','Installation unavailable','Requires an owner and a second system.',
            'No changes made to your download.')
        return
    folder=home/'.local/share/bypasser-updates'
    try:
        number=updater.read(folder/'highest')
        current=re.search(r'^VERSION_ID=(.+)$',updater.OS_INFO.read_text(),re.M)[1]
        if updater.version(number)<=updater.version(current):
            raise ValueError('Not newer')
        with waiting(ask,'Checking the saved OS and signatures...'):
            info=updater.verify_directory(folder/('v'+number),number,updater.KEY)
        if updater.read(folder/'highest')!=number:
            raise ValueError('Changed')
    except (ValueError,TypeError,OSError,KeyError):
        ask('system-message','Verification failed','Stage a newer signed system first.','No boot changes made.')
        return
    versions_gui(ask,summary,info)


def versions_gui(ask=prompt,summary=Path('/run/system-versions'),saved=None):
    import socket
    if not summary.exists():
        ask('system-message','System versions','No verified second system is available.',
            'This installation cannot switch versions.')
        return
    data=json.loads(summary.read_text())
    running=data['running']['revision'][:12]
    target=data['target']
    choice=data['choice']
    detail={'install':'Ready to try','restore':'Previous system','cancel':'Scheduled','none':'No change available'}[choice]
    body=detail+(': '+target['revision'][:12] if target else '')
    if saved:
        if data.get('installed') and choice in ('none','restore'):
            if choice=='restore' and ask('system-review','Replace restore point',
                    'New update replaces previous rollback.', 'Type REPLACE to continue.')!='REPLACE':
                return
            choice='install'
            target=saved
        elif (choice!='install' or not target or target['revision']!=saved['revision'] or
                data.get('manifest_id')!=saved['manifest_id']):
            ask('system-message','Installation unavailable','No matching prepared system slot.',
                'This download has not been installed.')
            return
        body=('Download: v' if data.get('installed') else 'Prepared: v')+saved['version']+' / '+target['revision'][:12]
    answer=ask('manage','System versions',choice,'Running: '+running+'\n'+body)
    restart=answer=='2' and choice in ('install','restore')
    if not restart and (answer!='1' or choice=='none'):
        return
    verb,code={'install':('INSTALL',b'I'),'restore':('RESTORE',b'V'),'cancel':('CANCEL',b'X')}[choice]
    if restart:
        code=code.lower()
    if saved:
        code=(b'd' if restart else b'D')+saved['manifest_id'].encode('ascii')
    phrase=verb+' RESTART' if restart else verb
    warning='Save your work. Restart immediately.' if restart else body
    if ask('system-review',verb.title()+' system',warning,'Type '+phrase+' to confirm.')!=phrase:
        return
    result=subprocess.run(['/bin/desk','--prompt','account','Account password',
                           'Enter your password to continue.',''],capture_output=True)
    password=result.stdout.rstrip(b'\n')
    if result.returncode or not 1<=len(password)<=64:
        return
    with socket.socket(fileno=os.dup(3)) as channel:
        with waiting(ask,'Preparing the second system...' if saved else None):
            channel.sendall(b'\0J'+code+password+b'\0')
            status=channel.recv(1)
    if status==b'\2':
        ask('system-message','Restart needed','Change scheduled. Restart manually.','Save all open work before restarting.')
    elif status!=b'\0':
        ask('system-message','Request failed','Check your password and boot status.','Reopen System versions before retrying.')
    elif restart:
        return
    elif choice=='cancel':
        ask('system-message','Change cancelled','Current system will remain active.','No profile changes made.')
    else:
        ask('system-message','Change scheduled','Restart to try the selected system.','Your home folder stays in place.')


def gui(home,ask=prompt):
    start=0
    status='Appearance and preferences only'
    while True:
        names=recover(home,'list').splitlines()
        start=min(start,max(0,(len(names)-1)//3*3))
        lines=[]
        for name in names[start:start+3]:
            path=home/'.bypasser-recovery'/name
            stamp=time.strftime('%Y-%m-%d  %H:%M',time.localtime(path.stat().st_mtime))
            lines.append(name+'\t'+stamp+('' if (path/'checksums.json').exists() else '  Legacy'))
        answer=ask('manage','Desktop backups',status,'\n'.join(lines))
        if not answer:
            return 0
        if answer in ('<','>'):
            start=max(0,start+(3 if answer=='>' else -3))
            continue
        try:
            if answer=='s':
                versions_gui(ask)
                continue
            if answer=='p':
                profile_gui(ask)
                continue
            if answer=='b':
                status='Created '+recover(home,'backup')
                start=0
                continue
            if answer=='d':
                operation,snapshot='reset',None
            elif answer in ('1','2','3') and start+int(answer)<=len(names):
                operation,snapshot='restore',names[start+int(answer)-1]
            else:
                continue
            phrase=operation.upper()
            if ask('review',operation.title()+' desktop',snapshot or 'Back up first and reset preferences.',
                   'Type '+phrase+' to apply.')!=phrase:
                status='Cancelled. No preferences changed.'
                continue
            saved=recover(home,operation,snapshot)
            ask('message','Desktop updated','Previous settings: '+saved,'Continue to return to your session.')
            return 42
        except (OSError,ValueError):
            status='Unable to apply. Check your backups.'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['saved','gui','list','backup','reset','restore'])
    parser.add_argument('snapshot', nargs='?')
    args = parser.parse_args()
    if not os.getuid():
        parser.error('Use an installed account')
    os.umask(0o077)
    try:
        if args.action=='saved':
            raise SystemExit(saved_gui(Path.home()))
        if args.action=='gui':
            raise SystemExit(gui(Path.home()))
        print(recover(Path.home(), args.action, args.snapshot))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
