"""Opt-in ext4 installed-image slots. No disk discovery or device writes.

GRUB reads plain ext4; LUKS uses a pinned boot pair and selects after unlock.
This prototype
trusts the local boot partition; it is not a substitute for verified boot.
"""
import json
import os
from pathlib import Path
import pwd
import re
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import boot_slots as slots
import slot_store
import updater

STATE=Path('/boot-state/private')


def publish(path,info,mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        try:
            stream.write(json.dumps(info,sort_keys=True).encode())
            os.fchmod(stream.fileno(),mode)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(stream.name,path)
        finally:
            Path(stream.name).unlink(missing_ok=True)
    slot_store.sync_dir(path.parent)


def provision(root,revision):
    initial=slots.image('A',revision)
    folder=root/'boot-state/private'
    folder.mkdir(parents=True,mode=0o700)
    publish(folder/'original.json',initial)
    slots.transact(folder,'init',initial)
    slots.publish_boot_record(folder,slots.transact(folder,'status'))
    return initial


def name(entry):
    slots.image(**entry)
    return entry['slot']+'-'+entry['revision']


def select(folder,kernel):
    original=slots.image(**slots.trusted_json(folder/'original.json'))
    state=slots.transact(folder,'status')
    shared=(folder/'shared.sha256').is_file()
    if shared!=(kernel=='shared'):
        raise ValueError('Unexpected boot protocol')
    if shared:
        kernel=None
    elif kernel not in ('A','B'):
        raise ValueError('Unknown firmware selection')
    if not shared and state['phase']=='stable' and kernel!=state['active']['slot']:
        # Confirmation is committed before publication to firmware. If power
        # failed between those writes, repair the record but never pair this
        # stale kernel with the newly committed root.
        slots.publish_boot_record(folder,state)
        os.sync()
        raise ValueError('Boot record repaired; restart required')
    pins={}
    for entry in (state['active'],state['trial'],state['previous']):
        if entry is None:
            continue
        if entry!=original:
            snapshot=folder/name(entry)
            if not (snapshot/'payload/system.sfs').is_file():
                continue
        pins[entry['slot']]=entry['revision']
    selected=slots.select_root(folder,pins,kernel)
    if selected!=original:
        # Verify against the immutable reference re-extracted from the signed
        # snapshot. A failure must not continue with a mismatched kernel.
        slot_store.verified_payload(folder,updater.KEY,selected)
        layer=folder/('layer-'+name(selected))
        layer.mkdir(mode=0o700,exist_ok=True)
        for sub in ('upper','work'):
            (layer/sub).mkdir(mode=0o700,exist_ok=True)
        # OverlayFS takes the mounted root mode from upper. Keep its parent
        # private, but let signed-in users traverse / after privilege drop.
        (layer/"upper").chmod(0o755)
    publish(folder/'running.json',selected)
    publish(folder/'map.json',dict(verified=pins,installed=True))
    return 'original' if selected==original else name(selected)


def install(folder,running,expected):
    if (not re.fullmatch('[0-9a-f]{64}',expected) or not Path('/run/slot-confirmed').is_file()
            or os.path.lexists('/run/recovery-mode') or os.path.lexists('/home/.bypasser-profiles/pending')):
        raise ValueError('Installation unavailable')
    owner=pwd.getpwuid(1000)
    if owner.pw_dir!='/home/'+owner.pw_name or not re.fullmatch('[a-z][a-z0-9]{0,23}',owner.pw_name):
        raise ValueError('Invalid owner home')
    current=re.search(r'^VERSION_ID=(.+)$',updater.OS_INFO.read_text(),re.M)[1]
    fd=os.open(owner.pw_dir,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        target=slot_store.stage_saved(folder,fd,1000,updater.KEY,running,current,None,manifest_id=expected)
    finally:
        os.close(fd)
    pins={item['slot']:item['revision'] for item in (running,target)}
    # This only republishes an already-stable active identity; the trial must
    # remain unconfirmed until the next boot's authenticated desktop.
    slots.manage(folder,running,pins,None,'refresh',installed=True)


if __name__=='__main__':
    if os.geteuid()!=0:
        raise SystemExit(1)
    if len(sys.argv)==4 and sys.argv[1]=='init':
        # The installer deliberately keeps the target noexec. Run Python
        # from live media and constrain writes to its private mount instead.
        root=Path(sys.argv[3])
        if (not re.fullmatch(r'/run/setup\.[A-Za-z0-9]+/system',str(root)) or
                root.resolve()!=root or not root.is_mount() or not (root/'etc/installed').is_file()
                or not Path('/live/system.sfs').is_file() or os.path.lexists(root/'boot-state')):
            raise SystemExit(1)
        provision(root,sys.argv[2])
        raise SystemExit(0)
    if len(sys.argv)!=3:
        raise SystemExit(1)
    action,value=sys.argv[1:]
    if action=='boot':
        print(select(STATE,value))
    elif action=='install':
        try:
            install(STATE,slots.image(**slots.trusted_json(Path('/etc/bypasser-running-slot'))),value)
        except Exception as exc:
            # The VM harness opts in on its private test disk. Record no paths,
            # exception messages, credentials, or arbitrary input on serial.
            if (STATE/'vm-diagnostic').is_file():
                import traceback
                frames=traceback.extract_tb(exc.__traceback__)
                lines=','.join(str(frame.lineno) for frame in frames[-6:])
                with open('/dev/ttyS0','w') as serial:
                    print('SLOT-ERROR',type(exc).__name__,getattr(exc,'errno',None),lines,file=serial)
            raise
    else:
        raise SystemExit(1)
