"""Exercise the graphical installer and UEFI reboot on a disposable GPT file only."""
from contextlib import contextmanager
from pathlib import Path
import secrets
import os
import shutil
import subprocess
import tempfile
import time

from boot import command, read_reply, send, wait_screen

OUT = Path(__file__).resolve().parents[1] / 'out'
MIB = 1024**2
BUS = os.environ.get('INSTALL_BUS') or 'virtio'
DRIVE = {'virtio':'vda','nvme':'nvme0n1','sata':'sda'}[BUS]
PREFIX = DRIVE+('p' if BUS=='nvme' else '')


def prepare(disk, blank=False):
    # Exactly one new sparse regular file. No loop devices, host mounts or sudo.
    size=16384 if os.environ.get('BYPASSER_DUAL_ROOT')=='true' else 9216
    with disk.open('xb') as output:
        output.truncate((size+2048)*MIB)
    if blank:
        return
    subprocess.run(['sgdisk', '-n', '1:2048:+1536M', '-t', '1:ef00',
                    '-n', f'2:3147776:+{size}M', '-t', '2:8300', str(disk)], check=True)
    subprocess.run(['mkfs.fat','-F','32','--offset=2048',str(disk),str(1536*1024)],check=True)
    subprocess.run(['mkfs.ext4','-q','-F','-b','4096','-E',f'offset={1537*MIB},nodiscard',
                    str(disk),str(size*256)],check=True)
    subprocess.run(['sgdisk','-v',str(disk)],check=True)


@contextmanager
def machine(disk, live, secure=False):
    args = ['qemu-system-x86_64','-m','4096','-display','none','-vga','std',
            '-nic','none','-serial','none','-qmp','stdio','-no-reboot']
    if not live and os.environ.get('BYPASSER_DUAL_ROOT')=='true':
        args[args.index('-serial')+1]='file:'+str(disk.parent/'diagnostic')
    if BUS=='virtio':
        args += ['-drive',f'file={disk},format=raw,if=virtio']
    else:
        args += ['-drive',f'file={disk},format=raw,if=none,id=testing']
        if BUS=='nvme':
            args += ['-device','nvme,drive=testing,serial=BypasserVM']
        else:
            args += ['-device','ich9-ahci,id=testingahci','-device','ide-hd,drive=testing,bus=testingahci.0']
    if live:
        args += ['-boot','d','-cdrom',str(OUT/'bypasser.iso')]
        if BUS!='virtio':
            # Boot the exact ISO kernel and initramfs with explicit native disk opt-in.
            kernel, ram = disk.parent/'linux', disk.parent/'root.gz'
            subprocess.run(['xorriso','-osirrox','on','-indev',OUT/'bypasser.iso',
                            '-extract','/boot/linux',kernel,'-extract','/boot/root.gz',ram],check=True)
            args += ['-kernel',str(kernel),'-initrd',str(ram),'-append',
                     'quiet bypasser.desktop=1 bypasser.native-disks=1']
    else:
        firmware = Path('/usr/share/OVMF')
        variables = disk.parent/'variables.fd'
        if secure:
            code = firmware/'OVMF_CODE_4M.secboot.fd'
            args += ['-machine','q35,smm=on','-global','driver=cfi.pflash01,property=secure,value=on']
        else:
            code = firmware/'OVMF_CODE_4M.fd'
            shutil.copyfile(firmware/'OVMF_VARS_4M.fd',variables)
        args += ['-drive',f'if=pflash,format=raw,readonly=on,file={code}',
                 '-drive',f'if=pflash,format=raw,file={variables}']
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,text=True) as vm:
        try:
            read_reply(vm)
            command(vm,'qmp_capabilities')
            vm.diagnostic=disk.parent/'diagnostic'
            yield vm
        finally:
            if vm.poll() is None:
                vm.kill()


def type_line(vm, text):
    for c in text:
        keys = ['spc'] if c==' ' else ['shift',c.lower()] if c.isupper() else [c]
        send(vm,*keys)
    send(vm,'ret')
    time.sleep(.8)


def note_visible(vm, path, expected):
    # Enlarge the framebuffer without OCR dependencies beyond tesseract itself.
    # Require the actual text, not just the generic Notes window or desktop.
    deadline=time.monotonic()+25
    text=''
    while time.monotonic()<deadline:
        command(vm,'screendump',filename=str(path))
        magic,size,maxval,pixels=path.read_bytes().split(b'\n',3)
        w,h=map(int,size.split())
        if magic!=b'P6' or maxval!=b'255' or len(pixels)!=w*h*3:
            raise RuntimeError('Unexpected Notes framebuffer')
        enlarged=path.with_name(path.stem+'-large.ppm')
        with enlarged.open('wb') as out:
            out.write(f'P6\n{w*2} {h*2}\n255\n'.encode())
            for y in range(h):
                row=pixels[y*w*3:(y+1)*w*3]
                row=b''.join(row[x:x+3]*2 for x in range(0,len(row),3))
                out.write(row*2)
        text=subprocess.run(['tesseract',str(enlarged),'stdout','--psm','6'],
                            capture_output=True,text=True,timeout=15).stdout
        if expected in text.lower():
            return
        time.sleep(1)
    raise RuntimeError(f'Notes text not visible: {text[-600:]!r}')


def power_off_signin(vm):
    # The sign-in screen exposes Power off as a mouse target, not a keyboard
    # shortcut. Move the default-speed PS/2 pointer from a known corner.
    frame=OUT/'signed-out.ppm'
    command(vm,'screendump',filename=str(frame))
    w,h=map(int,frame.read_bytes().split(b'\n',3)[1].split())
    def move(dx,dy):
        command(vm,'input-send-event',events=[
            {'type':'rel','data':{'axis':'x','value':dx}},
            {'type':'rel','data':{'axis':'y','value':dy}}])
        time.sleep(.04)
    for _ in range(max(w,h)//80+3):
        move(-80,-80)
    x=w//2+80
    y=(h-346)//2+(36 if h>=530 else 0)+310
    while x or y:
        dx=min(80,x); dy=min(80,y)
        move(dx,dy); x-=dx; y-=dy
    for down in (True,False):
        command(vm,'input-send-event',events=[{'type':'btn','data':{'down':down,'button':'left'}}])
        time.sleep(.2)
    if vm.wait(timeout=90)!=0:
        raise RuntimeError('Power off failed')
    print('Sign-in Power off completed.',flush=True)


def console_text(vm, name, expected, timeout=90):
    """Wait for text in the real VGA console; screenshots remain diagnostic."""
    import re
    path=OUT/(name+'.ppm')
    deadline=time.monotonic()+timeout
    text=''
    while time.monotonic()<deadline:
        command(vm,'screendump',filename=str(path))
        text=subprocess.run(['tesseract',str(path),'stdout','--psm','6'],
                            capture_output=True,text=True,timeout=10).stdout.lower()
        if re.search(expected,text):
            print('Console reached:',name,flush=True)
            return text
        time.sleep(.25)
    print('Console tail:', repr(text[-320:]), flush=True)
    raise RuntimeError(f'Console did not reach {name}: {text[-160:]!r}')


def console_line(vm, text):
    # The limited command alphabet deliberately excludes shell interpolation
    # from test data; commands below use only fixed strings.
    symbols={' ':'spc','-':'minus','.':'dot','/':'slash',';':'semicolon',"'":'apostrophe'}
    for c in text:
        if c in symbols:
            send(vm,symbols[c])
        elif c in '&|$()>':
            send(vm,'shift',{'&':'7','|':'backslash','$':'4','(':'9',')':'0','>':'dot'}[c])
        elif c.isascii() and c.isupper():
            send(vm,'shift',c.lower())
        elif c.isascii() and (c.islower() or c.isdigit()):
            send(vm,c)
        else:
            raise ValueError('Unsupported console key')
    send(vm,'ret')


def select_grub_recovery(vm):
    # Pause the virtual clock while OCR runs. Otherwise the 4-second GRUB
    # timeout can expire during screenshot processing on a slow CI runner.
    path=OUT/'grub-recovery.ppm'
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        command(vm,'stop')
        try:
            command(vm,'screendump',filename=str(path))
            text=subprocess.run(['tesseract',str(path),'stdout','--psm','6'],
                                capture_output=True,text=True,timeout=10).stdout.lower()
        finally:
            command(vm,'cont')
        if 'recovery console' in text:
            send(vm,'down')
            send(vm,'ret')
            print('Selected GRUB recovery.',flush=True)
            return
        time.sleep(.1)
    raise RuntimeError('GRUB recovery entry was not observed before timeout')


def recovery_roundtrip(disk, password, key=None):
    with machine(disk,False) as vm:
        # The ordinary GRUB menu expires after four seconds; select only after
        # detecting its recovery entry rather than sending keys during firmware.
        select_grub_recovery(vm)
        if key:
            unlock(vm,key)
        console_text(vm,'recovery-entry','type poweroff',180)
        send(vm,'ret')
        console_text(vm,'recovery-login','login:',40)
        type_line(vm,'alex')
        console_text(vm,'recovery-password',r'pass[wu]ord:',40)
        type_line(vm,password)
        console_text(vm,'recovery-shell','signed.in user console',45)
        console_line(vm,'id -u')
        console_text(vm,'recovery-uid',r'\b1000\b',30)
        # Provision an isolated test preference; a fresh installation need not
        # have created a desktop settings file yet.
        console_line(vm,'echo recovervalue > .bypasser-desktop')
        console_line(vm,'clear')
        console_line(vm,'recover-desktop reset')
        console_text(vm,'recovery-reset',r'(?m)^\s*sa[vy]ed[-_]',45)
        console_line(vm,"test -f .bypasser-desktop || echo 12''345")
        console_text(vm,'recovery-reset-check',r'(?m)^\s*12345\s*$',30)
        console_line(vm,'clear')
        console_line(vm,'recover-desktop restore $(recover-desktop list)')
        console_text(vm,'recovery-restore',r'(?m)^\s*sa[vy]ed[-_]',45)
        console_line(vm,"grep -q recovervalue .bypasser-desktop && echo 67''890")
        console_text(vm,'recovery-restore-check',r'(?m)^\s*67890\s*$',30)
        console_line(vm,"grep -q persistence Documents/Notes.txt && echo 98''765")
        console_text(vm,'recovery-document',r'(?m)^\s*98765\s*$',30)
        console_line(vm,'exit')
        console_text(vm,'recovery-exit',r'type po[wu]eroff',45)
        console_line(vm,'poweroff')
        if vm.wait(timeout=90)!=0:
            raise RuntimeError('Recovery power off failed')
    print('GRUB recovery console: authenticated user reset, restore and document preservation passed.',flush=True)


def title_matches(frame, title):
    # Match the text against the actual desktop font, not OCR guesses about
    # similarly worded prompts. Only check the label, never the input region.
    magic, size, maxval, pixels = frame.split(b'\n', 3)
    w, h = map(int, size.split())
    if magic!=b'P6' or maxval!=b'255' or w<480 or h<400:
        return False
    wide = w>=768 and h>=480 and title not in ('Account password','Install system','Restore system','Cancel system','Change scheduled','Change cancelled','Add standard user','Verify owner','New user password','Confirm password','User added','Factory reset','Confirm reset','Owner password','Reset scheduled','Verification failed','Installation unavailable','Request failed','Restart needed')
    left = (w-456)//2 + (106 if wide else 0) + 20
    top = (h-350)//2 + 62
    region = 399
    if title in ('Update Manager', 'App restore', 'GitHub updates','System versions','Desktop backups','Local users','Profile recovery'):
        left = (w-(660 if w>=700 else 456))//2 + 20
        top = (h-374)//2 + (66 if title=='GitHub updates' else 62 if title in ('Desktop backups','Profile recovery') else 59)
        region = 360 if title in ('Desktop backups','System versions','Profile recovery') else 275
    if title in ('Task Manager','Resource Monitor','Event Viewer','Device Manager','Device properties','Troubleshooting','Services Manager','Service details','Run once'):
        left=(w-(660 if w>=700 else 456))//2+20
        top=(h-374)//2+60
    if title in ('Resource Monitor','Event Viewer','Device Manager','Services Manager') and w>=700 and h>=480:
        left=(w-(860 if w>940 else w-64))//2+76
        top=(h-(540 if h>620 else h-64))//2+14
        region=355
    if title=='Task Manager':
        left=(w-(1120 if w>1160 else w-32))//2+54
        top=(h-(640 if h>680 else max(400,h-16)))//2+9
        region=255
    atlas = (OUT.parent/'ui.bin').read_bytes()
    expected = set()
    x = 0
    for ch in title:
        pos = 95*321 + (ord(ch)-32)*1281
        for i,alpha in enumerate(atlas[pos+1:pos+1281]):
            if alpha>=128:
                expected.add((x+i%32,i//32))
        x += atlas[pos]
    observed = set()
    for row in range(40):
        offset = ((top+row)*w + left)*3
        for col,green in enumerate(pixels[offset+1:offset+region*3:3]):
            if green>=135:
                observed.add((col,row))
    return len(expected ^ observed) < len(expected)*.06


def panel(vm, title, timeout=25):
    path=OUT/'wizard.ppm'
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        command(vm,'screendump',filename=str(path))
        frame=path.read_bytes()
        if title_matches(frame,title):
            print('Reached:',title,flush=True)
            return
        if title_matches(frame,'Setup stopped'):
            break
        time.sleep(1)
    text=subprocess.run(['tesseract',str(path),'stdout','--psm','6'],
                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=10).stdout
    raise RuntimeError(f'Expected {title}: {text[-450:]!r}')


def unlock(vm, key):
    deadline=time.monotonic()+180
    path=OUT/'unlock.ppm'
    text=''
    rejected=False
    while time.monotonic()<deadline:
        command(vm,'screendump',filename=str(path))
        text=subprocess.run(['tesseract',str(path),'stdout','--psm','6'],
                            capture_output=True,text=True,timeout=10).stdout.lower()
        if rejected:
            if 'no key available' in text or 'incorrect passphrase' in text:
                print('Incorrect disk password rejected; retrying.',flush=True)
                time.sleep(1)
                type_line(vm,key)
                return
        elif 'passphrase' in text or 'unlock encrypted' in text:
            time.sleep(1)
            # Negative test on the new disposable fixture only. Wait for an
            # explicit refusal, not just the old prompt, before entering the key.
            type_line(vm,'wrongfixturepassword')
            rejected=True
        if 'unavailable' in text:
            break
        time.sleep(2)
    step='password rejection' if rejected else 'unlock prompt'
    raise RuntimeError(f'No encrypted boot {step}: {text[-500:]!r}')


def restart(vm,action,password,timeout):
    send(vm,'2')
    panel(vm,action+' system')
    type_line(vm,action.upper()+' RESTART')
    panel(vm,'Account password')
    type_line(vm,password)
    deadline=time.monotonic()+timeout
    next_frame=time.monotonic()+5
    while vm.poll() is None:
        if time.monotonic()>=next_frame:
            next_frame=time.monotonic()+15
            path=OUT/'wizard.ppm'
            command(vm,'screendump',filename=str(path))
            frame=path.read_bytes()
            for title in ('Request failed','Restart needed','Change scheduled'):
                if title_matches(frame,title):
                    raise RuntimeError(action+': '+title)
        if vm.diagnostic.exists():
            for line in vm.diagnostic.read_text(errors='ignore').splitlines():
                if 'SLOT-ERROR ' in line:
                    raise RuntimeError('SLOT-ERROR '+line.split('SLOT-ERROR ',1)[1][:100])
        if time.monotonic()>deadline:
            raise RuntimeError('No restart after '+action)
        try:
            vm.wait(timeout=2)
        except subprocess.TimeoutExpired:
            continue
    if vm.returncode!=0:
        raise RuntimeError('Unexpected VM shutdown')
    import json
    events=[json.loads(line) for line in vm.stdout]
    assert any(e.get('event')=='SHUTDOWN' and e['data']['reason']=='guest-reset' for e in events)


def check_upgrade(disk,password,second,key):
    with machine(disk,False) as vm:
        if key:
            unlock(vm,key)
        wait_screen(vm,OUT/'trial-login.ppm','ce1028',900,surface='151518')
        type_line(vm,password)
        wait_screen(vm,OUT/'trial.ppm','ce1028',60)
        send(vm,'7')
        time.sleep(.8)
        send(vm,'u')
        panel(vm,'Desktop backups')
        send(vm,'s')
        panel(vm,'System versions')
        # Restore is only offered after successful confirmation of B.
        restart(vm,'Restore',password,90)
    with machine(disk,False) as vm:
        if key:
            unlock(vm,key)
        wait_screen(vm,OUT/'restored-login.ppm','ce1028',180,surface='151518')
        send(vm,'tab')
        time.sleep(1)
        type_line(vm,second)
        wait_screen(vm,OUT/'restored.ppm','ce1028',60)
    print('Installed signed trial, confirmed, restored and signed in as second user.')


def main():
    recovery_test = os.environ.get('CHECK_RECOVERY')=='true'
    secure = os.environ.get('SECURE_INSTALL')=='true'
    if recovery_test and (secure or os.environ.get('CHECK_UPDATE_MANAGER')=='true' or os.environ.get('BYPASSER_DUAL_ROOT')=='true'):
        raise ValueError('Recovery test requires ordinary GRUB without factory-reset or UKI test')
    with tempfile.TemporaryDirectory() as folder:
        disk=Path(folder)/'test.raw'
        encrypted = os.environ.get('ENCRYPTED_INSTALL')=='true'
        prepare(disk,encrypted)
        key=secrets.token_hex(10)
        password=secrets.token_hex(8)
        with machine(disk,True) as vm:
            wait_screen(vm,OUT/'live.ppm','ce1028',360)
            send(vm,'j')
            if encrypted:
                panel(vm,'Blank disk')
                type_line(vm,DRIVE)
                wait_screen(vm,OUT/'protection.ppm','ce1028',15)
                send(vm,'e')
                for title,value in [('Disk password',key),('Repeat disk password',key),('Create partitions','PREPARE '+DRIVE)]:
                    panel(vm,title)
                    type_line(vm,value)
                panel(vm,'Prepare disk')
                send(vm,'ret')
                panel(vm,'Disk prepared',420)
                send(vm,'ret')
            for title,value in [('System',PREFIX+'2'),('EFI',PREFIX+'1')]:
                panel(vm,title)
                type_line(vm,value)
            if encrypted:
                panel(vm,'Unlock LUKS2')
                type_line(vm,key)
            for title,value in [('Account','alex'),
                                ('Password',password),('Confirm',password),('Review',f'INSTALL {PREFIX}2 {PREFIX}1')]:
                panel(vm,title,180 if title=='Account' else 25)
                type_line(vm,value)
            panel(vm,'Install')
            send(vm,'ret')
            panel(vm,'Installed',420)
            send(vm,'ret')
            wait_screen(vm,OUT/'return.ppm','ce1028',20)
            send(vm,'4')
            send(vm,'y')
            assert vm.wait(timeout=40)==0
        if os.environ.get('BYPASSER_DUAL_ROOT')=='true':
            from installed_upgrade import transfer
            transfer(disk,key if encrypted else None)
        if secure:
            subprocess.run([Path(__file__).with_name('secure-install.sh').resolve(),disk,
                            str(encrypted).lower()],check=True)
        with machine(disk,False,secure) as vm:
            if encrypted:
                unlock(vm,key)
            try:
                wait_screen(vm,OUT/'signin.ppm','ce1028',180,surface='151518')
            except TimeoutError as error:
                text=subprocess.run(['tesseract',str(OUT/'signin.ppm'),'stdout','--psm','6'],
                                    capture_output=True,text=True,timeout=10).stdout
                raise RuntimeError(f'Installed UEFI boot: {text[-500:]!r}') from error
            type_line(vm,password)
            wait_screen(vm,OUT/'installed.ppm','ce1028',40)
            # A distinct phrase must survive the documented graphical save,
            # sign-out, power-off and UEFI boot with the ISO detached.
            send(vm,'2')
            time.sleep(1)
            for c in 'bypasser persistence check':
                send(vm,'spc' if c==' ' else c)
            send(vm,'ctrl','s')
            note_visible(vm,OUT/'notes-before.ppm','bypasser persistence check')
            send(vm,'ctrl','bracket_right')
            send(vm,'4')
            send(vm,'y')
            wait_screen(vm,OUT/'signed-out.ppm','ce1028',30,surface='151518')
            power_off_signin(vm)
        with machine(disk,False,secure) as vm:
            if encrypted:
                unlock(vm,key)
            wait_screen(vm,OUT/'persistence-login.ppm','ce1028',180,surface='151518')
            type_line(vm,password)
            wait_screen(vm,OUT/'persistence-desktop.ppm','ce1028',40)
            send(vm,'2')
            note_visible(vm,OUT/'notes-after.ppm','bypasser persistence check')
            print('Notes graphical save survived sign-out, power-off and UEFI boot.',flush=True)
            send(vm,'ctrl','bracket_right')
            if os.environ.get('CHECK_UPDATE_MANAGER') == 'true':
                if os.environ.get('CHECK_SESSION_TOOLS')=='true':
                    for tool in ('Task Manager','Resource Monitor','Event Viewer'):
                        send(vm,'ctrl','spc')
                        type_line(vm,tool.lower())
                        panel(vm,tool,45)
                        if tool=='Task Manager':
                            # The aggregate graphs should gain samples while the
                            # same window remains open, without a Refresh key.
                            send(vm,'a')
                            panel(vm,tool,45)
                            time.sleep(5)
                            graph=OUT/'task-live.ppm'
                            command(vm,'screendump',filename=str(graph))
                            magic,size,maxval,pixels=graph.read_bytes().split(b'\n',3)
                            w,h=map(int,size.split())
                            assert magic==b'P6' and maxval==b'255'
                            tw=1120 if w>1160 else w-32
                            th=640 if h>680 else max(400,h-16)
                            x=(w-tw)//2; y=(h-th)//2
                            side=176 if tw>=850 else 0
                            left=x+side+22; right=x+tw-22
                            gh=48 if th>=560 else 24
                            for i,color in enumerate((bytes.fromhex('69ccff'),bytes.fromhex('bd97ff'))):
                                top=y+110+i*(th-120)//2+42
                                count=sum(pixels[(row*w+col)*3:(row*w+col)*3+3]==color
                                          for row in range(top,top+gh)
                                          for col in range(left,right))
                                if count<4:
                                    raise RuntimeError(f'Task live graph {i} did not accumulate samples: {count}')
                            send(vm,'p')
                            panel(vm,tool,45)
                        send(vm,'esc')
                        wait_screen(vm,OUT/'tools-return.ppm','ce1028',15)
                    # Device Manager properties are read-only; the QEMU PCI
                    # inventory makes this deterministic and needs no hardware.
                    send(vm,'ctrl','spc')
                    type_line(vm,'device manager')
                    panel(vm,'Device Manager',45)
                    send(vm,'d')
                    panel(vm,'Device properties',45)
                    send(vm,'s')
                    panel(vm,'Troubleshooting')
                    send(vm,'esc')
                    panel(vm,'Device properties')
                    send(vm,'esc')
                    panel(vm,'Device Manager')
                    send(vm,'esc')
                    wait_screen(vm,OUT/'tools-return.ppm','ce1028',15)
                    send(vm,'ctrl','spc')
                    type_line(vm,'services manager')
                    panel(vm,'Services Manager',45)
                    # Run the first cooperating session job, then confirm its
                    # historical return appears in the real graphical details.
                    send(vm,'g')
                    panel(vm,'Run once')
                    send(vm,'s')
                    note_visible(vm,OUT/'service-completed.ppm','completed')
                    send(vm,'esc')
                    panel(vm,'Services Manager')
                    send(vm,'d')
                    panel(vm,'Service details')
                    note_visible(vm,OUT/'service-last-return.ppm','returned')
                    send(vm,'shift','dot')
                    panel(vm,'Service details')
                    send(vm,'esc')
                    panel(vm,'Services Manager')
                    send(vm,'esc')
                    wait_screen(vm,OUT/'tools-return.ppm','ce1028',15)
                send(vm,'ctrl','spc')
                type_line(vm,'update manager')
                panel(vm,'Update Manager',45)
                send(vm,'p')
                panel(vm,'App restore')
                send(vm,'b')
                panel(vm,'Update Manager')
                send(vm,'g')
                panel(vm,'GitHub updates')
                send(vm,'esc')
                panel(vm,'Update Manager')
                send(vm,'esc')
                time.sleep(1)
                second=secrets.token_hex(8)
                send(vm,'7')
                send(vm,'shift','n')
                panel(vm,'Local users')
                send(vm,'n')
                for title,value in [('Add standard user','sam'),('Verify owner',password),
                                    ('New user password',second),('Confirm password',second)]:
                    panel(vm,title)
                    type_line(vm,value)
                panel(vm,'User added',60)
                send(vm,'ret')
                panel(vm,'Local users')
                send(vm,'esc')
                time.sleep(1)
                send(vm,'4')
                send(vm,'y')
                wait_screen(vm,OUT/'signed-out.ppm','ce1028',30,surface='151518')
                send(vm,'tab')
                time.sleep(1)
                type_line(vm,second)
                wait_screen(vm,OUT/'standard.ppm','ce1028',40)
            send(vm,'4')
            send(vm,'y')
            wait_screen(vm,OUT/'signed-out.ppm','ce1028',30,surface='151518')
            if recovery_test:
                power_off_signin(vm)
            if os.environ.get('BYPASSER_DUAL_ROOT')=='true':
                type_line(vm,password)
                wait_screen(vm,OUT/'owner.ppm','ce1028',40)
                send(vm,'7')
                time.sleep(.8)
                send(vm,'u')
                panel(vm,'Desktop backups')
                send(vm,'s')
                panel(vm,'System versions')
                print('Installed slot ledger confirmed after owner and standard logins.')
                send(vm,'esc')
                panel(vm,'Desktop backups')
                send(vm,'esc')
                time.sleep(1)
                send(vm,'ctrl','spc')
                type_line(vm,'update manager')
                panel(vm,'Update Manager',45)
                send(vm,'g')
                panel(vm,'GitHub updates')
                send(vm,'m')
                panel(vm,'System versions',480)
                restart(vm,'Install',password,900)
                check_upgrade(disk,password,second,key if encrypted else None)
                return
            if os.environ.get('CHECK_UPDATE_MANAGER')=='true':
                type_line(vm,password)
                wait_screen(vm,OUT/'owner.ppm','ce1028',40)
                send(vm,'7')
                time.sleep(.8)
                send(vm,'u')
                panel(vm,'Desktop backups')
                send(vm,'p')
                panel(vm,'Profile recovery')
                send(vm,'4')
                for title,value in [('Factory reset','BACKED UP'),('Confirm reset','FACTORY RESET'),
                                    ('Owner password',password)]:
                    panel(vm,title)
                    type_line(vm,value)
                panel(vm,'Reset scheduled',300)
                send(vm,'ret')
                panel(vm,'Desktop backups')
                send(vm,'esc')
                time.sleep(1)
                send(vm,'4')
                send(vm,'y')
                wait_screen(vm,OUT/'before-reset.ppm','ce1028',30,surface='151518')
        if recovery_test:
            recovery_roundtrip(disk,password,key if encrypted else None)
        if os.environ.get('CHECK_UPDATE_MANAGER')=='true':
            with machine(disk,False,secure) as vm:
                if encrypted:
                    unlock(vm,key)
                wait_screen(vm,OUT/'reset-login.ppm','ce1028',360,surface='151518')
                # Tab would select Sam if the old account database survived.
                send(vm,'tab')
                type_line(vm,password)
                wait_screen(vm,OUT/'reset-owner.ppm','ce1028',60)
                print('Factory reboot: owner retained, second user no longer selectable.')
    print('Graphical install, UEFI boot without ISO, account login and sign-out passed.')


if __name__=='__main__':
    main()
