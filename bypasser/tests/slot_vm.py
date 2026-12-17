"""Exercise guest root selection with two CI builds in throwaway QEMU guests."""
import io
import os
import gzip
import hashlib
import secrets
import time
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from boot import command, read_reply, wait_screen, send
from installed import type_line, title_matches

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'root/usr/lib/bypasser'))
sys.path.insert(0,str(ROOT))
import boot_slots as slots
import slot_store
import updater
import release


def fixture(store, label, folder, key):
    release.verify(folder)
    data = json.loads((folder/'release.json').read_bytes())
    entry = slots.image(label,data['revision'])
    dest = store/(label+'-'+entry['revision'])
    dest.mkdir(mode=0o700)
    for name in ('bypasser.iso','release.json','SHA512SUMS'):
        shutil.copyfile(folder/name,dest/name)
    # Older build fixtures have their own version. Use an ephemeral test key
    # over the untouched artifact; never rewrite version or ISO checksums.
    for kind,name in [('manifest','SHA512SUMS'),('release','bypasser.iso')]:
        subprocess.run([sys.executable,'-I',ROOT/'security/sign.py','sign',key,kind,dest/name],check=True)
    subprocess.run([sys.executable,'-I',ROOT/'security/candidate.py','verify',public,dest,entry['revision']],check=True)
    slot_store.extract(dest,data['version'])
    return entry


def stage_upgrade(store,source,old,new):
    """Use the real release checker and private stager, with offline HTTP input."""
    release.verify(source)
    with tempfile.TemporaryDirectory(dir=store.parent) as tmp:
        home=Path(tmp)
        publisher=home/'publisher'
        publisher.mkdir()
        for name in ('bypasser.iso','SHA512SUMS','release.json'):
            shutil.copyfile(source/name,publisher/name)
        revision=json.loads((publisher/'release.json').read_bytes())['revision']
        subprocess.run([sys.executable,'-I',ROOT/'security/candidate.py','sign',key,publisher,revision],check=True)
        cache=home/'.local/share/bypasser-updates'
        cache.mkdir(parents=True,mode=0o700)
        tag='v'+new
        def fetch(url):
            if url==updater.LATEST:
                return io.BytesIO(json.dumps(dict(tag_name=tag,draft=False,prerelease=False)).encode())
            prefix=f'https://github.com/{updater.REPO}/releases/download/{tag}/'
            assert url.startswith(prefix) and url[len(prefix):] in {
                'bypasser.iso','bypasser.iso.sig','release.json','SHA512SUMS','SHA512SUMS.sig'}
            return (publisher/url[len(prefix):]).open('rb')
        assert 'verified and staged' in updater.check(cache,old,True,fetch,public)
        shutil.rmtree(publisher)
        slots.transact(store,'init',a)
        fd=os.open(home,os.O_DIRECTORY|os.O_RDONLY)
        try:
            result=slot_store.stage_saved(store,fd,os.getuid(),public,a,old,new)
        finally:
            os.close(fd)
        assert result==slots.image('B',revision)
        assert slots.transact(store,'status')['trial']==result
        # Export just the signed assets as a separate read-only guest disk.
        files=cache/tag
        files.chmod(0o755)
        for item in files.iterdir():
            item.chmod(0o644)
        size=(files/'bypasser.iso').stat().st_size
        disk=store.parent/'saved.raw'
        with disk.open('xb') as stream:
            stream.truncate(size+size//8+128*1024**2)
        subprocess.run(['mkfs.ext4','-q','-F','-d',files,disk],check=True)
        print('Verified offline transfer and staged private slot',old,'->',new,flush=True)
        return result


def panel(vm, tmp, title,timeout=25):
    # Never export a framebuffer from a password prompt.
    end=time.monotonic()+timeout
    frame=tmp/'panel.ppm'
    while time.monotonic()<end:
        command(vm,'screendump',filename=str(frame))
        pixels=frame.read_bytes()
        if title=='System versions' and timeout>25:
            for failure in ('Verification failed','Installation unavailable','Request failed'):
                if title_matches(pixels,failure):
                    raise RuntimeError('Review refused: '+failure)
        if title_matches(pixels,title):
            print('Reached',title,flush=True)
            return
        time.sleep(.5)
    raise RuntimeError('Missing panel: '+title)


def schedule(vm,tmp,verb,password,restart=False,saved=False):
    if saved:
        send(vm,'ctrl','spc')
        type_line(vm,'update manager')
        panel(vm,tmp,'Update Manager',45)
        send(vm,'g')
        panel(vm,tmp,'GitHub updates')
        send(vm,'m')
        panel(vm,tmp,'System versions',300)
    else:
        send(vm,'7')
        time.sleep(.8)
        send(vm,'u')
        panel(vm,tmp,'Desktop backups')
        send(vm,'s')
        panel(vm,tmp,'System versions')
    send(vm,'2' if restart else '1')
    panel(vm,tmp,verb.title()+' system')
    type_line(vm,verb+' RESTART' if restart else verb)
    panel(vm,tmp,'Account password')
    type_line(vm,password)
    if restart:
        # -no-reboot ends this disposable VM on a guest restart request.
        if vm.wait(timeout=45)!=0:
            raise RuntimeError('Unexpected VM shutdown')
        events=[json.loads(line) for line in vm.stdout]
        if not any(event.get('event')=='SHUTDOWN' and event['data']['reason']=='guest-reset' for event in events):
            raise RuntimeError('Missing guest restart event: '+repr(events[-3:]))
        return
    panel(vm,tmp,'Change cancelled' if verb=='CANCEL' else 'Change scheduled')
    for key in ('ret','esc','esc'):
        send(vm,key)
        time.sleep(.65)


def firmware(directory,roots):
    # All EFI files and variables live inside the temporary VM directory.
    disk=directory/'efi.raw'
    with disk.open('xb') as f:
        f.truncate(1060*1024**2)
    subprocess.run(['sgdisk','-n','1:2048:+1000M','-t','1:ef00','-n','2:2097152:+32M','-t','2:8300',disk],check=True)
    subprocess.run(['mkfs.fat','-F32','--offset=2048',disk,'1024000'],check=True)
    with disk.open('r+b') as output:
        output.seek(1024**3)
        output.write((directory/'state-partition.raw').read_bytes())
    esp=str(disk)+'@@1048576'
    subprocess.run(['mmd','-i',esp,'::/EFI','::/EFI/BOOT'],check=True)
    config=directory/('bypasser-'+secrets.token_hex(16)+'.cfg')
    loader=directory/'BOOTX64.EFI'
    uuid=subprocess.check_output(['blkid','-s','UUID','-o','value',directory/'state-partition.raw'],text=True).strip()
    assert len(uuid)==36
    config.write_text((ROOT/'tests/slot-grub.cfg').read_text().replace('STATE_UUID',uuid))
    subprocess.run(['grub-script-check',config],check=True)
    subprocess.run([ROOT/'security/make-efi.sh',config.name,loader],check=True)
    subprocess.run(['mcopy','-i',esp,loader,config,'::/EFI/BOOT/'],check=True)
    for label,payload in roots.items():
        for name,target in [('linux','linux'+label),('root.gz','root'+label+'.gz')]:
            subprocess.run(['mcopy','-i',esp,payload/name,'::/EFI/BOOT/'+target],check=True)
    shutil.copyfile('/usr/share/OVMF/OVMF_VARS_4M.fd',directory/'vars.fd')
    return disk


def prepare_overlay(store,password):
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        # Install exactly once. No host mutation of boot media between boots.
        policy=(ROOT/'root/usr/lib/bypasser/boot_slots.py').read_text()
        pins={entry['slot']:entry['revision'] for entry in (a,b)}
        (tmp/'selector.py').write_text('__name__="selector"\n'+policy+
            f"\nimport sys\nprint(json.dumps(select_root(Path('/mnt/private'),{pins!r},sys.argv[1]),sort_keys=True))\n")
        manifest=hashlib.sha256((roots[b['slot']].parent/'SHA512SUMS').read_bytes()).hexdigest()
        (tmp/'slot-map').write_text(json.dumps(dict(verified=pins,candidate=b,candidate_manifest=manifest)))
        shutil.copyfile(ROOT/'root/usr/lib/bypasser/recovery.py',tmp/'recovery.py')
        shutil.copyfile(ROOT/'root/usr/lib/bypasser/boot_slots.py',tmp/'boot_slots.py')
        init = tmp/'init'
        shutil.copyfile(ROOT/'tests/slot-init.sh',init)
        init.chmod(0o755)
        shutil.copyfile(ROOT/'tests/slot-home.py',tmp/'check-home.py')
        startup=(ROOT/'root/etc/start').read_text()
        # Simulate a missing firewall success receipt in the interrupted trial.
        # The packet filter itself stays installed in the networkless guest.
        startup+='\nif [ "$(cat /fixture-step)" = 1 ]; then rm -f /run/firewall-ready; fi\n'
        startup+=f"""
(
    for i in $(seq 240); do
        if [ -f /run/slot-confirmed ]; then
            echo '{nonce}' "$(cat /fixture-step)" >/dev/ttyS0
            exit 0
        fi
        sleep 1
    done
) </dev/null >/dev/null 2>&1 &
"""
        (tmp/'slot-start').write_text(startup)
        (tmp/'slot-start').chmod(0o755)
        shutil.copyfile(store.parent/'slot-desk',tmp/'slot-desk')
        (tmp/'slot-desk').chmod(0o755)
        (tmp/'start-test').write_text(f"""#!/bin/sh
set -e
export PATH=/bin:/usr/bin:/sbin:/usr/sbin
/usr/bin/python3 -I /check-home.py "$(cat /fixture-step)"
exec /sbin/init
""")
        shutil.copyfile(store.parent/'slot-gate',tmp/'slot-gate')
        (tmp/'slot-gate').chmod(0o755)
        (tmp/'profile-key').write_bytes(profile_key)
        files = ['init','start-test','check-home.py','profile-key','slot-gate','slot-desk','slot-start','selector.py','slot-map','recovery.py','boot_slots.py']
        if upgrade:
            (tmp/'saved-tag').write_text('v'+new)
            shutil.copyfile(public,tmp/'release.pub')
            (tmp/'release.pub').chmod(0o644)
            files.extend(['saved-tag','release.pub'])
            for name in ('updater.py','update_manager.py'):
                shutil.copyfile(ROOT/'root/usr/lib/bypasser'/name,tmp/name)
                files.append(name)
        # Disposable credentials only; request a real change over gate's
        # signed-in channel before allowing this desktop to appear.
        (tmp/'change-test').write_text(f"""#!/usr/bin/python3 -I
import os, socket
channel=socket.socket(fileno=3)
channel.sendall(bytes([0,80])+b'{password}'+bytes([0])+b'{replacement}'+bytes([0]))
if channel.recv(1)!=bytes([0]):
    raise SystemExit(1)
channel.detach()
os.execv('/bin/real-workspace',['workspace'])
""")
        (tmp/'change-test').chmod(0o755)
        files.append('change-test')
        hashed = subprocess.check_output(['openssl','passwd','-6','-stdin'],input=password+'\n',text=True).strip()
        (tmp/'initial-shadow').write_text(f'alex:{hashed}:0:0:99999:7:::\n')
        files.append('initial-shadow')
        extra = subprocess.check_output(['cpio','-o','-H','newc','--owner=0:0'],cwd=tmp,input=('\n'.join(files)+'\n').encode())
        ram = tmp/'ram.gz'
        ram.write_bytes(gzip.compress(extra))
        subprocess.run(['mcopy','-o','-i',str(efi)+'@@1048576',ram,'::/EFI/BOOT/test.gz'],check=True)


def boot(store,expected,step,password,interrupt=False):
    print('Expecting guest selection',expected,flush=True)
    payload=roots['A']
    receipt=f'{nonce} {step}'
    with tempfile.TemporaryDirectory() as work:
        tmp=Path(work)
        args = ['qemu-system-x86_64','-m','4096','-cpu','max','-display','none','-vga','std',
                '-nic','none','-no-reboot','-qmp','stdio','-serial','file:'+str(tmp/'serial'),
                '-drive','if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd',
                '-drive',f'if=pflash,format=raw,file={store.parent}/vars.fd',
                '-drive',f'file={efi},format=raw,if=none,id=esp',
                '-device','virtio-blk-pci,drive=esp,serial=BypasserStateTest,bootindex=1',
                '-drive',f'file={payload}/system.sfs,if=none,id=system,format=raw,readonly=on',
                '-device','virtio-blk-pci,drive=system,serial=BypasserSystemA',
                '-drive',f"file={roots['B']}/system.sfs,if=none,id=trial,format=raw,readonly=on",
                '-device','virtio-blk-pci,drive=trial,serial=BypasserSystemB',
                '-drive',f'file={store.parent}/profile.raw,if=none,id=profile,format=raw',
                '-device','virtio-blk-pci,drive=profile,serial=BypasserProfileTest',
                ]
        if upgrade:
            args.extend(['-drive',f'file={store.parent}/saved.raw,if=none,id=saved,format=raw,readonly=on',
                         '-device','virtio-blk-pci,drive=saved,serial=BypasserSavedTest'])
        with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=0) as vm:
            try:
                read_reply(vm)
                command(vm,'qmp_capabilities')
                if step==-1:
                    assert vm.wait(timeout=150)==0
                    assert 'INTERRUPTED BEFORE SELECTION' in (tmp/'serial').read_text(errors='replace')
                    print('Trial lost before state selection; next boot must use A.',flush=True)
                    return
                wait_screen(vm,tmp/'signin.ppm','ce1028',180,surface='151518')
                type_line(vm,password)
                wait_screen(vm,tmp/'desktop.ppm','ce1028',45)
                deadline=time.monotonic()+(5 if interrupt else 30)
                while receipt not in (tmp/'serial').read_text(errors='replace').splitlines():
                    if time.monotonic()>=deadline or vm.poll() is not None:
                        break
                    time.sleep(.25)
                healthy=receipt in (tmp/'serial').read_text(errors='replace').splitlines()
                if 'Selected '+json.dumps(expected,sort_keys=True) not in (tmp/'serial').read_text(errors='replace').splitlines():
                    raise RuntimeError('Unexpected root selection')
                if interrupt:
                    assert not healthy and vm.poll() is None
                    print('Unhealthy desktop not confirmed; simulating power loss',flush=True)
                elif not healthy or vm.poll() is not None:
                    raise RuntimeError('Missing guest health receipt')
                if step in (0,2,3):
                    schedule(vm,tmp,'RESTORE' if step==3 else 'INSTALL',password,restart=step in (2,3),saved=upgrade and step==2)
                if step==0:
                    schedule(vm,tmp,'CANCEL',password)
                    schedule(vm,tmp,'INSTALL',password,restart=True)

            except Exception as exc:
                serial=(tmp/'serial').read_text(errors='replace')
                tail=serial.split('Kernel panic')[0][-220:].replace('\n',' | ')
                raise RuntimeError(f'Step {step}: {exc}: '+tail) from None
            finally:
                if vm.poll() is None:
                    vm.kill()
        # Inspect a copy. The next guest must replay its own journal.
        partition=store.parent/'state-partition.raw'
        with efi.open('rb') as source:
            source.seek(1024**3)
            partition.write_bytes(source.read(32*1024**2))
        volume_copy=partition
        # Read the actual guest transaction after QEMU closes its disk. The
        # controller must never create the successful confirmation itself.
        # QEMU was powered off without unmounting. debugfs does not replay
        # committed ext4 journal entries, unlike the next kernel mount.
        subprocess.run(['/usr/sbin/e2fsck','-E','journal_only','-p',volume_copy],check=True)
        raw=subprocess.check_output(['/usr/sbin/debugfs','-R','cat /private/slots.json',volume_copy])
        result=json.loads(raw)
        slots.validate(result)
        env=subprocess.check_output(['/usr/sbin/debugfs','-R','cat /private/grubenv',volume_copy])
        assert env.startswith(slots.boot_record(result).rstrip(b'#')),env[:100]
        assert result['phase']==['ready','started','ready','ready','stable'][step],result
        assert result['active']==(b if step==3 else a),result
        assert result['trial']==[b,b,b,a,None][step],result
        assert result['restoring']==(step==3),result
        assert result['previous']==(b if step==4 else None),result


with tempfile.TemporaryDirectory() as work:
    store = Path(work)/'slots'
    store.mkdir(mode=0o700)
    key = Path(work)/'test-key'
    public = Path(work)/'test-key.pub'
    subprocess.run([sys.executable,'-I',ROOT/'security/sign.py','generate',key],check=True)
    a = fixture(store,'A',ROOT/'out/baseline',key)
    old=json.loads((ROOT/'out/baseline/release.json').read_bytes())['version']
    new=json.loads((ROOT/'out/release.json').read_bytes())['version']
    upgrade=updater.version(new)>updater.version(old)
    if not upgrade and new!=old:
        raise ValueError('Refusing a downgrade')
    b = stage_upgrade(store,ROOT/'out',old,new) if upgrade else fixture(store,'B',ROOT/'out',key)
    subprocess.run(['gcc','-static','-Os','-DACCOUNT_DIR="/accounts"',ROOT/'gate.c','-lcrypt',
                    '-o',store.parent/'slot-gate'],check=True)
    subprocess.run(['gcc','-static','-Os',ROOT/'desk.c','-o',store.parent/'slot-desk'],cwd=ROOT,check=True)
    with (store.parent/'profile.raw').open('xb') as disk:
        disk.truncate(256*1024**2)
    profile_key=secrets.token_bytes(32)
    replacement=secrets.token_hex(10)
    password=secrets.token_hex(10)
    roots={entry['slot']:slot_store.verified_payload(store,public,entry)[1] for entry in (a,b)}
    private=store.parent/'tree/private'
    private.mkdir(parents=True,mode=0o700)
    slots.transact(private,'init',a)
    slots.transact(private,'arm',b)
    slots.publish_boot_record(private,slots.transact(private,'status'))
    (private/'fixture-step').write_text('early')
    partition=store.parent/'state-partition.raw'
    subprocess.run(['mkfs.ext4','-q','-F','-O','^metadata_csum_seed,^orphan_file','-d',private.parent,partition,'32M'],check=True)
    efi=firmware(store.parent,roots)
    nonce='DESKTOP-HEALTH '+secrets.token_hex(16)
    prepare_overlay(store,password)
    boot(store,b,-1,password)
    boot(store,a,0,password)
    boot(store,b,1,password,interrupt=True)
    boot(store,a,2,replacement)
    boot(store,b,3,replacement)
    boot(store,a,4,replacement)
    print('Guest selection, interrupted trial, fallback, confirmation and rollback passed.')
