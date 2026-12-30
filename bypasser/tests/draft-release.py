"""Offline fixture coverage for the development draft evidence gate."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import draft_release
import release

revision='a'*40
run_id='12345'
repository='example/fixture'
with tempfile.TemporaryDirectory() as temp:
    folder=Path(temp)
    (folder/'bypasser.iso').write_bytes(b'not an actual ISO')
    release.package(folder,revision)
    tag='v'+release.version()+'-dev.'+run_id
    run=dict(id=int(run_id),path='.github/workflows/live.yml',event='workflow_dispatch',
             status='completed',conclusion='success',head_sha=revision,run_attempt=1,
             head_repository=dict(full_name=repository))
    steps=[dict(name=name,conclusion='success') for name in (
        'Run ./bypasser/tests/ci-check.sh ./bypasser/build.sh',
        'Run ./bypasser/tests/ci-check.sh timeout 800 python3 bypasser/tests/boot.py',
        'Validate fresh installation and UEFI login')]
    steps.append(dict(name='Configure disposable dual-root build',conclusion='skipped'))
    entries=[dict(name=name,conclusion='success',steps=steps if name=='desktop' else [])
             for name in ('checks','desktop','efi','catalogue','sandbox')]
    jobs=dict(total_count=len(entries),jobs=entries)
    def check(r=run,j=jobs,f=folder,rid=run_id,rev=revision,t=tag,commit=revision,repo=repository):
        draft_release.validate(r,j,f,rid,rev,t,commit,repo)
    def reject(**kwargs):
        try:
            check(**kwargs)
        except (ValueError,OSError):
            return
        raise AssertionError('Unexpectedly accepted '+str(kwargs))
    check()
    reject(rid='12/../../')
    reject(rev='b'*40)
    reject(t='v'+release.version())
    reject(t=tag+';echo')
    reject(commit='b'*40)
    reject(repo='wrong/repository')
    for key,value in [('path','.github/workflows/other.yml'),('event','push'),('conclusion','failure'),
                      ('head_sha','b'*40),('run_attempt',True),('status','in_progress')]:
        other=deepcopy(run); other[key]=value; reject(r=other)
    for mutate in ('missing','failed','duplicate','incomplete','skipped-install','fixture-key','missing-step'):
        other=deepcopy(jobs)
        if mutate=='missing': other['jobs'].pop(0); other['total_count']-=1
        elif mutate=='failed': other['jobs'][0]['conclusion']='failure'
        elif mutate=='duplicate': other['jobs'].append(deepcopy(other['jobs'][0])); other['total_count']+=1
        elif mutate=='incomplete': other['total_count']+=1
        elif mutate=='skipped-install': other['jobs'][1]['steps'][2]['conclusion']='skipped'
        elif mutate=='fixture-key': other['jobs'][1]['steps'][3]['conclusion']='success'
        else: other['jobs'][1]['steps'].pop(3)
        reject(j=other)
    (folder/'bypasser.iso').write_bytes(b'changed')
    reject()
print('Unsigned development draft evidence gates passed.')
