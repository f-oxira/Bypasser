"""Shield: on-demand ClamAV scanning for the signed-in account."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

SCAN = '/usr/bin/clamscan'
UPDATE = '/usr/bin/freshclam'


def private(folder):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if folder.resolve()!=folder or folder.stat().st_uid!=os.getuid() or folder.stat().st_mode & 0o077:
        raise ValueError('Unsafe Shield folder')
    return folder


def state(home):
    return private(home/'.local/share/bypasser-shield')


def write(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',delete=False) as out:
        out.write(content)
    os.replace(out.name,path)


def save(base, message, findings=()):
    write(base/'result',json.dumps([message,time.strftime('%Y-%m-%d %H:%M'),*findings]))
    write(base/'notice','Shield: '+message if findings or not message.startswith('No alerts') else '')


def definitions(db):
    files = [path for name in ('main','daily') for path in (db/(name+'.cvd'),db/(name+'.cld'))
             if path.is_file() and not path.is_symlink() and path.stat().st_size]
    if {p.stem for p in files}!={'main','daily'}:
        return 'Update required'
    daily=max(p.stat().st_mtime for p in files if p.stem=='daily')
    return 'Out of date' if time.time()-daily>7*86400 else 'Present'


def update(db):
    # Use FreshClam's official database format and signature verification.
    if not re.fullmatch(r'/[a-zA-Z0-9_./-]+',str(db)):
        raise ValueError('Unsupported database path')
    with tempfile.NamedTemporaryFile(dir=db.parent,mode='w') as conf:
        conf.write(f'DatabaseDirectory {db}\nDatabaseMirror database.clamav.net\nTestDatabases yes\n')
        conf.flush()
        result=subprocess.run([UPDATE,'--config-file='+conf.name,'--stdout'],timeout=1800,
                              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return 'Definitions updated' if result.returncode==0 and definitions(db)=='Present' else 'Update failed; check network and space'


def scan(home, db, mode):
    if definitions(db)=='Update required':
        return 'Update definitions before scanning', []
    target=home/'Downloads' if mode=='quick' else home
    if not target.is_dir() or target.resolve()!=target:
        return 'Scan folder missing or unsafe', []
    cmd=[SCAN,'--database='+str(db),'--official-db-only=yes','--recursive=yes','--infected',
         '--follow-dir-symlinks=0','--follow-file-symlinks=0','--cross-fs=no',
         '--alert-exceeds-max=yes','--exclude-dir=^'+re.escape(str(db.parent))+'(/|$)',str(target)]
    with tempfile.TemporaryFile() as report:
        result=subprocess.run(cmd,stdout=report,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,timeout=3600)
        report.seek(0)
        findings=[]
        total=0
        summary={}
        for raw in report:
            line=raw.decode('utf-8','replace').strip()
            if line.endswith(' FOUND'):
                total+=1
                if len(findings)<100:
                    findings.append(''.join(c if ' '<=c<='~' else '?' for c in line.removeprefix(str(home)+'/'))[:512])
            match=re.fullmatch(r'(Scanned files|Infected files|Total errors):\s*([0-9]+)',line)
            if match:
                summary[match[1]]=int(match[2])
    count=summary.get('Scanned files',0)
    if result.returncode not in (0,1) or summary.get('Total errors') or summary.get('Infected files')!=total or bool(total)!=bool(result.returncode):
        return 'Scan incomplete; check definitions', findings
    if total:
        return f'{total} alerts in {count} files',findings
    return (f'No alerts in {count} scanned files' if count else 'No files scanned'),[]


def run(home, mode):
    base=state(home)
    db=private(base/'definitions')
    with (base/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        update_result=None
        if mode=='auto':
            if not (base/'automatic').is_file():
                return 'Disabled'
            last=base/'last-auto'
            if last.is_file() and 0<=time.time()-last.stat().st_mtime<86400:
                return 'Already checked today'
            write(last,'')
            try:
                update_result=update(db)
            except (OSError,subprocess.TimeoutExpired):
                update_result='Update failed; using local definitions'
            if not (base/'automatic').is_file():
                return 'Disabled'
            mode='quick'
        try:
            if mode=='update':
                message=update(db)
                write(base/'update-status',message)
            else:
                message, findings=scan(home,db,mode)
                (base/'update-status').unlink(missing_ok=True)
                if mode=='quick' and findings and message.startswith(tuple('123456789')) and (base/'contain').is_file():
                    isolated=0
                    for entry in findings:
                        if not (base/'contain').is_file():
                            break
                        name,_,signature=entry.rpartition(': ')
                        if not Path(name).is_relative_to('Downloads') or signature.startswith('Heuristics.'):
                            continue
                        try:
                            isolate(home,entry,automatic=True)
                            isolated+=1
                        except (OSError,ValueError,subprocess.TimeoutExpired):
                            continue  # Keep the alert for manual review.
                    message=f'{isolated} isolated; {len(findings)} saved alerts'
                save(base,message,findings)
                if update_result and str(update_result).startswith('Update failed'):
                    write(base/'update-status',update_result)
                    if not findings:
                        write(base/'notice','Shield: definitions update failed')
            return message
        except (OSError,ValueError,subprocess.TimeoutExpired):
            write(base/'update-status','Operation failed or timed out')
            raise


def snapshot(folder):
    if folder.resolve()!=folder:
        raise ValueError('Unsafe Downloads folder')
    entries={}
    for root, dirs, files in os.walk(folder):
        for name in files:
            path=Path(root)/name
            try:
                st=path.lstat()
                entries[path]=(st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
            except FileNotFoundError:
                continue
    return entries


def watch(home):
    base=state(home)
    with (base/'watch-lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        previous=None
        while (base/'watch').exists():
            try:
                current=snapshot(home/'Downloads')
                if current!=previous and definitions(base/'definitions')!='Update required':
                    outcome=run(home,'quick')
                    if not outcome.startswith('Scan incomplete'):
                        previous=current
            except BlockingIOError:
                pass  # Retry when another scan finishes.
            except (OSError,ValueError,subprocess.TimeoutExpired):
                write(base/'notice','Shield: background check failed')
            time.sleep(15)


def isolate(home, entry, automatic=False):
    # Never move a file based solely on parsed scanner output. Verify the
    # exact open file again, and reject ambiguous, linked or changed paths.
    base=state(home)
    relative,sep,signature=entry.rpartition(': ')
    path=home/relative
    if not sep or not signature.endswith(' FOUND') or not path.is_relative_to(home) or path.resolve()!=path or path.is_relative_to(base):
        raise ValueError('Unsafe or abbreviated path')
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.getuid():
        raise ValueError('Not a private regular file')
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as src:
        def unchanged():
            now=os.fstat(src.fileno())
            return os.path.samestat(st,now) and now.st_ctime_ns==st.st_ctime_ns and os.path.samestat(now,path.lstat())
        if not unchanged():
            raise ValueError('File changed')
        result=subprocess.run([SCAN,'--database='+str(base/'definitions'),'--official-db-only=yes','--no-summary','-'],
                              stdin=src,capture_output=True,timeout=300)
        if result.returncode!=1 or not result.stdout.rstrip().endswith(b' FOUND') or not unchanged():
            raise ValueError('Detection not confirmed')
        if automatic and (not (base/'contain').is_file() or not result.stdout.rstrip().endswith(b': '+signature.encode()) or not path.is_relative_to(home/'Downloads')):
            raise ValueError('Automatic isolation not confirmed')
        item=Path(tempfile.mkdtemp(dir=private(base/'vault')))
        write(item/'origin',relative)
        path.rename(item/'payload')
        os.fchmod(src.fileno(),0)


def restore(home,item):
    relative=(item/'origin').read_text()
    target=home/relative
    payload=item/'payload'
    if not target.is_relative_to(home) or target.resolve()!=target or target.is_relative_to(state(home)) or payload.is_symlink():
        raise ValueError('Invalid destination')
    os.link(payload,target,follow_symlinks=False)  # Never overwrite a replacement.
    payload.chmod(0o600)
    payload.unlink()
    (item/'origin').unlink()
    item.rmdir()


def gui(home):
    base=state(home)
    page=0
    vault=False
    feedback=''
    confirm=None
    while True:
        try:
            rows=json.loads((base/'result').read_text())
        except (FileNotFoundError,ValueError):
            rows=['No scan yet','']
        with (base/'lock').open('a') as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
                busy=False
            except BlockingIOError:
                busy=True
        if vault:
            items=sorted(private(base/'vault').glob('*/payload'))
            rows=['Quarantine','Restore only trusted files',*[p.with_name('origin').read_text() for p in items]]
        alerts=rows[2:]
        page=min(page,max(0,len(alerts)-1))
        info=base/'update-status'
        result_text=info.read_text()[:40] if not vault and info.is_file() else rows[0]
        lines=['Working... Refresh for results' if busy else feedback or result_text,rows[0] if result_text!=rows[0] else rows[1]]
        if alerts:
            entry=alerts[page]
            lines.extend([f'Item {page+1} of {len(alerts)} saved',entry[:39],entry[39:78],entry[78:117]])
        result=subprocess.run(['/bin/desk','--prompt','manage','Shield',definitions(base/'definitions')+(' / Auto' if (base/'automatic').is_file() else '')+(' / Watch' if (base/'watch').exists() else '')+(' / Vault' if vault else '')+(' / Q' if (base/'contain').exists() else ''),'\n'.join(lines)],capture_output=True,text=True)
        key=result.stdout.strip()
        if result.returncode or not key:
            return
        feedback=''
        selected=(vault,entry,items[page] if vault else None) if alerts else None
        if key=='m' and selected and not busy:
            if selected!=confirm:
                confirm=selected
                feedback='Press Restore again to confirm' if vault else 'Press Isolate again to confirm'
                continue
            try:
                if vault:
                    restore(home,items[page].parent)
                    feedback='Restored without execute permission'
                else:
                    isolate(home,entry)
                    feedback='Isolated. Rescan to update results.'
            except (OSError,ValueError,subprocess.TimeoutExpired):
                feedback='Action failed. Check file and rescan.'
        confirm=None
        if key=='4':
            flag=base/'contain'
            if flag.exists():
                flag.unlink()
            else:
                write(flag,'enabled')
            feedback='Auto isolate Downloads: '+('on' if flag.exists() else 'off')
        if key=='b':
            vault=not vault
            page=0
        if key=='g':
            flag=base/'watch'
            if flag.exists():
                flag.unlink()
            else:
                write(flag,'enabled')
                subprocess.Popen(['/bin/shield','watch'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        if key=='n':
            flag=base/'automatic'
            if flag.is_file():
                flag.unlink()
            else:
                write(flag,'enabled')
        if key in ('<','>'):
            page=max(0,page+(1 if key=='>' else -1))
        if key in ('1','2','3') and not busy:
            page=0
            subprocess.Popen(['/bin/shield',{'1':'quick','2':'home','3':'update'}[key]],
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            time.sleep(.2)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['quick','home','update','auto','watch','gui'],default='gui',nargs='?')
    mode=parser.parse_args().mode
    if not os.getuid():
        parser.error('Use a standard account')
    os.umask(0o077)
    try:
        if mode=='watch':
            watch(Path.home())
        elif mode=='gui':
            gui(Path.home())
        else:
            print(run(Path.home(),mode))
    except BlockingIOError:
        parser.error('Shield is already working')
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
