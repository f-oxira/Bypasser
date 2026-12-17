"""Only for the isolated test overlay. Never initialise a missing profile on retry."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

if os.getpid()==1 or os.getuid()!=0 or not Path('/check-home.py').is_file():
    raise SystemExit('Expected the slot test guest')
os.setgroups([])
os.setgid(1000)
os.setuid(1000)
home=Path('/home/alex')
os.chdir(home)
os.environ.update(HOME=str(home), USER='alex')
step=int(sys.argv[1])
sequence='ABABA'
doc=home/'Documents/slot-check.txt'
app=home/'.local/share/bpm/calculator'
page=app/'share/index.html'
checksum=home/'.test-app-digest'
if step==0:
    doc.parent.mkdir()
    doc.touch(exist_ok=False)
    subprocess.run(['/bin/bpm','install','calculator','/usr/share/bpm/index.json'],check=True)
    checksum.write_text(hashlib.sha256(page.read_bytes()).hexdigest())
if (doc.read_text()!=sequence[:step] or not os.access(app/'bin/calculator',os.X_OK)
        or hashlib.sha256(page.read_bytes()).hexdigest()!=checksum.read_text()
        or not (home/'.local/share/applications/bpm-calculator.desktop').is_file()):
    raise SystemExit('Account data failed persistence check')
with doc.open('a') as stream:
    stream.write(sequence[step])
os.sync()
print('Verified home and application at step',step,flush=True)
