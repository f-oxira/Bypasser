"""Exercise studio with generated sources and a scripted console instead of hardware."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import studio

studio.FF=os.environ.get('FFMPEG',studio.FF)
original=subprocess.Popen
with tempfile.TemporaryDirectory() as tmp:
    for camera in (False,True):
        keys=iter(['p','p','p','s'])
        def fake(cmd,*args,**kw):
            if cmd[0]=='/bin/desk':
                cmd=[sys.executable,'-c',f'import time;time.sleep(.25);print({next(keys)!r})']
            return original(cmd,*args,**kw)
        generator='testsrc=size=640x360:rate=10' if camera else 'sine=frequency=440'
        source=['-re','-f','lavfi','-i',generator]+studio.source(camera)[4:]
        with patch.object(studio,'source',return_value=source),patch.object(subprocess,'Popen',side_effect=fake):
            result=studio.record(Path(tmp),camera)
        assert result and result.stat().st_size>100
        subprocess.run([studio.FF,'-loglevel','error','-i',str(result),'-f','null','-'],check=True)
print('Pause, resume, save and decode passed with generated video and audio.')
