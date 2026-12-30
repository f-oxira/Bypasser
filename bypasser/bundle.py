"""Stage trusted build-host ELF applications, not a distribution rootfs."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
shutil.copytree("/etc/clamav/certs", root / "etc/clamav/certs", dirs_exist_ok=True)
plugins = Path('/usr/lib/x86_64-linux-gnu/vlc/plugins')
files = [Path('/usr/sbin/nft'), Path('/usr/sbin/cryptsetup'), Path('/usr/bin/bwrap'), Path('/usr/bin/amixer'), Path('/usr/bin/pdftotext'), Path('/usr/bin/pdftoppm'), Path('/usr/bin/links'), Path('/usr/bin/vlc')]
# Keep iproute2 separate from the BusyBox ip applet.
route = root/'usr/lib/bypasser/iproute'
route.parent.mkdir(parents=True,exist_ok=True)
shutil.copy2(shutil.which('ip'), route)
files.extend([Path('/usr/bin/wg'), Path('/usr/bin/xtigervncviewer'), route])
files.extend(Path('/usr/lib/x86_64-linux-gnu').glob('libfltk_images.so.*'))
files.extend([Path('/usr/bin/xorriso'), Path('/usr/bin/unsquashfs')])
files.extend(Path('/usr/sbin') / tool for tool in ('sgdisk','mkfs.fat','mke2fs','blkid'))
files.extend(Path("/usr/bin") / app for app in ("bluetoothctl", "dbus-daemon", "dbus-uuidgen", "dbus-send"))
# Host FFmpeg provides MP4/AAC encoding, and VLC can use available VA-API drivers.
files.extend([Path("/usr/bin/clamscan"),Path("/usr/bin/freshclam")])
files.extend([Path('/usr/bin/ffmpeg'),Path('/usr/bin/ffprobe')])
dri=Path('/usr/lib/x86_64-linux-gnu/dri')
for driver in ('swrast_dri.so','iris_drv_video.so','radeonsi_drv_video.so','iHD_drv_video.so','i965_drv_video.so'):
    if (dri/driver).is_file():
        files.append(dri/driver)
files.extend(plugins.glob('codec/*vaapi*.so'))
files.append(next(p for p in (Path("/usr/libexec/bluetooth/bluetoothd"), Path("/usr/lib/bluetooth/bluetoothd")) if p.exists()))
files.extend(Path("/usr/sbin") / app for app in ("iw", "wpa_supplicant", "wpa_cli"))
files.extend(root / 'usr/bin' / app for app in ('bluealsa', 'bluealsa-cli'))
files.extend(root / 'usr/lib/x86_64-linux-gnu/alsa-lib' / f'libasound_module_{kind}_bluealsa.so'
             for kind in ('pcm', 'ctl'))
# Xvfb and Electron also use libraries opened at runtime rather than linked.
files.extend(Path('/usr/bin') / app for app in ('Xvfb', 'xkbcomp', 'xauth', 'mcookie'))
files.extend(Path('/usr/lib/x86_64-linux-gnu') / lib for lib in (
    'libGL.so.1', 'libEGL.so.1', 'libxcb-cursor.so.0', 'libxkbcommon-x11.so.0',
    'libxcb-icccm.so.4', 'libxcb-keysyms.so.1', 'libxcb-xinerama.so.0',
    'libgtk-3.so.0', 'libnss3.so', 'libnssutil3.so', 'libsoftokn3.so',
    'libfreeblpriv3.so', 'libnssckbi.so', 'libsmime3.so',
    'libXtst.so.6', 'libgbm.so.1', 'libnotify.so.4', 'libXss.so.1',
    'libasound.so.2', 'libdrm.so.2', 'libsecret-1.so.0', 'libpulse.so.0'))
# Keep local file playback and conversion; omit desktop GUI, streaming servers,
# discovery, casting, capture devices and external scripting interfaces.
for group in ('audio_filter', 'audio_mixer', 'audio_output', 'codec', 'demux',
              'packetizer', 'video_chroma', 'video_filter', 'stream_filter'):
    files.extend(sorted((plugins / group).glob('*.so')))
for module in ('access/filesystem', 'control/dummy', 'video_output/fb',
               'video_output/vdummy', 'audio_output/alsa', 'codec/avcodec'):
    group, name = module.split('/')
    files.append(plugins / group / ('lib' + name + '_plugin.so'))


def copy(path):
    target = root / path.relative_to('/')
    target.parent.mkdir(parents=True, exist_ok=True)
    # Java contains distro symlinks such as libatk-wrapper.so pointing
    # outside the JDK tree. Materialize the source, never write through them.
    if target.is_symlink():
        target.unlink()
    if not target.exists():
        shutil.copyfile(path, target)
        target.chmod(0o755 if path.stat().st_mode & 0o111 else 0o644)


# Ubuntu 24.04 runtime trees, without site packages or user environments.
java = Path('/usr/lib/jvm/java-21-openjdk-amd64')
python = Path('/usr/lib/python3.12')
for folder in (java, Path('/etc/java-21-openjdk'), python):
    shutil.copytree(folder, root / folder.relative_to('/'), symlinks=True,
                    ignore=shutil.ignore_patterns('__pycache__', 'src.zip', 'classes.jsa', 'classes_nocoops.jsa'))
files.extend([Path('/usr/bin/python3.12'), java / 'bin/java'])
files.extend(python.glob('lib-dynload/*.so'))
# Keep isolated Python imports working without copying third-party site packages.
distro = Path('/usr/lib/python3/dist-packages')
crypto = distro / 'cryptography'
shutil.copytree(crypto, root / python.relative_to('/') / 'cryptography',
                ignore=shutil.ignore_patterns('__pycache__'))
for module in distro.glob('_cffi_backend*.so'):
    shutil.copyfile(module, root / python.relative_to('/') / module.name)
files.extend((root / python.relative_to('/')).glob('cryptography/**/*.so'))
files.extend((root / python.relative_to('/')).glob('_cffi_backend*.so'))
copy(Path('/usr/share/doc/python3-cryptography/copyright'))
files.extend(p for p in java.glob('lib/**/*.so') if p.is_file())
copy(Path('/etc/ssl/certs/java/cacerts'))
(root / 'usr/bin').mkdir(parents=True, exist_ok=True)
(root / 'usr/bin/java').symlink_to(java / 'bin/java')
(root / 'usr/bin/python3').symlink_to('python3.12')

# ldd already reports transitive dependencies, including the ELF interpreter.
libs = set()
discord = root / 'opt/Discord/Discord'
if discord.is_file() and subprocess.run(['readelf', '-d', str(discord)], stdout=subprocess.PIPE).stdout.find(b'NEEDED') >= 0:
    files.append(discord)
for path in dict.fromkeys(files + [root / 'bin/discord-display', root / 'opt/brave.com/brave/brave']):
    if not path.is_relative_to(root):
        copy(path)
    env = os.environ.copy()
    if path.is_relative_to(java):
        env['LD_LIBRARY_PATH'] = f'{java}/lib:{java}/lib/server'
    listing = subprocess.check_output(['ldd', str(path)], text=True, env=env)
    for line in listing.splitlines():
        if 'not found' in line:
            raise SystemExit(f'{path}: {line}')
        match = re.search(r'(/\S+) \(0x', line)
        if match:
            lib = Path(match[1])
            if not lib.is_relative_to(root):
                libs.add(lib)
for path in sorted(libs):
    copy(path)
copy(Path('/etc/mke2fs.conf'))
copy(Path('/etc/ssl/certs/ca-certificates.crt'))
# OpenSSL's compiled default trust path is independent of the shell environment.
(root/'usr/lib/ssl').mkdir(exist_ok=True)
(root/'usr/lib/ssl/cert.pem').symlink_to('/etc/ssl/certs/ca-certificates.crt')
for term in ('/lib/terminfo/l/linux', '/usr/share/terminfo/l/linux'):
    if Path(term).exists():
        copy(Path(term))
        break
copy(Path("/usr/share/mime/mime.cache"))
copy(Path('/usr/share/glib-2.0/schemas/gschemas.compiled'))
for folder in ('/usr/share/zoneinfo', '/usr/share/X11', '/usr/share/fonts/truetype/dejavu', '/etc/fonts',
               '/usr/share/fontconfig', '/usr/share/alsa', '/usr/share/doc/links', '/usr/share/doc/vlc-bin',
               '/usr/share/doc/vlc-plugin-base', '/usr/share/doc/vlc-plugin-video-output'):
    shutil.copytree(folder, root / folder[1:], symlinks=True, dirs_exist_ok=True)
