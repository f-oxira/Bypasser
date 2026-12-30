"""Validate evidence for an unsigned development release draft, not a publication."""
import argparse
import json
from pathlib import Path
import re

import release


def validate(run, jobs, folder, run_id, revision, tag, tag_commit, repository):
    if not re.fullmatch(r'[1-9][0-9]{0,19}', run_id):
        raise ValueError('Invalid run ID')
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Expected a full lowercase revision')
    if (not isinstance(run, dict) or type(run.get('id')) is not int
            or run['id'] != int(run_id) or run.get('path') != '.github/workflows/live.yml'
            or run.get('event') != 'workflow_dispatch' or run.get('status') != 'completed'
            or run.get('conclusion') != 'success' or run.get('head_sha') != revision
            or not isinstance(run.get('head_repository'), dict)
            or run['head_repository'].get('full_name') != repository
            or type(run.get('run_attempt')) is not int or run['run_attempt'] < 1):
        raise ValueError('Build run does not match the requested source and workflow')
    if (not isinstance(jobs, dict) or type(jobs.get('total_count')) is not int
            or not isinstance(jobs.get('jobs'), list)
            or jobs['total_count'] != len(jobs['jobs']) or len(jobs['jobs']) > 100):
        raise ValueError('Incomplete jobs response')
    selected = {}
    for job in jobs['jobs']:
        if not isinstance(job, dict) or not isinstance(job.get('name'), str):
            raise ValueError('Malformed job response')
        if job['name'] in selected:
            raise ValueError('Ambiguous job name')
        selected[job['name']] = job
    for name in ('checks', 'desktop', 'efi', 'catalogue', 'sandbox'):
        if name not in selected or selected[name].get('conclusion') != 'success':
            raise ValueError('Required build job did not succeed: '+name)
    steps=selected['desktop'].get('steps')
    if not isinstance(steps, list):
        raise ValueError('Missing build steps')
    for name in ('Run ./bypasser/tests/ci-check.sh ./bypasser/build.sh',
                 'Run ./bypasser/tests/ci-check.sh timeout 800 python3 bypasser/tests/boot.py',
                 'Validate fresh installation and UEFI login'):
        matches=[step for step in steps if isinstance(step,dict) and step.get('name')==name]
        if len(matches)!=1 or matches[0].get('conclusion')!='success':
            raise ValueError('Required build or VM step did not succeed: '+name)
    test_key=[step for step in steps if isinstance(step,dict)
              and step.get('name')=='Configure disposable dual-root build']
    if len(test_key)!=1 or test_key[0].get('conclusion')!='skipped':
        raise ValueError('Disposable-key builds cannot be release drafts')
    release.verify(folder, revision)
    data=json.loads((folder/'release.json').read_text())
    if (not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+-dev\.[1-9][0-9]{0,19}',tag)
            or tag != 'v'+data['version']+'-dev.'+run_id or tag_commit != revision):
        raise ValueError('Existing development tag does not identify this revision')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True,type=Path)
    parser.add_argument('--jobs',required=True,type=Path)
    parser.add_argument('--folder',required=True,type=Path)
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--revision',required=True)
    parser.add_argument('--tag',required=True)
    parser.add_argument('--tag-commit',required=True)
    parser.add_argument('--repository',required=True)
    args=parser.parse_args()
    validate(json.loads(args.run.read_text()),json.loads(args.jobs.read_text()),args.folder,
             args.run_id,args.revision,args.tag,args.tag_commit,args.repository)
    print('Evidence matches an unsigned development draft. Human review is still required.')


if __name__=='__main__':
    main()
