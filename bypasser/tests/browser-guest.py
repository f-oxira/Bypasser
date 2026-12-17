"""Networkless disposable guest only. Never run against a real user profile."""
import ctypes as c
import os
from http.server import BaseHTTPRequestHandler,HTTPServer
from threading import Thread
from pathlib import Path
import secrets
import subprocess
import sys
import time

if os.getuid()!=1000 or os.environ.get('HOME')!='/home/browser-test' or not Path('/probe-marker').is_file():
    raise SystemExit('Disposable test user required')

sys.path.insert(0, '/usr/lib/bypasser')
from permissions import sandbox


class Page(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.path=='/sample.txt':
            payload=b'Bypasser download fixture'
            content='text/plain'
        else:
            payload=(Path('/usr/share/bypasser/start.html').read_bytes()
                     .replace(b"script-src 'none'",b"script-src 'unsafe-inline'")
                     .replace(b"default-src 'none'",b"default-src 'none'; script-src 'unsafe-inline'")
                     .replace(b'</body>', b'<a id="file" href="/sample.txt" download="fixture.txt"></a><script>document.querySelector("#file").click()</script></body>'))
            content='text/html'
        self.send_response(200)
        self.send_header('Content-Type',content)
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def painted(app=False):
    lib=c.CDLL('libX11.so.6')
    lib.XOpenDisplay.restype=c.c_void_p
    display=c.c_void_p(lib.XOpenDisplay(None))
    if not display.value:
        return False
    lib.XDefaultRootWindow.restype=c.c_ulong
    window=c.c_ulong(lib.XDefaultRootWindow(display))
    lib.XGetImage.restype=c.c_void_p
    image=c.c_void_p(lib.XGetImage(display,window,0,0,1024,768,c.c_ulong(-1),2))
    try:
        if not image.value:
            return False
        colors=[lib.XGetPixel(image,x,y) for y in range(6,768,12) for x in range(6,1024,12)]
        if app:
            return colors.count(0x1b1c22)>120 and colors.count(0xc81432)>8
        return colors.count(0x242028)>120 and colors.count(0xbb1031)>2
    finally:
        if image.value:
            lib.XDestroyImage(image)
        lib.XCloseDisplay(display)


def update_fixture(home):
    # The original disposable ISO contains version 1. Use a transient public
    # key in this Python process only, never in the OS trust store.
    import io
    import tempfile
    import update_manager as manager
    os.environ["CRYPTOGRAPHY_OPENSSL_NO_LEGACY"] = "1"
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    source = Path('/fixture')
    signer = Ed25519PrivateKey.generate()
    manager.bpm.TRUST = home/'fixture.pub'
    manager.bpm.TRUST.write_bytes(signer.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
    signature = signer.sign(b'Bypasser catalogue v1\0'+(source/'index.json').read_bytes())
    def fetch(url):
        if url == manager.updater.LATEST:
            return io.BytesIO(b'{"draft":false,"prerelease":false,"tag_name":"v0.3.0"}')
        if url.endswith('/index.json.sig'):
            return io.BytesIO(signature)
        return (source/url.split('/')[-1]).open('rb')
    subprocess.run(['/bin/bpm','install','calculator','/usr/share/bpm/index.json'],check=True)
    with tempfile.TemporaryDirectory() as temp:
        release = manager.remote(Path(temp),fetch)
        pending, blocked = manager.scan(home, release[3])
        if blocked or manager.install(home,release,pending,fetch):
            raise SystemExit('Guest package update failed')
        print('Installed fixture updates:',len(pending),flush=True)
    base = home/'.local/share/bpm'
    if 'History' not in (base/'calculator/share/index.html').read_text():
        raise SystemExit('Missing calculator update')
    cmd = manager.bpm.sandbox(base,['calculator'],base/'calculator/bin/calculator')
    client = subprocess.Popen(cmd,stdin=subprocess.DEVNULL)
    try:
        for _ in range(90):
            time.sleep(2)
            if client.poll() is not None:
                raise SystemExit('BPM client exited: '+str(client.returncode))
            if painted(True):
                print('BYPASSER_BPM_RENDERED',flush=True)
                return
        raise SystemExit('Updated calculator not visible')
    finally:
        client.kill()
        client.wait()


home=Path.home()
os.chdir(home)
os.environ.update(DISPLAY=':12',XAUTHORITY=str(home/'auth'))
(home/'auth').touch(mode=0o600)
subprocess.run(['xauth','add',':12','.',secrets.token_hex(16)],check=True)
server=subprocess.Popen(['Xvfb',':12','-screen','0','1024x768x24','-nolisten','tcp','-auth',str(home/'auth'),'-noreset'],stderr=subprocess.DEVNULL)
try:
    for _ in range(60):
        if Path('/tmp/.X11-unix/X12').is_socket():
            break
        if server.poll() is not None:
            raise SystemExit('Display failed')
        time.sleep(.25)
    http=HTTPServer(('127.0.0.1',0),Page)
    Thread(target=http.serve_forever,daemon=True).start()
    page=f'http://127.0.0.1:{http.server_port}/'
    args=sandbox(home,'brave',['/opt/brave.com/brave/brave','--user-data-dir=/home/app/.config/browser',
                '--no-first-run','--disable-gpu','--ozone-platform=x11',page],str(home/'auth'))
    for probe in (['/bin/busybox','id'], ['/usr/bin/bwrap','--version'],
                  ['/usr/bin/bwrap','--unshare-all','--ro-bind','/bin','/bin','--','/bin/busybox','id']):
        result=subprocess.run(probe, capture_output=True)
        print('Check:',probe[0],result.returncode,result.stdout[:128],result.stderr[:200],flush=True)
    for exe in (['/opt/brave.com/brave/brave','--version'],['/bin/busybox','id']):
        result=subprocess.run(args[:args.index('--')+1]+exe,stdin=subprocess.DEVNULL,capture_output=True)
        print('Runtime probe:',exe[0],result.returncode,result.stdout[:80],result.stderr[:300],flush=True)
    prefs=home/".local/share/bypasser-clients/brave/.config/browser/Default/Preferences"
    prefs.parent.mkdir(parents=True,exist_ok=True)
    prefs.write_text('{"download":{"prompt_for_download":false,"default_directory":"/home/app/Downloads"}}')
    browser=subprocess.Popen(args,stdin=subprocess.DEVNULL)
    try:
        for _ in range(90):
            time.sleep(2)
            if browser.poll() is not None:
                raise SystemExit('Client exited: '+str(browser.returncode))
            downloaded=home/'Downloads/brave/fixture.txt'
            if painted() and downloaded.is_file() and downloaded.read_bytes()==b'Bypasser download fixture':
                print('BYPASSER_BROWSER_RENDERED',flush=True)
                break
        else:
            raise SystemExit(f'Painted={painted()} downloaded={downloaded.exists()}')
    finally:
        browser.kill()
        browser.wait()
        http.shutdown()
    for app in ('discord','notion','prism'):
        program=['/bin/sh','-ec','test ! -e /home/app/Downloads/fixture.txt && test ! -e /etc/shadow']
        subprocess.run(sandbox(home,app,program,str(home/'auth')),check=True)
        print(app,'isolated',flush=True)
    for program in (['/usr/bin/java','-version'],['/opt/PrismLauncher/AppRun','--version']):
        cmd=sandbox(home,'prism',program,str(home/'auth'))
        result=subprocess.run(cmd,capture_output=True,timeout=90)
        print(program[0],result.returncode,result.stdout[:120],result.stderr[-250:],flush=True)
        result.check_returncode()
    update_fixture(home)
    print('BYPASSER_APPS_OK',flush=True)
finally:
    server.kill()
    server.wait()
