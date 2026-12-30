"""User-session tools. VPN requests use fixed owner-only seat operations."""
import http.client
import fcntl
import os
import re
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import manager
import printing

HOME = Path.home()
BASE = HOME/'.local/share/system-tools'
JOBS = ('Hardware reports','Downloads scans','Storage reports')
START = ('Hardware reports','Downloads scans','Package sync','OS checks','App notices','Atlas','Notes','Settings','System','Network','Terminal')


def processes(proc=Path('/proc'),with_ticks=False):
    rows = []
    for node in proc.glob('[0-9]*'):
        try:
            if node.stat().st_uid != os.getuid():
                continue
            name, fields = (node/'stat').read_text(errors='replace').rsplit(')',1)
            fields = fields.split()
            name = ''.join(c if ' '<=c<='~' else '?' for c in name.partition('(')[2])
            ticks=(int(fields[11])+int(fields[12]),) if with_ticks else ()
            rows.append((int(node.name),name[:18],fields[0],int(fields[21])*os.sysconf('SC_PAGE_SIZE')//1048576,int(fields[19]))+ticks)
        except (OSError,IndexError,ValueError):
            continue
    return sorted(rows,key=lambda row:(-row[3],row[0]))


def terminate(row):
    pid = row[0]
    if pid in (1,os.getpid(),os.getppid()) or not os.getuid():
        raise ValueError('Protected process')
    fd = os.pidfd_open(pid)
    try:
        if not any(p[0]==pid and p[4]==row[4] and p[1]==row[1] for p in processes()):
            raise ValueError('Process changed')
        signal.pidfd_send_signal(fd,signal.SIGTERM)
    finally:
        os.close(fd)


def event(text):
    BASE.mkdir(parents=True,exist_ok=True,mode=0o700)
    log = BASE/'events'
    if log.exists() and log.stat().st_size>65536:
        log.replace(BASE/'events.old')
    with log.open('a') as out:
        print(time.strftime('%m-%d %H:%M'),text,file=out)


def toggle(path):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if path.exists():
        path.unlink()
    else:
        path.touch(mode=0o600,exist_ok=False)


def record_job_return(index, result):
    """Best-effort, bounded history of the last return, never a health claim."""
    if result not in ('returned','error'):
        raise ValueError('Invalid job result')
    name=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',dir=BASE,prefix='.job-result-',delete=False) as out:
            name=out.name
            out.write(result+' '+time.strftime('%Y-%m-%d %H:%M',time.gmtime())+'\n')
        os.replace(name,BASE/f'job-{index}.last')
    except OSError:
        if name:
            try:
                os.unlink(name)
            except OSError:
                pass


def last_job_return(index):
    """Read only a small regular result file; a missing record proves nothing."""
    if not isinstance(index,int) or not 0<=index<len(JOBS):
        return 'Unknown'
    fd=None
    try:
        fd=os.open(BASE/f'job-{index}.last',os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=80:
            return 'Unknown'
        text=os.read(fd,81).decode('ascii').strip()
        match=re.fullmatch(r'(returned|error) ([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2})',text)
        if not match:
            return 'Unknown'
        time.strptime(match[2],'%Y-%m-%d %H:%M')
        return ('Returned' if match[1]=='returned' else 'Error')+' '+match[2]+' UTC'
    except (OSError,UnicodeError,ValueError):
        return 'Unknown'
    finally:
        if fd is not None:
            os.close(fd)


def scheduled(index):
    """Prevent overlapping manual and automatic runs of the same session job.

    The advisory lock coordinates cooperating processes in one user profile;
    it is not a security boundary against processes owned by the same user.
    """
    if not isinstance(index,int) or not 0<=index<len(JOBS):
        raise ValueError('Unknown job')
    BASE.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(BASE/f'job-{index}.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('Invalid job lock')
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return 'Already running.'
        try:
            result=_run_scheduled(index)
        except Exception:
            record_job_return(index,'error')
            raise
        record_job_return(index,'returned')
        return result
    finally:
        os.close(fd)


def _run_scheduled(index):
    if index==2:
        (BASE/'storage.txt').write_text('\n'.join(manager.report('Storage'))+'\n')
    elif index==0:
        reports=BASE/'reports'
        reports.mkdir(parents=True,exist_ok=True,mode=0o700)
        manager.save_snapshot(manager.snapshot(),reports)
        for old in sorted(reports.glob('hardware-*.json'),key=lambda p:p.stat().st_mtime)[:-24]:
            old.unlink()
    else:
        result=subprocess.run(['/bin/shield','quick'],check=True,timeout=1800,capture_output=True,text=True)
        return result.stdout.strip()[:80]


def valid_interval(value):
    return value.isascii() and value.isdecimal() and len(value)<=5 and 5<=int(value)<=10080


def event_rows(query, paths=None):
    """Bounded, best-effort tails, grouped by source rather than global time."""
    lines=[]
    if paths is None:
        paths=(BASE/'events',BASE/'events.old',Path('/var/log/messages'),Path('/var/log/syslog'))
    for path in paths:
        try:
            # Open without following symlinks or blocking on a substituted FIFO;
            # check the opened object, not a potentially stale pathname stat.
            fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
            with os.fdopen(fd,'rb') as log:
                info=os.fstat(log.fileno())
                if not stat.S_ISREG(info.st_mode):
                    continue
                offset=max(0,info.st_size-131072)
                log.seek(offset-1 if offset else 0)
                data=log.read(131073 if offset else 131072)
            if offset:
                # Use the preceding byte to distinguish a record boundary from
                # a fragment; never present a partial first record as whole.
                previous,data=data[:1],data[1:]
                if previous!=b'\n':
                    data=data.partition(b'\n')[2]
            label=''.join(c if c.isascii() and (c.isalnum() or c in '._-') else '?' for c in path.name)[:24]
            for line in reversed(data.decode('utf-8',errors='replace').split('\n')):
                line=''.join(c if c.isprintable() else '?' for c in line)
                if line and query.casefold() in line.casefold():
                    lines.append(label+': '+line[:512]+('…' if len(line)>512 else ''))
                    if len(lines)>=2000:
                        return lines
        except OSError:
            continue
    return lines or ['No matching readable events']


def worker():
    event('Session started')
    due=[0]*len(JOBS)
    previous=[None]*len(JOBS)
    while True:
        for i,name in enumerate(JOBS):
            slot=5 if i==2 else i
            interval=manager.read(BASE/f'interval{slot}')
            if interval!=previous[i]:
                due[i]=0
                previous[i]=interval
            if not valid_interval(interval) or (BASE/f'pause{slot}').exists():
                due[i]=0
                continue
            if due[i]<=time.monotonic():
                try:
                    outcome=scheduled(i)
                    event(outcome or name+' completed')
                except (OSError,subprocess.SubprocessError,ValueError):
                    event(name+' failed')
                due[i]=time.monotonic()+int(interval)*60
        time.sleep(30)


def prompt(title,rows,action=''):
    body='\n'.join(rows[:6]) if title=='Task Manager' else '\n'.join(line[:42] for line in rows[:5])
    result=subprocess.run(['/bin/desk','--prompt','manage','Tools: '+title,action,body],capture_output=True,text=True)
    return '' if result.returncode else result.stdout.strip()


def capture(camera,option=0):
    folder=HOME/('Pictures' if camera else 'Music')
    folder.mkdir(exist_ok=True)
    video=camera and option>0
    seconds=(0,10,30,60)[option] if camera else (15,30,60,300)[option]
    if camera:
        source=['v4l2','-i','/dev/video0']+(['-t',str(seconds),'-c:v','mjpeg','-f','matroska'] if video else ['-frames:v','1','-c:v','mjpeg','-f','image2pipe'])
    else:
        source=['alsa','-i','default','-t',str(seconds),'-f','wav']
    with tempfile.NamedTemporaryFile(dir=folder,prefix='Capture-',suffix='.mkv' if video else '.jpg' if camera else '.wav',delete=False) as out:
        try:
            subprocess.run(['/usr/bin/ffmpeg','-nostdin','-loglevel','error','-f',*source,'pipe:1'],stdout=out,stderr=subprocess.DEVNULL,check=True,timeout=seconds+15)
            if out.tell()<100:
                raise ValueError('No data')
        except (OSError,ValueError,subprocess.SubprocessError):
            Path(out.name).unlink(missing_ok=True)
            raise
    return Path(out.name).name


def print_queue(host):
    index=0
    states={3:'Pending',4:'Held',5:'Processing',6:'Stopped',7:'Cancelled',8:'Aborted',9:'Completed'}
    while True:
        jobs=printing.request(host,queue=True)
        if not jobs:
            prompt('Print queue',[host,'No visible jobs'])
            return
        index%=len(jobs)
        job=jobs[index][b'job-id']
        state=jobs[index].get(b'job-state')
        action='Cancel job' if state in (3,4,5,6) else ''
        key=prompt('Print queue',[host,f'{index+1} of {len(jobs)}',f'Job {job}',states.get(state,'Unknown')],action)
        if not key:
            return
        if key in ('<','>'):
            index+=1 if key=='>' else -1
        if action and key=='s' and prompt('Cancel job',[host,f'Job {job}'],'Confirm')=='s':
            printing.request(host,job=job,cancel=True)


def printer():
    saved=BASE/'printers'
    hosts=manager.read(saved).splitlines()[:12]
    host=None
    n=0
    import discovery
    nearby=[]
    while True:
        choices=hosts+['Find nearby printers','Enter hostname']+nearby
        n%=len(choices)
        action='Discover' if n==len(hosts) else 'Add' if n==len(hosts)+1 else 'Connect'
        key=prompt('Saved printers',[choices[n], 'Prev / Next to choose a printer', 'Only use trusted IPPS printers.'],action)
        if not key:
            return
        if key=='s':
            if action=='Discover':
                nearby=[h for h in discovery.browse() if h not in hosts]
                if not nearby:
                    prompt('Discovery',['No new secure printers advertised.'])
                n=len(hosts)+(2 if nearby else 1)
                continue
            if action=='Connect':
                host=choices[n]
            break
        if key in ('<','>'):
            n+=1 if key=='>' else -1
    if not host:
        host=entry('Printer Manager','IPPS printer hostname','Trusted TLS, port 631, /ipp/print')
    if not host:
        return
    state=printing.request(host).get(b'printer-state')
    if host not in hosts and prompt('Save printer',[host,'Remember for future print jobs?'],'Save')=='s':
        BASE.mkdir(parents=True,exist_ok=True)
        saved.write_text('\n'.join([host]+hosts[:11]))
    label={3:'Idle',4:'Processing',5:'Stopped'}.get(state,'Online')
    docs=sorted(p for p in (HOME/'Documents').glob('*.pdf') if p.is_file() and not p.is_symlink())
    i=0
    while True:
        key=prompt('Printer Manager',[host,label+' / Documents PDFs',
                   docs[i].name if docs else 'No PDF files in Documents'], 'Print PDF' if docs else '')
        if not key:
            return
        if key=='g':
            print_queue(host)
        if docs and key in ('<','>'):
            i=(i+(1 if key=='>' else -1))%len(docs)
        if docs and key=='s' and prompt('Send PDF',[host,*[docs[i].name[n:n+40] for n in range(0,120,40)]],'Confirm')=='s':
            with docs[i].open('rb') as stream:
                receipt=printing.request(host,stream.read(32*1024**2+1))
            job=receipt.get(b'job-id')
            if not job:
                prompt('Printer Manager',['Printer accepted the job.'])
                return
            states={3:'Pending',4:'Held',5:'Processing',6:'Stopped',7:'Cancelled',8:'Aborted',9:'Completed'}
            while True:
                state=receipt.get(b'job-state')
                can_cancel=state in (3,4,5,6)
                key=prompt('Print job',[host,f'Job {job}',states.get(state,'Accepted / refresh for status')],'Cancel job' if can_cancel else '')
                if not key or state in (7,8,9):
                    break
                if key=='s' and can_cancel and prompt('Cancel job',[host,f'Job {job}'],'Confirm')=='s':
                    printing.request(host,job=job,cancel=True)
                    prompt('Print job',['Cancellation requested.'])
                    break
                receipt=printing.request(host,job=job)
            return


def vpn_seat():
    import socket
    if os.getuid()!=1000:
        return
    with socket.socket(fileno=3) as channel:
        slot=0
        full=False
        while True:
            up=Path('/sys/class/net/bpwg0').exists()
            stats=Path('/sys/class/net/bpwg0/statistics')
            traffic='RX '+manager.read(stats/'rx_bytes')+' / TX '+manager.read(stats/'tx_bytes')+' bytes'
            key=prompt('VPN Manager',['WireGuard / '+('active interface' if up else f'profile {slot+1} of 3') ,
                'Interface up' if up else 'Interface down','Check active routing before use.' if up else 'Full tunnel / IPv4 and IPv6' if full else 'Private subnet only.',
                'Interface status is not a handshake.',traffic if up else ''],'Disconnect' if up else 'Connect')
            if not key:
                return
            if not up and key=='g':
                full=not full
            if not up and key in ('<','>'):
                slot=(slot+(1 if key=='>' else -1))%3
            if key=='s':
                if full and not up and prompt('Full tunnel',['Routes IPv4 and IPv6 for all users.', 'Requires dual-stack profile and DNS.', 'No kill switch. Disconnect when done.'],'Connect')!='s':
                    continue
                channel.sendall(b'\0w' if up else bytes([0,b'123'[slot] if full else b'WVv'[slot]]))
                if channel.recv(1)!=b'\0':
                    prompt('VPN Manager',['Check the system profile and firewall.'])


def agenda():
    from datetime import date, timedelta
    from calendar import monthrange
    day=date.today()
    while True:
        path=BASE/('agenda-'+day.isoformat())
        entry=manager.read(path)
        first,days=monthrange(day.year,day.month)
        key=prompt('Calendar',[f'{first} {days} {day.day}',day.strftime('%A %d %B %Y'),entry[:38] or 'No event',entry[38:],
                   ''],'Set event')
        if not key:
            return
        if key in ('<','>'):
            day+=timedelta(days=1 if key=='>' else -1)
        if key.startswith('day') and key[3:].isdigit() and 1<=int(key[3:])<=days:
            day=day.replace(day=int(key[3:]))
        if key=='s':
            result=subprocess.run(['/bin/desk','--prompt','system-review','Calendar',day.isoformat(),'Start with HH:MM for desktop reminder'],capture_output=True,text=True)
            if result.returncode==0:
                BASE.mkdir(parents=True,exist_ok=True)
                if result.stdout.strip():
                    path.write_text(result.stdout.strip())
                else:
                    path.unlink(missing_ok=True)


def fonts():
    import shutil
    target=HOME/'.local/share/fonts'
    index=0
    while True:
        entries=[]
        for category,folder in [('Download',HOME/'Downloads'),('Personal',target),('System',Path('/usr/share/fonts'))]:
            paths=folder.rglob('*') if category=='System' else folder.glob('*')
            entries.extend((category,p) for p in sorted(paths) if p.suffix.lower() in ('.ttf','.otf') and p.is_file() and not p.is_symlink())
        if not entries:
            prompt('Font Manager',['Place trusted TTF or OTF in Downloads.'])
            return
        index%=len(entries)
        category,path=entries[index]
        action={'Download':'Install','Personal':'Remove','System':''}[category]
        key=prompt('Font Manager',[f'{category} / {index+1} of {len(entries)}',path.name[:40],path.name[40:80],
                'User fonts for fontconfig clients only.','Install only files you trust.'],action)
        if not key:
            return
        if key in ('<','>'):
            index+=1 if key=='>' else -1
        if key=='s' and action and prompt(action+' font',[path.name[:40],path.name[40:80]],'Confirm')=='s':
            if action=='Remove':
                path.unlink()
            else:
                target.mkdir(parents=True,exist_ok=True)
                with path.open('rb') as source:
                    if source.read(4) not in (b'OTTO',b'\x00\x01\x00\x00') or path.stat().st_size>32*1024**2:
                        raise ValueError('Unsupported font')
                    source.seek(0)
                    with (target/path.name).open('xb') as dest:
                        shutil.copyfileobj(source,dest)
            index=0


def cleanup_files():
    # Never recurse into user documents, browser profiles, or the recycle bin.
    cutoff=time.time()-30*86400
    for folder,pattern in [(BASE/'reports','hardware-*.json'),(BASE,'events.old'),
                           (HOME/'.cache/thumbnails/normal','*.png'),(HOME/'.cache/thumbnails/large','*.png')]:
        if folder.resolve()!=folder or not folder.is_dir():
            continue
        for path in folder.glob(pattern):
            try:
                st=path.lstat()
                if stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1 and st.st_mtime<cutoff:
                    yield path,(st.st_dev,st.st_ino,st.st_mtime_ns,st.st_size)
            except FileNotFoundError:
                continue


def cleanup():
    files=dict(cleanup_files())
    size=sum(meta[-1] for meta in files.values())
    rows=[f'{len(files)} files / {size/1048576:.2f} MiB', 'Only items older than 30 days:',
          'Thumbnails, hardware reports, old log','No downloads or personal documents.']
    if prompt('Disk Cleanup',rows,'Review' if files else '')!='s' or not files:
        return
    if prompt('Permanent removal',rows+['This cannot be undone.'],'Delete')!='s':
        return
    count=0
    for path,meta in cleanup_files():
        if files.get(path)!=meta:
            continue
        # Pin the parent directory and verify identity after confirmation.
        fd=os.open(path.parent,os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.stat(path.name,dir_fd=fd,follow_symlinks=False)
            if (st.st_dev,st.st_ino,st.st_mtime_ns,st.st_size)==meta:
                os.unlink(path.name,dir_fd=fd)
                count+=1
        finally:
            os.close(fd)
    event(f'Disk Cleanup removed {count} files')
    prompt('Disk Cleanup',[f'Removed {count} files.'])


def storage_seat(title):
    import socket
    if os.getuid()!=1000:
        return
    trim=title=='Disk Optimisation'
    rows=(manager.report('Storage')[:3]+['TRIM unused blocks on system volume.','Unsupported devices are left alone.'] if trim else
          ['Reapply the shipped firewall policy.', 'Drops unsolicited inbound traffic.', 'Replaces temporary local rule changes.'])
    with socket.socket(fileno=3) as channel:
        page=0
        policy=manager.read(Path('/etc/firewall.nft')).splitlines() if not trim else []
        while True:
            body=rows if not page else ['Configured policy / not live rules']+policy[(page-1)*4:page*4]
            key=prompt(title,body,'Run TRIM' if trim else 'Reapply')
            if key=='g' and not trim:
                options=['Application permissions','Block outgoing IP destination','Remove destination block']
                pos=0
                while True:
                    choice=prompt('Firewall controls',[('> ' if i==pos else '  ')+s for i,s in enumerate(options)]+['Rules reset at reboot or reapply.'],'Select')
                    if choice not in ('<','>'):
                        break
                    pos=(pos+(1 if choice=='>' else -1))%3
                if choice=='s':
                    choice=str(pos+1)
                if choice in ('1','s'):
                    subprocess.run(['/bin/app-permissions','brave','--gui'],close_fds=True)
                elif choice in ('2','3'):
                    import ipaddress
                    value=entry('Destination','IPv4 or IPv6 address','This affects all applications.')
                    if not value:
                        continue
                    try:
                        address=ipaddress.ip_address(value)
                    except ValueError:
                        prompt('Destination',['Invalid IP address.'])
                        continue
                    if prompt('Destination',[str(address),'All users until reboot or reapply.'],'Block' if choice=='2' else 'Unblock')=='s':
                        channel.sendall((b'\0X' if choice=='2' else b'\0x')+address.packed)
                        success=channel.recv(1)==b'\0'
                        prompt('Destination',['Rule changed.' if success else 'Rule not changed.'])
                continue
            if key=='g' and trim:
                flag=BASE/'weekly-trim'
                if prompt('Weekly TRIM',['Run on owner desktop after seven days.'],'Disable' if flag.exists() else 'Enable')=='s':
                    toggle(flag)
                    if flag.exists():
                        flag.write_text(str(int(time.time())))
                continue
            if key=='s':
                break
            if not key:
                return
            if key in ('<','>'):
                page=(page+(1 if key=='>' else -1))%(1+(len(policy)+3)//4)
        if prompt(title,rows,'Confirm')!='s':
            return
        channel.sendall(b'\0O' if trim else b'\0N')
        ok=channel.recv(1)==b'\0'
        status='Completed' if ok else 'Unsupported or failed'
        event(title+': '+status)
        prompt(title,[status])


def clock():
    from datetime import datetime,timedelta
    from zoneinfo import ZoneInfo
    cities=['UTC','Europe/London','America/New_York','Asia/Tokyo','Australia/Sydney']
    index=0
    while True:
        city=cities[index]
        now=datetime.now()
        alarm=manager.read(BASE/'alarm')
        key=prompt('Clock',[now.strftime('Local  %a %d %b  %H:%M'),city,
                   datetime.now(ZoneInfo(city)).strftime('%a %d %b  %H:%M'),
                   'Alarm: '+(alarm or 'Off'),'Prev / Next changes city.'],'Set alarm')
        if not key:
            return
        if key in ('<','>'):
            index=(index+(1 if key=='>' else -1))%len(cities)
        if key=='s':
            value=entry('Alarm','Local time HH:MM','Leave blank to cancel')
            if value is None:
                continue
            BASE.mkdir(parents=True,exist_ok=True)
            if not value:
                (BASE/'alarm').unlink(missing_ok=True)
                continue
            try:
                h,m=map(int,value.split(':'))
                target=now.replace(hour=h,minute=m,second=0,microsecond=0)
            except ValueError:
                prompt('Alarm',['Use 24-hour time, e.g. 08:30.'])
                continue
            if target<=now:
                target+=timedelta(days=1)
            (BASE/'alarm').write_text(target.strftime('%Y-%m-%d %H:%M'))


def entry(title,line,hint):
    result=subprocess.run(['/bin/desk','--prompt','system-review',title,line,hint],capture_output=True,text=True)
    return None if result.returncode else result.stdout.strip()


def control_panel():
    panels=['System Manager','Device Manager','Driver Manager','Disk Management','Disk Cleanup','Startup Apps Manager','Services Manager','Task Scheduler','Event Viewer','Clock','Printer Manager','Font Manager']
    index=0
    while True:
        key=prompt('Control Panel',[('> ' if i==index else '  ')+panels[i] for i in range(index//4*4,min(len(panels),index//4*4+4))],'Open')
        if not key:
            return
        if key in '1234':
            index=min(len(panels)-1,index//4*4+int(key)-1)
        if key=='s':
            if not index:
                subprocess.run(['/bin/system-manager','--gui'])
            else:
                gui(panels[index])
        elif key in ('<','>'):
            index=(index+(1 if key=='>' else -1))%len(panels)


def driver_rows():
    rows=manager.report('Drivers')
    for bus in ('pci','usb'):
        for device in sorted(Path('/sys/bus',bus,'devices').glob('*')):
            driver=device/'driver'
            rows.append(f'{device.name}: {driver.resolve().name if driver.is_symlink() else "no binding"}')
    return rows


def pdf_reader():
    # fd 3 was opened by Atlas; keep one snapshot across page changes.
    with os.fdopen(3,'rb') as stream:
        data=stream.read(64*1024**2+1)
    if len(data)>64*1024**2:
        raise ValueError('PDF too large')
    with tempfile.TemporaryDirectory() as tmp:
        page=1
        while True:
            target=Path(tmp)/'page.png'
            target.unlink(missing_ok=True)
            result=subprocess.run(['/usr/bin/pdftoppm','-f',str(page),'-l',str(page),'-singlefile','-scale-to','2200','-png','-',str(target.with_suffix(''))],input=data,stderr=subprocess.DEVNULL,timeout=25)
            if result.returncode or not target.exists():
                if page==1:
                    raise ValueError('Cannot render PDF')
                prompt('PDF Reader',['No further readable pages.'])
                page-=1
                continue
            result=subprocess.run(['/bin/desk','--prompt','pdf',str(page),'',str(target)],capture_output=True,text=True)
            if result.returncode or result.stdout.strip() not in ('<','>'):
                return
            page=max(1,page+(1 if result.stdout.strip()=='>' else -1))


def task_snapshot():
    def sample():
        ticks=list(map(int,manager.read(Path('/proc/stat')).splitlines()[0].split()[1:9]))
        return sum(ticks),sum(ticks[3:5]),processes(with_ticks=True)
    start,idle,before=sample()
    time.sleep(.2)
    end,rest,tasks=sample()
    elapsed=max(1,end-start)
    cpu=max(0,min(100,round(100*(1-(rest-idle)/elapsed))))
    previous={(p[0],p[4]):p[5] for p in before}
    usage={p[0]:max(0,min(100,100*(p[5]-previous.get((p[0],p[4]),p[5]))/elapsed)) for p in tasks}
    memory={line.split(':')[0]:int(line.split()[1]) for line in manager.read(Path('/proc/meminfo')).splitlines()}
    total=memory['MemTotal']
    free=memory['MemAvailable']
    return tasks,usage,cpu,round(100*(total-free)/total),total,free


def task_manager():
    page=0
    selected=None
    sort='m'
    performance=False
    states={'S':'Sleeping','R':'Running','D':'Waiting','T':'Stopped','Z':'Zombie','I':'Idle'}
    while True:
        tasks,usage,cpu,mem,total,free=task_snapshot()
        if not tasks:
            return
        tasks.sort(key={'m':lambda p:-p[3],'c':lambda p:-usage[p[0]],'d':lambda p:p[0],'n':lambda p:p[1].lower()}[sort])
        pages=(len(tasks)+5)//6
        page=min(page,pages-1)
        visible=tasks[page*6:page*6+6]
        slot=next((i for i,p in enumerate(visible) if (p[0],p[4])==selected),-1)
        row=visible[slot] if slot>=0 else None
        allowed=bool(row and row[0] not in (1,os.getpid(),os.getppid()))
        if performance:
            rows=[f'Logical processors: {os.cpu_count()}',f'Load average: {os.getloadavg()[0]:.2f}',
                  f'Visible processes: {len(tasks)}',f'Total: {total/1048576:.2f} GiB',
                  f'In use: {(total-free)/1048576:.2f} GiB',f'Available: {free/1048576:.2f} GiB']
        else:
            rows=[f'{p[1]}\t{p[0]}\t{states.get(p[2],p[2])}\t{usage[p[0]]:.1f}%\t{p[3]} MB\t{p[4]}' for p in visible]
        header=f'{cpu} {mem} {len(tasks)} {page+1} {pages} {int(performance)} {slot} {int(allowed)} {sort}'
        key=prompt('Task Manager',rows,header)
        if not key:
            return
        if key=='b':
            gui('Startup Apps Manager')
        elif key in ('p','a'):
            performance=key=='a'
        elif performance:
            continue
        elif key in ('<','>'):
            page=max(0,min(pages-1,page+(1 if key=='>' else -1)))
            selected=None
        elif key in 'ncmd':
            sort=key
            page=0
            selected=None
        elif key in '123456' and int(key)<=len(visible):
            item=visible[int(key)-1]
            selected=(item[0],item[4])
        elif key=='s' and allowed:
            if prompt('End task',[f'{row[1]} / PID {row[0]}','Unsaved work may be lost.'],'Confirm')=='s':
                try:
                    terminate(row)
                    event('Termination requested')
                except (OSError,ValueError):
                    prompt('Unavailable',['Process changed or access denied.'])
                selected=None





def job_lock_snapshot(index, locks=Path('/proc/locks'), proc=Path('/proc')):
    """Observe cooperating job locks without acquiring one or delaying a job.

    This is a momentary advisory-lock observation, not process health. Lock
    tables may be inaccessible or filtered by the caller's PID namespace.
    """
    if not isinstance(index,int) or not 0<=index<len(JOBS):
        return 'Unknown'
    fd=None
    try:
        fd=os.open(BASE/f'job-{index}.lock',os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
        file=os.fstat(fd)
        if not stat.S_ISREG(file.st_mode):
            return 'Unknown'
        target=(os.major(file.st_dev),os.minor(file.st_dev),file.st_ino)
        uncertain=False
        for line in locks.read_text().splitlines():
            fields=line.split()
            # Waiting entries are not held locks. Ignore other lock types.
            if len(fields)>1 and fields[1]=='->':
                continue
            if len(fields)>1 and fields[1]=='FLOCK':
                if len(fields)<8:
                    return 'Unknown'
                try:
                    major,minor,inode=fields[5].split(':')
                    device=(int(major,16),int(minor,16),int(inode))
                except ValueError:
                    return 'Unknown'
                if device==target:
                    return 'Held'
                # Overlayfs may report the upper filesystem's device in
                # /proc/locks while stat() reports the overlay's device. Resolve
                # candidate owners' descriptors without taking a lock ourselves.
                if device[2]==target[2]:
                    pid=fields[4]
                    if not pid.isascii() or not pid.isdecimal() or int(pid)==0:
                        uncertain=True
                        continue
                    try:
                        with os.scandir(proc/pid/'fd') as descriptors:
                            for descriptor in descriptors:
                                try:
                                    opened=descriptor.stat(follow_symlinks=True)
                                except OSError:
                                    uncertain=True
                                    continue
                                if (opened.st_dev,opened.st_ino)==(file.st_dev,file.st_ino):
                                    return 'Held'
                    except OSError:
                        uncertain=True
        return 'Unknown' if uncertain else 'Not observed'
    except FileNotFoundError:
        # A missing lock table cannot establish even an approximate status.
        if fd is not None:
            return 'Unknown'
        return 'Not observed'
    except (OSError,UnicodeError):
        return 'Unknown'
    finally:
        if fd is not None:
            os.close(fd)


def service_details(index):
    """Show session configuration and a snapshot of the cooperative lock."""
    if not 0 <= index < len(JOBS):
        return
    requires=('Requires writable home directory.',
              'Requires Shield and definitions.',
              'Requires accessible home and system.')
    while True:
        slot=5 if index==2 else index
        interval=manager.read(BASE/f'interval{slot}')
        paused=(BASE/f'pause{slot}').exists()
        schedule=(interval+' min' if valid_interval(interval) else 'Off')
        mode=('Auto paused' if valid_interval(interval) else 'Manual / auto paused') if paused else ('Automatic' if valid_interval(interval) else 'Manual only')
        key=prompt('Service details',[JOBS[index],
               'Schedule: '+schedule+' / '+mode,
               requires[index],
               'Job lock: '+job_lock_snapshot(index)+' / snapshot',
               'Last: '+last_job_return(index)])
        if not key:
            return index
        if key in ('<','>'):
            index=(index+(1 if key=='>' else -1))%len(JOBS)


def usb_interface_state(device,root):
    """Selected USB interface authorization is a snapshot, not physical power."""
    kind=device.get('class','').removeprefix('0x')
    if device.get('bus')!='USB' or kind not in ('01','07','0e'):
        return None
    address=device.get('address','')
    if len(address)>40 or not re.fullmatch(r'[0-9]+-[0-9]+(?:\.[0-9]+)*:[0-9]+\.[0-9]+',address):
        return None
    node=root/'sys/bus/usb/devices'/address
    try:
        info=node.stat()
        identity=(info.st_dev,info.st_ino)
        inode=info.st_ino
        if identity!=device.get('_identity'):
            return None
        klass=manager.read(node/'bInterfaceClass')
        authorized=manager.read(node/'authorized')
        info=node.stat()
        if not 0<inode<2**64 or (info.st_dev,info.st_ino)!=identity:
            return None
    except OSError:
        return None
    if klass!=kind or authorized not in ('0','1'):
        return None
    return inode,int(authorized)


def change_usb_interface(channel,device,root,state):
    """Ask the owner gate to set a confirmed interface state, then read back."""
    inode,authorized=state
    target=1-authorized
    action='Allow' if target else 'Block'
    kind=device['class'].removeprefix('0x')
    if kind not in ('01','07','0e'):
        return
    label={'01':'audio','07':'printer','0e':'video'}[kind]
    opcode={'01':'j','07':'l','0e':'k'}[kind]
    if prompt('Confirm change',[device['address'],
              'Allow or block this '+label+' interface.',
              'The '+label+' device may disconnect.',
              'Allowing may require driver rescan.'],action)!='s':
        return
    packet=(bytes((0,ord(opcode),target))+inode.to_bytes(8,'big')+
            device['address'].encode('ascii')+b'\0')
    try:
        channel.sendall(packet)
        result=channel.recv(1)
    except (OSError,UnicodeError):
        result=b''
    if result!=b'\0' or usb_interface_state(device,root)!=(inode,target):
        prompt('Unavailable',['Change not verified. Refresh device list.',
               'Reconnect the device if necessary.'])


def device_properties(root=Path('/'),channel=None):
    """Per-device properties; owner-only USB audio/video/printer authorization is optional."""
    index = 0
    selected = None
    while True:
        devices = manager.device_inventory(root)
        if not devices:
            selected = None
            if not prompt('Device properties', ['No PCI devices or USB interfaces found.',
                          'Refresh or reconnect external devices.', 'Availability is not a hardware test.']):
                return
            continue
        if selected is not None:
            index = next((i for i, item in enumerate(devices)
                          if (item['bus'], item['address']) == selected), index)
        index = min(index, len(devices)-1)
        device = devices[index]
        selected = (device['bus'], device['address'])
        binding = device.get('binding', 'bound' if device['driver'] else 'unbound')
        driver_label = device['driver'] if binding == 'bound' else ('Unknown' if binding == 'unknown' else 'No visible binding')
        status = {'bound':'Bound / not tested', 'unbound':'Unbound / review'}.get(binding, 'Unknown / refresh')
        power = usb_interface_state(device,root) if channel is not None else None
        rows = [f"{index+1}/{len(devices)}  {device['bus']} / {device['address']}",
                'Class: '+device['class']+' / '+manager.device_class(device),
                device['bus']+' vendor:device '+device['ids'],
                'Driver: '+driver_label,
                'Binding: '+status,
                ('USB '+{'01':'audio','07':'printer','0e':'video'}[device['class'].removeprefix('0x')]+': '+('Allowed' if power[1] else 'Blocked') if power else 'Power: Read-only / unsupported')]
        if device.get('description'):
            rows.insert(2, 'Name: '+device['description'][:34])
        key = prompt('Device properties', rows, '@Troubleshoot' if power else 'Troubleshoot')
        if not key:
            return
        if key in ('<','>'):
            index = (index+(1 if key=='>' else -1)) % len(devices)
            selected = (devices[index]['bus'], devices[index]['address'])
        elif key == 'g' and power is not None:
            change_usb_interface(channel,device,root,power)
        elif key == 's':
            prompt('Troubleshooting', [device['bus']+' / '+device['address'],
                   *manager.device_advice(device)])


def radio_controls(channel,root=Path('/sys/class/rfkill')):
    index=0
    selected=None
    while True:
        devices=[]
        for node in sorted(root.glob('rfkill[0-9]*')):
            kind=manager.read(node/'type')
            if kind in ('wlan','bluetooth') and node.name[6:].isdecimal():
                devices.append((node,kind))
        if not devices:
            selected=None
            if not prompt('Device power',['No Wi-Fi or Bluetooth radios found.',
                          'Check firmware settings and USB adapters.', 'See Driver Manager for missing bindings.']):
                return
            continue
        if selected is not None:
            index=next((i for i,(node,kind) in enumerate(devices)
                        if (node.name,kind)==selected), index)
        index%=len(devices)
        node,kind=devices[index]
        selected=(node.name,kind)
        try:
            inode=node.stat().st_ino
        except OSError:
            inode=0
        current_kind=manager.read(node/'type')
        raw=manager.read(node/'name') or node.name
        # sysfs labels are device-provided; keep them to one printable row.
        name=''.join(c if ' '<=c<='~' else '?' for c in raw)[:30] or node.name
        soft,hard=(manager.read(node/key) for key in ('soft','hard'))
        try:
            same=inode and node.stat().st_ino==inode
        except OSError:
            same=False
        available=(current_kind==kind and same and soft in ('0','1') and
                   hard=='0' and 0<inode<2**64)
        state=('Disabled' if soft=='1' else 'Enabled') if available else 'Hardware blocked' if hard=='1' else 'Unavailable'
        hint='Check physical switch or airplane key.' if hard=='1' else 'Refresh or reconnect the adapter.' if not available else 'Enable to reconnect.' if soft=='1' else 'Use Quick Settings to connect.'
        driver=node/'device/driver'
        try:
            raw=driver.resolve(strict=True).name if driver.is_symlink() else ''
        except (OSError,RuntimeError):
            raw=''
        binding=''.join(c if c.isascii() and (c.isalnum() or c in '_-.') else '?' for c in raw)[:30] or 'See Driver Manager'
        rows=[f'{index+1}/{len(devices)}  {kind} / {node.name}',name,'Power: '+state,
              'Driver: '+binding,hint]
        action='Enable' if soft=='1' else 'Disable'
        key=prompt('Device power',rows,action if available else '')
        if not key:
            return
        if key in ('<','>'):
            index=(index+(1 if key=='>' else -1))%len(devices)
            selected=(devices[index][0].name,devices[index][1])
        if key=='s' and available and prompt('Confirm change',[name,node.name,'Connections may be interrupted.'],action)=='s':
            target=int(soft=='0')
            number=int(node.name[6:])
            if number>0xffffffff:
                prompt('Unavailable',['Invalid radio index. Refresh device list.'])
                continue
            packet=(bytes((0,ord('K'),1 if kind=='wlan' else 2,target))+
                    number.to_bytes(4,'big')+inode.to_bytes(8,'big'))
            try:
                channel.sendall(packet)
                result=channel.recv(1)
            except OSError:
                result=b''
            try:
                same=node.stat().st_ino==inode
                observed=(manager.read(node/'type'),manager.read(node/'soft'),manager.read(node/'hard'))
                same=bool(same and node.stat().st_ino==inode)
            except OSError:
                same=False
                observed=()
            if result!=b'\0' or not same or observed!=(kind,str(target),'0'):
                prompt('Unavailable',['Change not verified. Refresh device list.', 'Check the hardware switch and driver.'])


def gui(title,channel=None):
    if title=='Task Manager':
        return task_manager()
    if title in ('Disk Cleanup','Clock','Control Panel','PDF Reader'):
        try:
            {'Disk Cleanup':cleanup,'Clock':clock,'Control Panel':control_panel,'PDF Reader':pdf_reader}[title]()
        except (OSError,ValueError,subprocess.SubprocessError,KeyError):
            prompt(title,['Could not complete this action.'])
        return
    if title=='Disk Optimisation':
        prompt(title,['Requires installed owner session.'])
        return
    if title=='Font Manager':
        try:
            fonts()
        except (ValueError,OSError):
            prompt(title,['Check file type, duplicate name or access.'])
        return
    if title=='Calendar':
        agenda()
        return
    if title=='VPN Manager':
        prompt(title,['Requires installed owner session.'])
        return
    if title=='Printer Manager':
        try:
            printer()
        except (OSError,ValueError,http.client.HTTPException):
            prompt('Printer Manager',['Check hostname, certificate and PDF.'])
        return
    index=0
    query=''
    status=''
    while True:
        action=''
        step=1
        if title in ('Startup Apps Manager','Task Scheduler','Services Manager'):
            scheduling=title=='Task Scheduler'
            names=START if title=='Startup Apps Manager' else JOBS
            index%=len(names)
            rows=[]
            for i,name in enumerate(names):
                slot=5 if names is JOBS and i==2 else i
                interval=manager.read(BASE/f'interval{slot}')
                if names is START and i>=5:
                    enabled=(BASE/f'open{i}').exists()
                    rows.append(('> ' if i==index else '  ')+name+(': At login' if enabled else ': Off'))
                    continue
                state=('Paused' if (BASE/f'pause{slot}').exists() else 'Allowed')
                if i<2 or names is JOBS:
                    cadence=interval+' min' if valid_interval(interval) else 'Off'
                    state=cadence if scheduling else state+' / '+cadence
                rows.append(('> ' if i==index else '  ')+name+': '+state)
            rows=rows[index//5*5:index//5*5+5]
            action='Cycle interval' if scheduling else 'Pause / allow'
        elif title in ('Camera','Sound Recorder'):
            index%=4
            choices=('One photo','10 seconds','30 seconds','60 seconds') if title=='Camera' else ('15 seconds','30 seconds','60 seconds','5 minutes')
            rows=[choices[index]+' / Prev or Next to change',
                  'Saved in Pictures' if title=='Camera' else 'Saved in Music','Live studio opens the input device.',status]
            action='Start'
        else:
            step=4
            if title=='Resource Monitor':
                rows=manager.hardware(Path('/'))
                for p in Path('/sys/class/net').glob('*'):
                    if p.name!='lo':
                        rx=manager.read(p/'statistics/rx_bytes')
                        tx=manager.read(p/'statistics/tx_bytes')
                        if rx.isdigit() and tx.isdigit():
                            rows.append(f'{p.name}: RX {int(rx)//1024} TX {int(tx)//1024} KiB')
            elif title=='Event Viewer':
                rows=event_rows(query)
            elif title=='Help and Support':
                rows=['Ctrl+Space: search Start','6: Atlas files / 1: Terminal','7: Settings / 2: Quill Notes','Ctrl+K: Clips / Ctrl+R: Record','Search Screenshot Tool to save a BMP','Search Gmail for mail in Brave','Task Manager: click a row to select','Scheduler: 1h, 6h, daily, off','Jobs run during installed sessions.','Startup pauses existing opt-ins only.','Reports: ~/.local/share/system-tools','Backups: Settings then U','System Manager: 3 then V']
            elif title=='Firewall Manager':
                rows=['Startup check: '+('ready' if Path('/run/firewall-ready').is_file() else 'unknown'),
                      'Configured policy / not live rules']+manager.read(Path('/etc/firewall.nft')).splitlines()
            elif title=='Device Manager':
                rows=['d: device properties']+(['a: radio power / owner session'] if channel is not None else ['Radio power: owner session only'])+[f'{k}: {v}' for k,v in manager.diagnostics().items()]+manager.report('Drivers')
            elif title=='Disk Management':
                rows=manager.report('Storage')
            elif title=='Driver Manager':
                rows=driver_rows()
            else:
                return
            if title in ('Device Manager','Disk Management','Driver Manager','Event Viewer'):
                action='Export report'
                report=rows
            index=min(index,((len(rows)-1)//step)*step)
            rows=[f'Page {index//step+1} / {(len(rows)+step-1)//step}']+rows[index:index+step]
        if channel is not None:
            action='@'+action
        key=prompt(title,rows,action)
        action=action.lstrip('@')
        if not key:
            return
        if title in ('Startup Apps Manager','Task Scheduler','Services Manager') and key in '12345':
            index=min(len(names)-1,index//5*5+int(key)-1)
        if key in ('<','>'):
            index=max(0,index+(step if key=='>' else -step))
        if key=='d' and title in ('Device Manager','Services Manager'):
            if title=='Device Manager':
                if channel is None:
                    device_properties()
                else:
                    device_properties(channel=channel)
            else:
                index=service_details(index)
            continue
        if key=='a' and channel is not None:
            if title=='Device Manager':
                radio_controls(channel)
            elif title=='Services Manager':
                active=Path('/etc/bypasser-clock').exists()
                if prompt('Time synchronisation',['Network clock service','Enabled' if active else 'Off','Changes apply on the next worker check.'],'Disable' if active else 'Enable')=='s':
                    channel.sendall(bytes((0,ord('T'),int(not active))))
                    if channel.recv(1)!=b'\0':
                        prompt('Unavailable',['Clock service change failed.'])
            continue
        if key=='g':
            try:
                if title=='Event Viewer':
                    value=entry('Search events','Match any part of an event','Leave empty to clear the filter')
                    if value is not None:
                        query=value
                        index=0
                elif title=='Task Scheduler':
                    value=entry('Repeat interval',JOBS[index],'Minutes: 5 to 10080, or 0 to disable')
                    if value is not None:
                        if value!='0' and not valid_interval(value):
                            raise ValueError('Invalid schedule')
                        BASE.mkdir(parents=True,exist_ok=True)
                        (BASE/f'interval{5 if index==2 else index}').write_text('' if value=='0' else value)
                        event('Custom interval: '+JOBS[index])
                elif title=='Services Manager':
                    if prompt('Run once',[JOBS[index],'Does not change the schedule.'],'Run')=='s':
                        BASE.mkdir(parents=True,exist_ok=True)
                        result=scheduled(index)
                        event(result or JOBS[index]+' completed')
                        prompt('Run once',[result or 'Completed'])
                elif title in ('Camera','Sound Recorder'):
                    import studio
                    saved=studio.record(HOME,title=='Camera')
                    if saved:
                        status='Saved '+saved.name
                        event(title+' recording saved')
                        if prompt('Recording saved',[saved.name],'Play')=='s':
                            if title=='Sound Recorder':
                                with saved.open('rb') as media:
                                    subprocess.run(['/usr/bin/ffmpeg','-nostdin','-loglevel','error','-i','pipe:0','-f','alsa','default'],stdin=media,check=True)
                            else:
                                subprocess.run(['/usr/bin/vlc','--ignore-config','-I','dummy','--vout=fb','--no-fb-tty','--play-and-exit','--',str(saved)],check=True)
                elif title=='Disk Management':
                    size=entry('New ext4 image','Size in MiB (32 to 2048)','Creates a new file, not a partition.')
                    if size and size.isdecimal() and 32<=int(size)<=2048:
                        folder=HOME/'Documents'
                        folder.mkdir(exist_ok=True)
                        with tempfile.NamedTemporaryFile(dir=folder,prefix='Disk-',suffix='.img',delete=False) as image:
                            try:
                                image.truncate(int(size)*1048576)
                                fd=image.fileno()
                                subprocess.run(['/usr/sbin/mke2fs','-q','-t','ext4','-F',f'/proc/self/fd/{fd}'],pass_fds=(fd,),check=True,timeout=60)
                            except (OSError,subprocess.SubprocessError):
                                Path(image.name).unlink(missing_ok=True)
                                raise
                        prompt('Disk image',['Saved in Documents',Path(image.name).name])
                    elif size:
                        raise ValueError('Invalid size')
                elif title=='Device Manager':
                    subprocess.run(['/bin/app-permissions','brave','--gui'])
                elif title=='Driver Manager':
                    if prompt('Built-in drivers',['Drivers ship with the Linux kernel.','Check for a signed system update.'],'Updates')=='s':
                        subprocess.run(['/bin/bypass-update','gui'])
            except (OSError,ValueError,subprocess.SubprocessError):
                prompt('Unavailable',['Action failed. Check settings or device.'])
            continue
        if key!='s' or not action:
            continue
        try:
            if action=='Export report':
                folder=HOME/'Documents'
                folder.mkdir(exist_ok=True)
                with tempfile.NamedTemporaryFile(mode='w',dir=folder,prefix=title+'-',suffix='.txt',delete=False) as output:
                    output.write('\n'.join(report)+'\n')
                prompt(title,['Saved in Documents',Path(output.name).name])
            elif title in ('Camera','Sound Recorder'):
                status='Saved '+capture(title=='Camera',index)
                event(title+' capture saved')
            elif title=='Task Scheduler':
                path=BASE/f'interval{5 if index==2 else index}'
                values=['','60','360','1440']
                current=manager.read(path)
                BASE.mkdir(parents=True,exist_ok=True)
                path.write_text(values[(values.index(current)+1)%4] if current in values else '')
                event('Schedule changed')
            elif title=='Startup Apps Manager' and index>=5:
                toggle(BASE/f'open{index}')
                event('Desktop startup changed')
            else:
                toggle(BASE/f'pause{5 if title=="Services Manager" and index==2 else index}')
                event('Session policy changed')
        except (OSError,ValueError,subprocess.SubprocessError):
            prompt('Unavailable',['Action failed. Check device or access.'])


if __name__=='__main__':
    if not os.getuid() or len(sys.argv)!=2:
        raise SystemExit(1)
    os.umask(0o077)
    if sys.argv[1] in ('--device-seat','--services-seat') and os.getuid()==1000:
        import socket
        with socket.socket(fileno=3) as channel:
            gui('Device Manager' if sys.argv[1]=='--device-seat' else 'Services Manager',channel)
    elif sys.argv[1]=='--vpn-seat':
        vpn_seat()
    elif sys.argv[1] in ('--trim-seat','--firewall-seat'):
        storage_seat('Disk Optimisation' if sys.argv[1]=='--trim-seat' else 'Firewall Manager')
    elif sys.argv[1]=='--worker':
        worker()
    else:
        gui(sys.argv[1])
