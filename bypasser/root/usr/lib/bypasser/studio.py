"""Foreground camera and microphone. Only explicitly recorded frames are saved."""
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time
import wave

FF='/usr/bin/ffmpeg'


def source(camera):
    return (['-f','v4l2','-i','/dev/video0','-vf','fps=10,scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2','-c:v','mjpeg','-f','image2pipe'] if camera else
            ['-f','alsa','-i','default','-ac','1','-ar','16000','-f','s16le'])


def frames(buffer,camera):
    while buffer:
        if camera:
            end=buffer.find(b'\xff\xd9')
            if end<0:
                if len(buffer)>2**21:
                    raise ValueError('Invalid camera data')
                return
            size=end+2
        else:
            size=3200
            if len(buffer)<size:
                return
        yield bytes(buffer[:size])
        del buffer[:size]


def stop(proc):
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    if proc.stdout:
        proc.stdout.close()


def record(home,camera):
    folder=home/('Videos' if camera else 'Music')
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile(dir=folder) as data:
        frame=Path(tmp)/'frame'
        pending=Path(tmp)/'pending'
        capture=subprocess.Popen([FF,'-nostdin','-loglevel','error',*source(camera),'pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        panel=None
        state='Preview'
        count=0
        buffer=bytearray()
        last=time.monotonic()
        try:
            while True:
                if select.select([capture.stdout],[],[],.1)[0]:
                    chunk=os.read(capture.stdout.fileno(),65536)
                    if not chunk:
                        raise ValueError('Capture failed')
                    buffer.extend(chunk)
                    for block in frames(buffer,camera):
                        last=time.monotonic()
                        if state=='Recording':
                            data.write(block)
                            count+=1
                        pending.write_bytes(block)
                        pending.replace(frame)
                if time.monotonic()-last>10:
                    raise ValueError('No input')
                if panel is None and frame.exists():
                    panel=subprocess.Popen(['/bin/desk','--prompt','studio','Camera' if camera else 'Sound Recorder',state,str(frame)],stdout=subprocess.PIPE)
                if panel and panel.poll() is not None:
                    key=panel.stdout.read().strip()
                    stop(panel)
                    panel=None
                    if not key:
                        return None
                    if key==b's':
                        break
                    state='Paused' if state=='Recording' else 'Recording'
                if count>=6000 or data.tell()>=256*1024**2:
                    break
        finally:
            frame.unlink(missing_ok=True)
            if panel:
                try:
                    panel.wait(2)  # let desk restore the console on timeout or device removal
                except subprocess.TimeoutExpired:
                    pass
            stop(capture)
            stop(panel)
        if not count:
            return None
        data.seek(0)
        with tempfile.NamedTemporaryFile(dir=folder,prefix='Recording-',suffix='.mkv' if camera else '.wav',delete=False) as out:
            try:
                if camera:
                    subprocess.run([FF,'-nostdin','-loglevel','error','-f','mjpeg','-framerate','10','-i','pipe:0','-c:v','copy','-f','matroska','pipe:1'],stdin=data,stdout=out,check=True,timeout=60)
                else:
                    with wave.open(out,'wb') as wav:
                        wav.setparams((1,2,16000,0,'NONE','NONE'))
                        wav.writeframes(data.read())
            except (OSError,subprocess.SubprocessError,wave.Error):
                Path(out.name).unlink(missing_ok=True)
                raise
        return Path(out.name)
