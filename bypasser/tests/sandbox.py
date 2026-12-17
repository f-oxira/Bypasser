"""Run an offline disposable BPM app as an ordinary user, never as root."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'root/usr/lib/bypasser'))
from bpm import sandbox

if not os.getuid():
    raise SystemExit('Run without sudo')
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    app = base/'sample/bin/check'
    app.parent.mkdir(parents=True)
    app.write_text('''#!/bin/sh
set -eu
[ "$HOME" = /home/app ]
[ -z "${BYPASSER_SECRET:-}" ]
[ ! -e /dev/fb0 ]
[ ! -e /run/desktop-keys ]
[ ! -e /etc/shadow ]
[ ! -w "$0" ]
[ ! -e /tmp/host-marker ]
echo private > "$HOME/state"
readlink /proc/self/ns/net
''')
    app.chmod(0o700)
    os.environ.pop('DISPLAY', None)
    cmd = sandbox(base, ['sample'], app)
    env = dict(os.environ, BYPASSER_SECRET='test')
    net = subprocess.check_output(cmd, env=env, text=True).strip()
    assert net.startswith('net:[') and net != os.readlink('/proc/self/ns/net')
print('BPM read-only package, private home, environment and network isolation passed.')

from permissions import sandbox as client, policy
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    policy(home,'notion','network',False)
    cmd = client(home,'notion',['/bin/sh','-ec','test ! -e /etc/shadow; echo private > "$HOME/item"; readlink /proc/self/ns/net'],None)
    assert subprocess.check_output(cmd,text=True).strip()!=os.readlink('/proc/self/ns/net')
    assert (home/'.local/share/bypasser-clients/notion/item').read_text()=='private\n'
    cmd = client(home,'brave',['/bin/sh','-ec','test ! -e "$HOME/item"; echo file > "$HOME/Downloads/test"; readlink /proc/self/ns/net'],None)
    assert subprocess.check_output(cmd,text=True).strip()==os.readlink('/proc/self/ns/net')
    assert (home/'Downloads/brave/test').read_text()=='file\n'
print('Native client profile isolation and network/download permissions passed.')
