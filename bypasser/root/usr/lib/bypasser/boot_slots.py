"""Two-slot boot policy. State belongs on persistent, administrator-only storage.

This is the transaction layer, not a bootloader or an image verifier. Callers
must authenticate both slots and independently identify the running image.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile


def image(slot, revision):
    if slot not in ('A', 'B') or not isinstance(revision, str) or not re.fullmatch('[0-9a-f]{40}', revision):
        raise ValueError('Invalid system slot or revision')
    return {'slot': slot, 'revision': revision}


def validate(state):
    if not isinstance(state, dict) or set(state) != {'active','previous','trial','phase','restoring'}:
        raise ValueError('Invalid slot record')
    if state['phase'] not in ('stable','ready','started'):
        raise ValueError('Invalid boot phase')
    if (state['phase']=='stable') != (state['trial'] is None):
        raise ValueError('Invalid trial state')
    if type(state['restoring']) is not bool or (state['restoring'] and state['phase']=='stable'):
        raise ValueError('Invalid restore marker')
    if state['active'] is None:
        raise ValueError('Missing known-good image')
    slots, revisions = set(), set()
    for entry in (state['active'],state['previous'],state['trial']):
        if entry is None:
            continue
        if not isinstance(entry,dict) or set(entry) != {'slot','revision'}:
            raise ValueError('Invalid slot entry')
        image(**entry)
        if entry['slot'] in slots or entry['revision'] in revisions:
            raise ValueError('Conflicting slots')
        slots.add(entry['slot'])
        revisions.add(entry['revision'])


def persist(folder, state):
    validate(state)
    dest = folder/'slots.json'
    with tempfile.NamedTemporaryFile(mode='w',dir=folder,delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(state, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
    fd = os.open(folder,os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def transact(folder, action, target=None):
    """Return selected image only after recording any change durably.

    Reserve before overwriting an inactive slot. Arm only after verifying its
    completed contents. A reset after boot selection consumes the sole try.
    """
    with locked(folder) as directory:
        return transition(directory, action, target)


@contextmanager
def locked(folder):
    folder = Path(folder)
    if folder.resolve()!=folder or folder.stat().st_uid!=os.geteuid() or folder.stat().st_mode & 0o077:
        raise ValueError('Private slot storage required')
    with (folder/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield folder


def transition(folder, action, target=None):
    """Caller must hold locked(folder) for the entire operation."""
    path = folder/'slots.json'
    if action=='init':
        if os.path.lexists(path):
            raise ValueError('Already initialized')
        state = dict(active=target,previous=None,trial=None,phase='stable',restoring=False)
        persist(folder,state)
        return target
    if path.is_symlink() or not path.is_file() or path.stat().st_size>2048:
        raise ValueError('Missing or unsafe slot record')
    state = json.loads(path.read_bytes())
    validate(state)
    active = state['active']
    if action=='status':
        return state
    if action=='boot':
        if state['phase']=='ready':
            state['phase']='started'
            persist(folder,state)
            return state['trial']
        if state['phase']=='started':
            state.update(phase='stable',trial=None,restoring=False,
                         previous=state['trial'] if state['restoring'] else None)
            persist(folder,state)
        return active
    if action=='confirm':
        if state['phase']!='started' or target!=state['trial']:
            raise ValueError('Not the running trial')
        state.update(active=target,previous=active,trial=None,phase='stable',restoring=False)
    elif action=='cancel' and state['phase']=='ready' and target==state['trial']:
        state.update(phase='stable',trial=None,restoring=False,
                         previous=state['trial'] if state['restoring'] else None)
    elif state['phase']!='stable' or target is None:
        raise ValueError('Invalid transition')
    elif action=='reserve' and target==active:
        state['previous']=None
    elif action=='arm' and state['previous'] is None:
        state.update(phase='ready',trial=target)
    elif action=='rollback' and target==state['previous']:
        state.update(phase='ready',trial=target,previous=None,restoring=True)
    else:
        raise ValueError('Invalid transition')
    persist(folder,state)
    return state['active']


def select_root(folder, verified, kernel=None):
    """Select only identities pinned by trusted boot, not the writable ledger.

    The caller must bind each label to its authenticated, read-only medium.
    Consume the trial before handing control to it, including a rejected trial.
    """
    with locked(folder) as directory:
        state=transition(directory,'status')
        active=state['active']
        if verified.get(active['slot'])!=active['revision']:
            raise ValueError('No verified fallback system')
        if kernel is not None:
            if kernel not in ('A','B'):
                raise ValueError('Unknown kernel slot')
            if state['phase']=='ready' and kernel==active['slot']:
                # GRUB consumed the trial before the trial kernel could mount
                # state, or publication was interrupted. Keep the safe root.
                transition(directory,'cancel',state['trial'])
                return active
            expected=state['trial'] if state['phase']=='ready' else active
            if kernel!=expected['slot']:
                raise ValueError('Kernel and root selection disagree')
        chosen=transition(directory,'boot')
        if verified.get(chosen['slot'])!=chosen['revision']:
            if state['phase']!='ready' or transition(directory,'boot')!=active:
                raise ValueError('Unverified system')
            if kernel is not None and kernel!=active['slot']:
                raise ValueError('Reboot required for the fallback kernel')
            return active
        return chosen


def confirm_healthy(folder, running, runtime=Path('/run')):
    """Called by the boot supervisor, using identity from verified early boot."""
    import stat
    with locked(folder) as directory:
        state=transition(directory,'status')
        if os.path.lexists(runtime/'recovery-mode'):
            raise ValueError('Recovery cannot confirm an update')
        for name in ('startup-complete','firewall-ready','desktop-ready'):
            marker=(runtime/name).lstat()
            if (not stat.S_ISREG(marker.st_mode) or marker.st_uid!=os.geteuid()
                    or marker.st_mode & 0o022 or marker.st_nlink!=1):
                raise ValueError('Invalid startup receipt')
        if state['phase']=='stable' and running==state['active']:
            return running
        return transition(directory,'confirm',running)


def offer(state, running, pins, candidate):
    """Derive actions from private state, never from a GUI-selected path."""
    if state['active']!=running or pins.get(running['slot'])!=running['revision']:
        raise ValueError('Running system changed')
    if state['phase']=='started':
        raise ValueError('Trial not confirmed')
    if state['phase']=='ready':
        return 'cancel',state['trial']
    prior=state['previous']
    if prior and pins.get(prior['slot'])==prior['revision']:
        return 'restore',prior
    if not prior and candidate and candidate['slot']!=running['slot'] and pins.get(candidate['slot'])==candidate['revision']:
        return 'install',candidate
    return 'none',None


def boot_record(state):
    """GRUB-compatible fixed-size environment. Never serialize user data."""
    validate(state)
    active=state['active']['slot']
    trial=state['trial']['slot'] if state['phase']=='ready' else 'none'
    return f'# GRUB Environment Block\nactive={active}\ntrial={trial}\n'.encode().ljust(1024,b'#')


def publish_boot_record(directory,state):
    data=boot_record(state)
    if (directory/'original.json').exists():
        original=image(**trusted_json(directory/'original.json'))
        paths={'A':'none','B':'none'}
        for item in (state['active'],state['trial'],state['previous']):
            if item is not None:
                slot=item['slot']
                paths[slot]='original' if item==original else slot+'-'+item['revision']
        data=(data.rstrip(b'#')+f"imageA={paths['A']}\nimageB={paths['B']}\n".encode()).ljust(1024,b'#')
    with tempfile.NamedTemporaryFile(dir=directory,delete=False) as stream:
        temp=Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temp,directory/'grubenv')
        finally:
            temp.unlink(missing_ok=True)
    fd=os.open(directory,os.O_DIRECTORY|os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def manage(folder, running, pins, candidate, action, runtime=Path('/run'), expected=None, manifest_id=None, installed=False):
    if action=='confirm':
        confirm_healthy(folder,running,runtime)
    with locked(folder) as directory:
        state=transition(directory,'status')
        choice,target=offer(state,running,pins,candidate)
        if expected is not None and (action!='install' or choice!='install' or
                not re.fullmatch('[0-9a-f]{64}',expected) or manifest_id!=expected):
            raise ValueError('Reviewed system changed')
        if action=='refresh' and (not installed or choice!='cancel' or not (runtime/'slot-confirmed').is_file()):
            raise ValueError('Missing staged trial')
        if action not in ('confirm','refresh'):
            if (action!=choice or choice=='none' or not (runtime/'slot-confirmed').is_file()
                    or os.path.lexists(runtime/'recovery-mode')):
                raise ValueError('Action unavailable')
            transition(directory,{'install':'arm','restore':'rollback','cancel':'cancel'}[choice],target)
            choice,target=offer(transition(directory,'status'),running,pins,candidate)
        publish_boot_record(directory,transition(directory,'status'))
        # GRUB reads ext4 without journal replay. Checkpoint the directory
        # entry and metadata before reporting that a change was scheduled.
        if os.geteuid()==0:
            os.sync()
        # Public summary is display-only. Recheck the private ledger on every request.
        with tempfile.NamedTemporaryFile(mode='w',dir=runtime,delete=False) as stream:
            json.dump(dict(running=running,choice=choice,target=target,installed=installed,
                           manifest_id=manifest_id if choice=='install' else None),stream)
            os.fchmod(stream.fileno(),0o644)
        os.replace(stream.name,runtime/'system-versions')


def trusted_json(path):
    info=path.lstat()
    if path.is_symlink() or not path.is_file() or info.st_uid or info.st_mode & 0o022 or info.st_size>1024:
        raise ValueError('Untrusted boot identity')
    return json.loads(path.read_bytes())


if __name__=='__main__':
    import sys
    if os.geteuid()!=0 or len(sys.argv)>3:
        raise SystemExit(1)
    running=image(**trusted_json(Path('/etc/bypasser-running-slot')))
    provision=trusted_json(Path('/etc/bypasser-slot-map'))
    pins=provision['verified']
    candidate=image(**provision['candidate']) if provision.get('candidate') else None
    action=sys.argv[1] if len(sys.argv)>=2 else 'confirm'
    installed=provision.get('installed') is True
    if installed and action=='install' and len(sys.argv)==3:
        os.execv("/usr/bin/python3",["/usr/bin/python3",'-I','/usr/lib/bypasser/installed_slots.py','install',sys.argv[2]])
    manage(Path('/boot-state/private'),running,pins,candidate,action,
           expected=sys.argv[2] if len(sys.argv)==3 else None, manifest_id=provision.get('candidate_manifest'),
           installed=installed)
