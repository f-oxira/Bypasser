"""Exercise the current session-job lock code inside a disposable live VM."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

if not Path('/session-lock-test').is_file() or not Path('/live/linux').is_file():
    raise SystemExit('Missing disposable guest marker')
# Exercise a regular-user session, not a privileged daemon.
os.setgroups([])
os.setgid(1000)
os.setuid(1000)
os.environ['HOME']='/tmp'
sys.path.insert(0,'/session-test')
import tools

# Inspect actual guest PCI/USB sysfs as the unprivileged desktop user. This
# verifies observation only, not functioning hardware or successful binding.
rows=tools.manager.report('Drivers',Path('/'),Path('/tmp'))
if not any(row.startswith('PCI   /') for row in rows) or not any(row.startswith('USB   /') for row in rows):
    raise SystemExit('Driver report missing PCI or USB summary')
if not any(item['bus']=='USB' for item in tools.manager.device_inventory(Path('/'))):
    raise SystemExit('Emulated USB interface missing from inventory')
print('BYPASSER_DRIVER_REPORT_OK',flush=True)

with tempfile.TemporaryDirectory() as tmp:
    tools.BASE=Path(tmp)
    script=('import fcntl,sys; '
            'f=open(sys.argv[1],"w"); fcntl.flock(f,fcntl.LOCK_EX); '
            'print("ready",flush=True); sys.stdin.read(1)')
    with subprocess.Popen([sys.executable,'-c',script,str(tools.BASE/'job-2.lock')],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as job:
        if job.stdout.readline().strip()!='ready':
            raise SystemExit('Locking child did not start')
        if tools.job_lock_snapshot(2)!='Held':
            print('Lock path stat:',(tools.BASE/'job-2.lock').stat(),flush=True)
            print('Child fd stat:',Path(f'/proc/{job.pid}/fd/3').stat(),flush=True)
            print('Lock table:',Path('/proc/locks').read_text(),flush=True)
            raise SystemExit('Held lock not observed')
        if tools.scheduled(2)!='Already running.':
            raise SystemExit('Overlapping job was not rejected')
        job.stdin.write('x')
        job.stdin.flush()
        if job.wait(timeout=10):
            raise SystemExit('Locking child failed')
    if tools.job_lock_snapshot(2)!='Not observed':
        raise SystemExit('Released lock still observed')
    if tools.scheduled(2) is not None or not (tools.BASE/'storage.txt').is_file():
        raise SystemExit('Job did not run after lock release')
subprocess.run(['/session-test/task-live-probe'],check=True,timeout=15)
print('BYPASSER_SESSION_LOCK_OK',flush=True)
