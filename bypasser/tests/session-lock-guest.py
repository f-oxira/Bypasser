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

# Exercise ALSA userspace through the emulated USB sound card as the regular
# desktop user. QEMU uses its null audio backend: no audible or physical claim.
import re
cards=Path('/proc/asound/cards').read_text()
match=re.search(r'^\s*(\d+) \[[^]]+\]:[^\n]*(?:USB|Audio)',cards,re.MULTILINE|re.IGNORECASE)
if not match:
    raise SystemExit('Emulated USB audio card not enumerated: '+cards)
card=match.group(1)
play=subprocess.run(['/usr/bin/ffmpeg','-nostdin','-loglevel','error','-f','s16le',
                     '-ar','48000','-ac','2','-i','pipe:0','-f','alsa','hw:'+card+',0'],
                    input=bytes(48000*2*2//2),capture_output=True,timeout=30)
if play.returncode:
    raise SystemExit('Emulated ALSA playback failed: '+play.stderr.decode(errors='replace'))
print('BYPASSER_EMULATED_USB_PLAYBACK_OK',flush=True)

# QEMU usb-audio is output-only. Exercise a separate emulated HDA duplex
# codec instead; its null backend is not a physical microphone or speaker.
hda=re.search(r'^\s*(\d+) \[[^]]+\]:[^\n]*HDA',cards,re.MULTILINE|re.IGNORECASE)
if not hda:
    raise SystemExit('Emulated HDA card not enumerated: '+cards)
duplex_card=hda.group(1)
with tempfile.TemporaryDirectory() as tmp:
    raw=Path(tmp)/'capture.raw'
    with raw.open('wb') as output:
        capture=subprocess.Popen(['/usr/bin/ffmpeg','-nostdin','-loglevel','error',
                                  '-f','alsa','-ar','48000','-ac','2',
                                  '-i','hw:'+duplex_card+',0','-t','3','-f','s16le','pipe:1'],
                                 stdout=output,stderr=subprocess.PIPE)
        try:
            # Wait for actual capture bytes, not merely process creation.
            import time
            deadline=time.monotonic()+15
            while raw.stat().st_size==0 and capture.poll() is None and time.monotonic()<deadline:
                time.sleep(.05)
            if not raw.stat().st_size or capture.poll() is not None:
                if capture.poll() is None:
                    capture.kill()
                _,error=capture.communicate()
                raise SystemExit('Emulated capture failed to start: '+error.decode(errors='replace'))
            duplex=subprocess.run(['/usr/bin/ffmpeg','-nostdin','-loglevel','error','-f','s16le',
                                   '-ar','48000','-ac','2','-i','pipe:0','-f','alsa','hw:'+duplex_card+',0'],
                                  input=bytes(48000*2*2//2),capture_output=True,timeout=30)
            if duplex.returncode or capture.poll() is not None:
                raise SystemExit('Emulated duplex streams did not overlap: '+duplex.stderr.decode(errors='replace'))
            _,error=capture.communicate(timeout=20)
            if capture.returncode or raw.stat().st_size<48000*2*2:
                raise SystemExit('Emulated capture failed: '+error.decode(errors='replace'))
        finally:
            if capture.poll() is None:
                capture.kill()
                capture.communicate()
print('BYPASSER_EMULATED_HDA_DUPLEX_OK',flush=True)

# Use the shipped per-app ALSA effect, not a direct hardware PCM, and observe
# the same advisory lock used by the mixer to identify an open stream. A null
# backend checks the data path, not audible volume or graphical app behaviour.
import fcntl
with tempfile.TemporaryDirectory() as tmp:
    gain=Path(tmp)/'app-gain'
    gain.write_bytes(bytes([60]))
    env=dict(os.environ, ALSA_CONFIG_PATH='/usr/share/bypasser/volume.conf',
             ALSA_CARD=duplex_card, BYPASSER_GAIN=str(gain))
    player=subprocess.Popen(['/usr/bin/ffmpeg','-nostdin','-loglevel','error','-re',
                             '-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
                             '-t','3','-f','alsa','default'],
                            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,env=env)
    try:
        with gain.open('r+b',buffering=0) as file:
            deadline=time.monotonic()+15
            active=False
            while player.poll() is None and time.monotonic()<deadline:
                try:
                    fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    fcntl.flock(file,fcntl.LOCK_UN)
                except BlockingIOError:
                    active=True
                    break
                time.sleep(.05)
            if not active:
                if player.poll() is None: player.kill()
                _,error=player.communicate()
                raise SystemExit('Mixer stream not observed: '+error.decode(errors='replace'))
            file.write(bytes([20]))
            _,error=player.communicate(timeout=20)
            if player.returncode:
                raise SystemExit('Mixer playback failed: '+error.decode(errors='replace'))
            try:
                fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit('Mixer stream lock remained after playback')
            fcntl.flock(file,fcntl.LOCK_UN)
    finally:
        if player.poll() is None:
            player.kill()
            player.communicate()
print('BYPASSER_EMULATED_MIXER_STREAM_OK',flush=True)

# Two separate ALSA effect instances share this guest's IPC namespace. Verify
# both per-app locks concurrently; this does not cover isolated app sandboxes.
with tempfile.TemporaryDirectory() as tmp:
    gains=[Path(tmp)/name for name in ('first','second')]
    players=[]
    files=[]
    try:
        for gain in gains:
            gain.write_bytes(bytes([50]))
            env=dict(os.environ, ALSA_CONFIG_PATH='/usr/share/bypasser/volume.conf',
                     ALSA_CARD=duplex_card, BYPASSER_GAIN=str(gain))
            players.append(subprocess.Popen(['/usr/bin/ffmpeg','-nostdin','-loglevel','error','-re',
                                            '-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
                                            '-t','6','-f','alsa','default'],
                                           stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,env=env))
            files.append(gain.open('rb'))
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            locked=[]
            for file in files:
                try:
                    fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    fcntl.flock(file,fcntl.LOCK_UN)
                    locked.append(False)
                except BlockingIOError:
                    locked.append(True)
            if all(locked) and all(p.poll() is None for p in players):
                break
            if any(p.poll() is not None for p in players):
                raise SystemExit('One mixer stream ended before overlap')
            time.sleep(.05)
        else:
            raise SystemExit('Two mixer streams not observed together')
        for player in players:
            _,error=player.communicate(timeout=20)
            if player.returncode:
                raise SystemExit('Concurrent mixer playback failed: '+error.decode(errors='replace'))
    finally:
        for player in players:
            if player.poll() is None:
                player.kill()
                player.communicate()
        for file in files:
            file.close()
print('BYPASSER_EMULATED_MIXER_CONCURRENT_OK',flush=True)

# Run the same effect through the real per-app device sandbox. This checks one
# sandbox only; isolated IPC namespaces may prevent simultaneous app playback.
import permissions
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    old_card=os.environ.get('ALSA_CARD')
    os.environ['ALSA_CARD']=duplex_card
    try:
        command=permissions.sandbox(home,'notion',
                  ['/usr/bin/ffmpeg','-nostdin','-loglevel','error','-f','lavfi',
                   '-i','anullsrc=r=48000:cl=stereo','-t','1','-f','alsa','default'],None)
        sandboxed=subprocess.run(command,capture_output=True,timeout=30)
    finally:
        if old_card is None: os.environ.pop('ALSA_CARD',None)
        else: os.environ['ALSA_CARD']=old_card
    if sandboxed.returncode:
        raise SystemExit('Sandboxed mixer playback failed: '+sandboxed.stderr.decode(errors='replace'))
print('BYPASSER_EMULATED_SANDBOX_AUDIO_OK',flush=True)

# Inspect actual guest PCI/USB sysfs as the unprivileged desktop user. This
# verifies observation only, not functioning hardware or successful binding.
rows=tools.manager.report('Drivers',Path('/'),Path('/tmp'))
if not any(row.startswith('PCI   /') for row in rows) or not any(row.startswith('USB   /') for row in rows):
    raise SystemExit('Driver report missing PCI or USB summary')
devices=tools.manager.device_inventory(Path('/'))
if not any(item['bus']=='USB' for item in devices):
    raise SystemExit('Emulated USB interface missing from inventory')
audio=[item for item in devices if item['bus']=='USB' and item['class']=='01']
if not audio or not any(tools.usb_interface_state(item,Path('/')) is not None for item in audio):
    raise SystemExit('USB audio interface snapshot not available to desktop')
print('BYPASSER_DRIVER_REPORT_OK',flush=True)

# Execute the documented account-level recovery CLI in an isolated temporary
# home. This is not a GRUB recovery-console or physical-device test.
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    (home/'.bypasser-desktop').write_text('fixture settings')
    (home/'document.txt').write_text('preserve document')
    env=dict(os.environ, HOME=tmp)
    def recover(*args):
        return subprocess.run([sys.executable,'-I','/session-test/recovery.py',*args],
                              check=True,env=env,text=True,capture_output=True,timeout=15).stdout.strip()
    saved=recover('backup')
    assert saved in recover('list').splitlines()
    recover('reset')
    assert not (home/'.bypasser-desktop').exists()
    recover('restore',saved)
    assert (home/'.bypasser-desktop').read_text()=='fixture settings'
    assert (home/'document.txt').read_text()=='preserve document'
print('BYPASSER_RECOVERY_CLI_OK',flush=True)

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
    if not tools.last_job_return(2).startswith('Returned '):
        raise SystemExit('Last return not recorded in guest')
subprocess.run(['/session-test/task-live-probe'],check=True,timeout=15)
print('BYPASSER_SESSION_LOCK_OK',flush=True)
