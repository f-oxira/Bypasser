"""Optional per-account GitHub release checks. Never execute downloaded content."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
from http.client import HTTPException
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

REPO='f-oxira/Bypasser'
LATEST=f'https://api.github.com/repos/{REPO}/releases/latest'
KEY=Path('/etc/bypasser/release.pub')
OS_INFO=Path('/etc/os-release')
MODES=('off','notify','download')
MAX_SIZE=8*1024**3


def version(value):
    if not isinstance(value,str) or not re.fullmatch(r'(?:0|[1-9]\d{0,7})(?:\.(?:0|[1-9]\d{0,7})){2}',value,re.ASCII):
        raise ValueError('Invalid version')
    return tuple(map(int,value.split('.')))


class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        url=urlsplit(newurl)
        if url.scheme!='https' or url.netloc not in ('release-assets.githubusercontent.com','objects.githubusercontent.com'):
            raise ValueError('Unexpected download host')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def request(url):
    return build_opener(Redirect()).open(Request(url,headers={'User-Agent':'Bypasser-release-checker'}),timeout=25)


def small(fetch,url,limit):
    with fetch(url) as stream:
        data=stream.read(limit+1)
    if len(data)>limit:
        raise ValueError('Release metadata too large')
    return data


def write(path,text):
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',delete=False) as f:
        f.write(text)
    os.replace(f.name,path)


def read(path,default=''):
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        return default


def verify_cache(target, public, sums, signature, metadata, expected_hash, size):
    """Never treat an existing directory as proof of a verified image."""
    from cryptography.exceptions import InvalidSignature
    if not stat.S_ISDIR(target.lstat().st_mode):
        raise ValueError('Invalid staging directory')

    def regular(name, length):
        fd = os.open(target/name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        stream = os.fdopen(fd, 'rb')
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size != length:
            stream.close()
            raise ValueError('Unexpected staged asset')
        return stream

    for name, expected in [('SHA512SUMS', sums), ('SHA512SUMS.sig', signature),
                           ('release.json', metadata)]:
        with regular(name, len(expected)) as stream:
            if stream.read(len(expected)+1) != expected:
                raise ValueError('Staged metadata changed')
    with regular('bypasser.iso.sig', 64) as stream:
        image_sig = stream.read(65)
    with regular('bypasser.iso', size) as stream:
        digest = hashlib.file_digest(stream, 'sha512')
    if digest.hexdigest().encode() != expected_hash:
        raise ValueError('Staged ISO changed')
    try:
        public.verify(image_sig, b'Bypasser release v1\0'+digest.digest())
    except InvalidSignature as exc:
        raise ValueError('Staged signature failure') from exc


def authenticate(key, number, sums, signature, metadata):
    os.environ["CRYPTOGRAPHY_OPENSSL_NO_LEGACY"] = "1"
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature
    public=Ed25519PublicKey.from_public_bytes(key.read_bytes())
    try:
        public.verify(signature,b'Bypasser manifest v1\0'+sums)
    except InvalidSignature as exc:
        raise ValueError('Invalid release signature') from exc
    match=re.fullmatch(rb'([0-9a-f]{128})  bypasser\.iso\n([0-9a-f]{128})  release\.json\n',sums)
    if not match or hashlib.sha512(metadata).hexdigest().encode()!=match[2]:
        raise ValueError('Invalid checksums')
    info=json.loads(metadata)
    if (not isinstance(info,dict) or info.get('name')!='Bypasser' or info.get('architecture')!='x86_64'
            or info.get('version')!=number or info.get('channel') not in ('development','stable')
            or not re.fullmatch('[0-9a-f]{40}',str(info.get('revision')))
            or type(info.get('bytes')) is not int or not 0<info['bytes']<=MAX_SIZE):
        raise ValueError('Invalid release metadata')
    return public, match[1], info


def verify_saved(folder, current, key=KEY):
    """Recheck the highest known release locally. Never fall back to older media."""
    number = read(folder/'highest', '0.0.0')
    if version(number) <= version(current):
        return 'No newer saved image'
    target = folder/('v'+number)
    if not target.exists() and not target.is_symlink():
        return 'Latest image not staged'
    info = verify_directory(target,number,key)
    if read(folder/'highest') != number:
        raise ValueError('Reviewed release changed')
    mib = (info['bytes'] + 1024**2 - 1) // 1024**2
    return (f'v{number} verified offline\n'
            f"Build {info['revision'][:12]} / {mib} MiB")


def verify_directory(target, number, key):
    if not stat.S_ISDIR(target.lstat().st_mode):
        raise ValueError('Invalid staging directory')
    def asset(name, limit):
        fd = os.open(target/name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('Invalid staged file')
            data = stream.read(limit+1)
            if len(data)>limit:
                raise ValueError('Oversized staged file')
            return data
    sums = asset('SHA512SUMS',4096)
    signature = asset('SHA512SUMS.sig',64)
    metadata = asset('release.json',4096)
    public, digest, info = authenticate(key,number,sums,signature,metadata)
    verify_cache(target,public,sums,signature,metadata,digest,info['bytes'])
    # Bind both the ISO and release metadata to the exact authenticated bytes.
    return dict(info, manifest_id=hashlib.sha256(sums).hexdigest())


def check(folder,current,download=False,fetch=request,key=KEY,automatic=False):
    try:
        release=json.loads(small(fetch,LATEST,1024**2))
    except HTTPError as exc:
        if exc.code==404:
            return 'No public GitHub release found'
        raise
    if not isinstance(release,dict) or release.get('draft') is not False or release.get('prerelease') is not False:
        raise ValueError('Expected a published release')
    tag=release.get('tag_name','')
    if not isinstance(tag,str) or not tag.startswith('v'):
        raise ValueError('Expected vMAJOR.MINOR.PATCH')
    number=tag[1:]
    if version(number)<=version(current):
        return 'No newer release'
    if not key.is_file():
        return f'{tag} listed; no trusted release key'
    base=f'https://github.com/{REPO}/releases/download/{tag}/'
    # Construct all URLs locally. Never follow arbitrary asset URLs from JSON.
    sums=small(fetch,base+'SHA512SUMS',4096)
    signature=small(fetch,base+'SHA512SUMS.sig',64)
    metadata=small(fetch,base+'release.json',4096)
    public, image_hash, info = authenticate(key, number, sums, signature, metadata)
    from cryptography.exceptions import InvalidSignature
    if version(number)<version(read(folder/'highest','0.0.0')):
        raise ValueError('Older than previous verified release')
    write(folder/'highest',number)
    target=folder/tag
    if target.exists() or target.is_symlink():
        if not download:
            return f'{tag} present; stage to verify'
        try:
            verify_cache(target, public, sums, signature, metadata, image_hash, info['bytes'])
        except (OSError, ValueError):
            raise ValueError('Staged files changed; move and retry') from None
        return f'{tag} already staged; verified'
    if not download:
        return f'{tag} available ({info["channel"]})'
    if shutil.disk_usage(folder).free<info['bytes']+256*1024**2:
        raise ValueError('Insufficient space')
    with tempfile.TemporaryDirectory(dir=folder,prefix='.partial-') as temp:
        stage=Path(temp)
        image_sig=small(fetch,base+'bypasser.iso.sig',64)
        digest=hashlib.sha512()
        remaining=info['bytes']
        with fetch(base+'bypasser.iso') as incoming,(stage/'bypasser.iso').open('xb') as out:
            while remaining:
                if automatic and read(folder/'mode')!='download':
                    return 'Automatic download cancelled'
                data=incoming.read(min(remaining,1024**2))
                if not data:
                    raise ValueError('Truncated image')
                out.write(data)
                digest.update(data)
                remaining-=len(data)
            if incoming.read(1) or digest.hexdigest().encode()!=image_hash:
                raise ValueError('ISO integrity failure')
            out.flush()
            os.fsync(out.fileno())
        try:
            public.verify(image_sig,b'Bypasser release v1\0'+digest.digest())
        except InvalidSignature as exc:
            raise ValueError('ISO signature failure') from exc
        for name,data in [('SHA512SUMS',sums),('SHA512SUMS.sig',signature),('release.json',metadata),('bypasser.iso.sig',image_sig)]:
            (stage/name).write_bytes(data)
        if automatic and read(folder/'mode')!='download':
            return 'Automatic download cancelled'
        stage.rename(target)
    return f'{tag} verified and staged'


def run(folder,action):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if folder.resolve()!=folder or folder.stat().st_uid!=os.getuid():
        raise ValueError('Unsafe update directory')
    mode=read(folder/'mode','off')
    if mode not in MODES:
        mode='off'
    status=read(folder/'status','Not checked')
    if action=='status':
        return f'GitHub: {mode}\n{status}\n{folder}'
    if action in MODES:
        write(folder/'mode',action)
        (folder/'checked').unlink(missing_ok=True)
        if action=='off':
            (folder/'status').unlink(missing_ok=True)
        return 'GitHub: '+action
    if action=='auto' and (mode=='off' or Path('/run/recovery-mode').exists() or not Path('/etc/installed').exists()):
        return 'Disabled'
    with (folder/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for leftover in folder.glob('.partial-*'):
            if leftover.is_dir() and not leftover.is_symlink():
                shutil.rmtree(leftover)
        now=int(time.time())
        if action=='auto' and 0<=now-int(read(folder/'checked','0'))<86400:
            return status
        current=re.search(r'^VERSION_ID=(.+)$',OS_INFO.read_text(),re.M)[1]
        if action=='verify':
            try:
                status=verify_saved(folder,current,KEY)
            except (OSError,ValueError,TypeError):
                write(folder/'status','Failed: saved ISO not verified')
                raise
            write(folder/'status',status)
            return status
        try:
            status=check(folder,current,action=='stage' or (action=='auto' and mode=='download'),automatic=action=='auto')
        except (OSError, ValueError, TypeError, HTTPException) as exc:
            if isinstance(exc, HTTPError):
                reason = f'GitHub returned HTTP {exc.code}'
            elif isinstance(exc, (OSError, HTTPException)):
                reason = 'Network or storage unavailable'
            elif type(exc) is ValueError and str(exc) in (
                    'Staged files changed; move and retry', 'Insufficient space',
                    'Invalid release signature', 'ISO integrity failure',
                    'ISO signature failure', 'Older than previous verified release'):
                reason = str(exc)
            else:
                reason = 'Release metadata or key invalid'
            write(folder/'status', 'Failed: '+reason)
            raise ValueError(reason) from exc
        if action=='auto' and read(folder/'mode')!=mode:
            return 'Automatic mode changed'
        write(folder/'checked',str(now))
        write(folder/'status',status)
        return status


def gui(folder):
    while True:
        summary=run(folder,'status').splitlines()
        # Last line is the local cache path, never part of the display.
        details='\n'.join(line[:42] for line in summary[1:-1][:2])
        if os.getuid()==1000 and os.getenv('BYPASSER_UPDATE_SEAT'):
            summary[0]+=' / Owner'
        result=subprocess.run(['/bin/desk','--prompt','manage','GitHub updates',summary[0],details],
                              capture_output=True,text=True)
        if result.returncode:
            return
        if result.stdout.strip()=='m' and os.getuid()==1000 and os.getenv('BYPASSER_UPDATE_SEAT'):
            raise SystemExit(43)
        option={'1':'off','2':'notify','3':'download','r':'check','s':'stage','c':'verify'}.get(result.stdout.strip())
        if not option:
            return
        if option in ('check','stage','verify'):
            subprocess.Popen(['timeout','3600','/bin/bypass-update',option],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,start_new_session=True)
            return
        run(folder,option)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=(*MODES,'check','stage','verify','auto','status','gui'))
    args=parser.parse_args()
    if not os.getuid():
        parser.error('Use an installed account')
    os.umask(0o077)
    folder=Path.home()/'.local/share/bypasser-updates'
    try:
        if args.action=='gui':
            gui(folder)
        else:
            print(run(folder,args.action))
    except (OSError,ValueError,TypeError) as exc:
        parser.error(str(exc))
