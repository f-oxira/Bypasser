"""Isolated graphical sessions. Only the selected display owns console input."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import threading

APPS=('brave','discord','gmail','notion','prism','remote')
DISPLAY_HELPER='/bin/discord-display'


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


class Session:
    def __init__(self,app,size):
        number=12+APPS.index(app)
        self.tmp=tempfile.TemporaryDirectory(prefix='graphical.')
        auth=Path(self.tmp.name)/'auth'
        self.env=dict(os.environ,DISPLAY=f':{number}',XAUTHORITY=str(auth),XDG_RUNTIME_DIR=self.tmp.name,
                      XDG_SESSION_TYPE='x11',GDK_BACKEND='x11',BYPASSER_AUDIO_APP=app,BYPASSER_SWITCH='1')
        self.server=self.client=None
        try:
            auth.touch(mode=0o600)
            cookie=subprocess.check_output(['mcookie'],text=True).strip()
            subprocess.run(['xauth','add',f':{number}','.',cookie],env=self.env,check=True)
            self.server=subprocess.Popen(['Xvfb',f':{number}','-screen','0',size,'-nolisten','tcp','-auth',str(auth),'-noreset'],env=self.env,stdin=subprocess.DEVNULL)
            for _ in range(50):
                if self.server.poll() is not None:
                    raise OSError('Display exited')
                if Path(f'/tmp/.X11-unix/X{number}').is_socket():
                    break
                time.sleep(.1)
            else:
                raise TimeoutError('Display failed to start')
            self.client=subprocess.Popen(['/bin/app-permissions',app,'--launch'],env=self.env,stdin=subprocess.DEVNULL)
            # Reap exited clients so the framebuffer bridge sees ESRCH.
            threading.Thread(target=self.client.wait,daemon=True).start()
            self.env['BYPASSER_CLIENT_PID']=str(self.client.pid)
        except BaseException:
            self.close()
            raise

    def close(self):
        stop(self.client)
        stop(self.server)
        self.tmp.cleanup()

    def show(self,bridge):
        return subprocess.run([DISPLAY_HELPER],env=self.env,pass_fds=(3,) if bridge else ()).returncode


def choose(current,running):
    i=APPS.index(current)
    while True:
        rows=[('> ' if j==i else '  ')+name.title()+(' / running' if name in running else '') for j,name in enumerate(APPS)]
        result=subprocess.run(['/bin/desk','--prompt','manage','Tools: Switch apps','Switch' if APPS[i] in running else 'Launch','\n'.join(rows[i//5*5:i//5*5+5])],capture_output=True,text=True)
        key=result.stdout.strip()
        if result.returncode or not key:
            return current
        if key=='s':
            return APPS[i]
        if key in ('<','>'):
            i=(i+(1 if key=='>' else -1))%len(APPS)
        elif key in '12345' and i//5*5+int(key)<=len(APPS):
            i=i//5*5+int(key)-1


def main(first):
    if first not in APPS or not os.getuid():
        return 1
    os.umask(0o077)
    size=subprocess.check_output([DISPLAY_HELPER,'size'],text=True).strip()
    running={}
    current=first
    try:
        os.fstat(3)
        bridge=True
    except OSError:
        bridge=False
    try:
        while True:
            for name,session in list(running.items()):
                if session.client.poll() is not None or session.server.poll() is not None:
                    running.pop(name).close()
            if current not in running:
                try:
                    running[current]=Session(current,size)
                except (OSError,subprocess.SubprocessError):
                    if not running:
                        return 1
                    current=next(reversed(running))
            code=running[current].show(bridge and current==first)
            if code==42:
                current=choose(current,running)
                continue
            running.pop(current).close()
            if not running:
                return code
            current=next(reversed(running))
    finally:
        for session in running.values():
            session.close()


if __name__=='__main__':
    raise SystemExit(main(sys.argv[1]))
