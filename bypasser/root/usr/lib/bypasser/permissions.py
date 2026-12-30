"""Fixed capability profiles for bundled X11 clients. Run as the desktop user."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import subprocess

APPS = ('brave', 'notion', 'discord', 'prism', 'gmail', 'remote')
CAPS = ('network', 'playback', 'downloads', 'microphone', 'camera')


def directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.resolve() != path or path.stat().st_uid != os.getuid():
        raise ValueError('App directory must be owned by you and not a symlink')
    return path


def policy(home, app, capability=None, value=None):
    if app not in APPS:
        raise ValueError('Unknown app')
    base = home/'.config/bypasser-permissions'
    path = base/(app+'.json')
    settings = {'network': True, 'playback': True, 'downloads': app=='brave', 'microphone':False, 'camera':False}
    if path.exists():
        data = json.loads(path.read_text())
        if isinstance(data,dict) and set(data)==set(CAPS[:3]):
            data.update(microphone=False,camera=False)
        if not isinstance(data, dict) or set(data)!=set(CAPS) or not all(type(v) is bool for v in data.values()):
            raise ValueError('Invalid permission profile')
        settings = data
    if capability is not None:
        if capability not in CAPS or type(value) is not bool:
            raise ValueError('Invalid permission')
        settings[capability] = value
        with tempfile.NamedTemporaryFile(mode='w', dir=directory(base), delete=False) as stream:
            json.dump(settings,stream)
        os.replace(stream.name, path)
    return settings


def devices(caps, dev=Path('/dev')):
    import re
    rules=[]
    if caps['playback'] or caps['microphone']:
        rules.extend((r'snd/controlC[0-9]+', r'snd/timer'))
    if caps['playback']:
        rules.append(r'snd/pcmC[0-9]+D[0-9]+p')
    if caps['microphone']:
        rules.append(r'snd/pcmC[0-9]+D[0-9]+c')
    if caps['camera']:
        rules.append(r'video[0-9]+')
    args=[]
    for pattern in ('snd/*','video*'):
        for node in sorted(dev.glob(pattern)):
            rel=str(node.relative_to(dev))
            if any(re.fullmatch(rule,rel) for rule in rules) and not node.is_symlink() and node.is_char_device():
                args.extend(['--dev-bind',str(node),'/dev/'+rel])
    return args


def sandbox(home, app, program, auth):
    caps = policy(home, app)
    profile = directory(home/'.local/share/bypasser-clients'/app)
    args = ['/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv',
            '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--tmpfs','/dev/shm',
            '--bind',str(profile),'/home/app','--chdir','/home/app']
    if caps['network']:
        args.append('--share-net')
    folders = ['/bin','/lib','/lib64','/usr','/etc/ssl','/etc/fonts','/etc/hosts',
               '/etc/resolv.conf','/etc/hostname','/etc/localtime','/etc/ld.so.cache',
               '/etc/java-21-openjdk','/etc/alsa','/etc/nsswitch.conf','/etc/passwd','/etc/group']
    folders.append('/opt/PrismLauncher' if app=='prism' else '/opt/Discord' if program[0]=='/opt/Discord/Discord' else '/opt/brave.com')
    for path in folders:
        args.extend(['--ro-bind-try',path,path])
    if caps['downloads']:
        args.extend(['--bind',str(directory(home/'Downloads'/app)),'/home/app/Downloads'])
    args.extend(devices(caps))
    env = {'PATH':'/bin:/usr/bin', 'HOME':'/home/app', 'USER':'app', 'LANG':'C.UTF-8',
           'TZ':os.environ.get('TZ','UTC'), 'QT_QPA_PLATFORM':'xcb', 'QT_X11_NO_MITSHM':'1',
           'GDK_BACKEND':'x11', 'XDG_SESSION_TYPE':'x11', 'XDG_RUNTIME_DIR':'/tmp/runtime'}
    if caps['playback']:
        gain=home/('.volume-'+app)
        fd=os.open(gain,os.O_RDONLY|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        os.close(fd)
        if not gain.is_file() or gain.stat().st_uid!=os.getuid():
            raise ValueError('Invalid app volume file')
        args.extend(['--ro-bind',str(gain),'/tmp/app-gain'])
        env['ALSA_CONFIG_PATH']='/usr/share/bypasser/volume.conf'
        if 'ALSA_CARD' in os.environ:
            env['ALSA_CARD']=os.environ['ALSA_CARD']
    if app=='prism':
        env.update(JAVA_HOME='/usr/lib/jvm/java-21-openjdk-amd64',
                   PATH='/usr/lib/jvm/java-21-openjdk-amd64/bin:/bin:/usr/bin',
                   LIBGL_ALWAYS_SOFTWARE='1')
    args.extend(['--perms','0700','--dir','/tmp/runtime'])
    if auth:
        display=os.environ.get('DISPLAY',':12')
        if display not in {f':{n}' for n in range(12,18)}:
            raise ValueError('Invalid session display')
        socket = '/tmp/.X11-unix/X'+display[1:]
        args.extend(['--ro-bind',socket,socket,'--ro-bind',auth,'/tmp/auth'])
        env.update(DISPLAY=display,XAUTHORITY='/tmp/auth')
    for key, val in env.items():
        args.extend(['--setenv',key,val])
    return args+['--',*program]


def launch(home, app):
    page=app
    if app=='passwords':
        app='brave'
    if page=='remote' and os.environ.get('BYPASSER_REMOTE_MODE')=='native':
        program=['/usr/bin/xtigervncviewer','-SecurityTypes','X509Vnc,X509Plain',
                 '-X509CA','/etc/ssl/certs/ca-certificates.crt','-FullScreen']
    elif app=='prism':
        program=['/opt/PrismLauncher/AppRun']
    elif app=='discord' and os.access('/opt/Discord/Discord',os.X_OK):
        program=['/opt/Discord/Discord','--disable-gpu','--ozone-platform=x11','--start-maximized']
    else:
        program=['/opt/brave.com/brave/brave','--user-data-dir=/home/app/.config/browser',
                 '--no-first-run','--disable-gpu','--ozone-platform=x11']
        if page=='passwords':
            program.append('brave://password-manager/passwords')
        elif page=='remote':
            mode='support' if os.environ.get('BYPASSER_REMOTE_MODE')=='support' else 'access'
            program.append('--app=https://remotedesktop.google.com/'+mode+'/')
        elif app=='brave' and not (home/'.local/share/bypasser-clients/brave/.config/browser/Default/Preferences').is_file():
            program.append('file:///usr/share/bypasser/start.html')
        if app=='gmail':
            program.append('--app=https://mail.google.com/')
        if app=='notion':
            program.append('--app=https://www.notion.so/')
        if app=='discord':
            program.append('--app=https://discord.com/app')
    cmd = sandbox(home, app, program, os.environ['XAUTHORITY'])
    with open('/dev/null','r+b') as null:
        for fd in range(3):
            os.dup2(null.fileno(), fd)
    os.closerange(3,65536)
    os.execv(cmd[0],cmd)


def gui(home, app, run=subprocess.run):
    while True:
        settings = policy(home, app)
        flags = ''.join('1' if settings[cap] else '0' for cap in CAPS)
        result = run(['/bin/desk','--prompt','manage','Permissions',app,flags],
                     capture_output=True, text=True)
        key = result.stdout.strip()
        if result.returncode or len(key)!=1:
            return
        if key in '123456':
            app=APPS[int(key)-1]
        elif key in 'nadmc':
            cap = CAPS['nadmc'.index(key)]
            policy(home, app, cap, not settings[cap])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', choices=APPS+('passwords',))
    parser.add_argument('capability', nargs='?', choices=CAPS)
    parser.add_argument('state', nargs='?', choices=['on','off'])
    parser.add_argument('--gui',action='store_true')
    parser.add_argument('--launch', action='store_true', help=argparse.SUPPRESS)
    args=parser.parse_args()
    if not os.getuid() or bool(args.capability)!=bool(args.state):
        parser.error('Run as an ordinary user. Supply both a permission and on/off, or neither.')
    os.umask(0o077)
    if args.app not in APPS and not args.launch:
        parser.error('Use Brave permissions for this shortcut')
    if args.gui:
        gui(Path.home(), args.app)
        raise SystemExit(0)
    if args.launch:
        launch(Path.home(), args.app)
    for key, allowed in policy(Path.home(), args.app, args.capability, args.state=='on').items():
        print(key, 'on' if allowed else 'off')
