"""Stage the disk unlocker and its ELF dependencies, not the full desktop."""
from pathlib import Path
import re
import shutil
import subprocess
import sys

root, early = map(Path, sys.argv[1:])
app = '/usr/sbin/cryptsetup'
listing = subprocess.check_output(['ldd', app], text=True)
for path in [app, *re.findall(r'(/\S+) \(0x', listing)]:
    dest = early / path[1:]
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / path[1:], dest)
    dest.chmod(0o755)
