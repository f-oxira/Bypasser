"""Disposable full-build update fixture. No host mounts or persistent keys."""
from io import BytesIO
from pathlib import Path
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'out'
sys.path.insert(0,str(ROOT/'root/usr/lib/bypasser'))
sys.path.insert(0,str(ROOT))
import release
import updater


def candidate(work,key):
    # The installed release must stay unchanged. Model the next development
    # version in an isolated copy, never in the uploaded installation ISO.
    source=OUT/'root'
    tree=work/'tree'
    shutil.copytree(source,tree,symlinks=True,copy_function=os.link)
    old=release.version()
    major,minor,patch=updater.version(old)
    new=f'{major}.{minor}.{patch+1}'
    info=tree/'etc/os-release'
    text=info.read_text().replace(old,new)
    info.unlink()
    info.write_text(text)
    live=work/'iso/live'
    live.mkdir(parents=True)
    for name in ('linux','root.gz'):
        shutil.copyfile(OUT/'iso/live'/name,live/name)
    subprocess.run(['mksquashfs',tree,live/'system.sfs','-all-root','-comp','zstd','-noappend','-no-progress','-processors','2'],check=True)
    publisher=work/'publisher'
    publisher.mkdir()
    iso=publisher/'bypasser.iso'
    subprocess.run(['xorriso','-as','mkisofs','-R','-o',iso,live.parent],check=True)
    # Synthetic identity for this private fixture, never a GitHub release.
    revision=hashlib.sha256(text.encode()).hexdigest()[:40]
    data=dict(name='Bypasser',architecture='x86_64',channel='development',version=new,
              revision=revision,bytes=iso.stat().st_size)
    (publisher/'release.json').write_text(json.dumps(data))
    (publisher/'SHA512SUMS').write_text(release.checksums(publisher))
    release.verify(publisher)
    for kind,file in [('manifest','SHA512SUMS'),('release','bypasser.iso')]:
        subprocess.run(['/usr/bin/python3','-I',ROOT/'security/sign.py','sign',key,kind,publisher/file],check=True)
    def fetch(url):
        if url==updater.LATEST:
            return BytesIO(json.dumps(dict(tag_name='v'+new,draft=False,prerelease=False)).encode())
        prefix=f'https://github.com/{updater.REPO}/releases/download/v{new}/'
        assert url.startswith(prefix) and url[len(prefix):] in {p.name for p in publisher.iterdir()}
        return (publisher/url[len(prefix):]).open('rb')
    cache=work/'cache'
    cache.mkdir(mode=0o700)
    assert 'verified and staged' in updater.check(cache,old,True,fetch,source/'etc/bypasser/release.pub')
    transport=work/'transfer.raw'
    with transport.open('xb') as disk:
        disk.truncate(iso.stat().st_size+256*1024**2)
    subprocess.run(['mkfs.ext4','-q','-F','-d',cache,transport],check=True)
    return transport


def transfer(disk,phrase=None):
    # One pre-login boot to populate the ordinary user's cache. Never touch
    # boot records, account files or the installed trust anchor here.
    if not disk.is_file() or disk.is_symlink() or disk.name!='test.raw':
        raise ValueError('Only use the disposable test file')
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        work=Path(directory)
        key=Path(os.environ['RUNNER_TEMP'])/'fixture'
        transport=candidate(work,key)
        script=work/'init'
        script.write_text('''#!/bin/sh
set -eu
export PATH=/bin
mount -t devtmpfs devtmpfs /dev
mount -t sysfs sysfs /sys
mount -t proc proc /proc
for i in $(seq 20); do [ -b /dev/vda2 ] && [ -b /dev/vdb ] && break; sleep 1; done
[ "$(cat /sys/class/block/vda/serial)" = InstalledTest ]
[ "$(cat /sys/class/block/vdb/serial)" = CacheTest ]
[ "$(cat /sys/class/block/vdb/ro)" = 1 ]
mount -t ext4 -o ro,noload,nodev,nosuid,noexec /dev/vdb /media
mount -t ext4 -o nodev,nosuid,noexec /dev/vda2 /mnt
[ -f /mnt/etc/bypasser-slot-host ] && [ -f /mnt/etc/installed ] || exit 1
busybox touch /mnt/boot-state/private/vm-diagnostic
cd /mnt/home/alex
[ ! -e .local ] || exit 1
mkdir -p .local/share/bypasser-updates
busybox cp -a /media/highest /media/v* .local/share/bypasser-updates/
busybox chown -R 1000:1000 .local
busybox chmod 700 .local .local/share .local/share/bypasser-updates
cd /
umount /mnt
umount /media
echo FIXTURE_TRANSFER_OK
busybox poweroff -f
''')
        members=['init']
        if phrase:
            # Only the disposable import initramfs gets the test passphrase.
            # Never write it into the ISO, the EFI partition or CI output.
            (work/'test-unlock').write_bytes(phrase.encode('ascii'))
            members.append('test-unlock')
            script.write_text(script.read_text().replace('mount -t ext4 -o nodev,nosuid,noexec /dev/vda2 /mnt',
                '/usr/sbin/cryptsetup open --type luks2 --key-file /test-unlock /dev/vda2 transfer\n'
                'mount -t ext4 -o nodev,nosuid,noexec /dev/mapper/transfer /mnt').replace('umount /mnt',
                'umount /mnt\n/usr/sbin/cryptsetup close transfer'))
        script.chmod(0o755)
        ram=work/'import.gz'
        extra=subprocess.check_output(['cpio','-o','-H','newc','--owner=0:0'],input=('\n'.join(members)+'\n').encode(),cwd=work)
        with ram.open('xb') as output,(OUT/'root.gz').open('rb') as base:
            shutil.copyfileobj(base,output)
            output.write(gzip.compress(extra))
        args=['qemu-system-x86_64','-m','3072','-display','none','-nic','none','-no-reboot',
              '-kernel',OUT/'iso/boot/linux','-initrd',ram,'-append','quiet console=ttyS0 panic=1',
              '-serial','stdio','-drive',f'file={disk},format=raw,if=none,id=installed',
              '-device','virtio-blk-pci,drive=installed,serial=InstalledTest',
              '-drive',f'file={transport},format=raw,if=none,readonly=on,id=cache',
              '-device','virtio-blk-pci,drive=cache,serial=CacheTest']
        result=subprocess.run(args,timeout=300,capture_output=True,check=True)
        assert b'FIXTURE_TRANSFER_OK' in result.stdout,result.stdout[-250:]
        print('Copied verified release cache to disposable owner home.',flush=True)
