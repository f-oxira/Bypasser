"""Read-only partition geometry checks; no block devices or writes."""
from pathlib import Path
import sys
import tempfile
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import manager


def check(values, expected):
    with tempfile.TemporaryDirectory() as tmp:
        part=Path(tmp)
        for key,value in values.items():
            (part/key).write_text(value)
        assert manager.partition_extent(part)==expected


check({'partition':'1','start':'2048','size':'3145728'},
      {'number':1,'start':2048,'size':3145728,'end':3147775})
for values in (
    {'partition':'0','start':'2048','size':'100'},
    {'partition':'x','start':'2048','size':'100'},
    {'partition':'1','start':'-1','size':'100'},
    {'partition':'1','start':'2048','size':'0'},
    {'partition':'1','start':'2048','size':'bad'},
    {'partition':'1','start':str(2**63),'size':'1'},
):
    with tempfile.TemporaryDirectory() as tmp:
        part=Path(tmp)
        for key,value in values.items():
            (part/key).write_text(value)
        assert manager.partition_extent(part) is None
print('Read-only partition geometry validation passed.')

# Exercise the Storage report against a synthetic sysfs/proc tree. No real
# block devices are opened and the test cannot issue storage commands.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/'root'
    home=Path(tmp)/'home'
    home.mkdir()
    (root/'etc').mkdir(parents=True)
    (root/'sys/block/vda/vda1').mkdir(parents=True)
    (root/'proc/self').mkdir(parents=True)
    (root/'proc/swaps').write_text(
        'Filename Type Size Used Priority\n')
    (root/'proc/self/mountinfo').write_text(
        '30 21 0:1 / / rw - rootfs rootfs rw\n')
    disk=root/'sys/block/vda'
    (disk/'size').write_text(str(16*1024**3//512))
    (disk/'ro').write_text('0')
    (disk/'removable').write_text('0')
    (disk/'dev').write_text('254:0')
    (disk/'holders').mkdir()
    part=disk/'vda1'
    for key,value in {
        'partition':'1','start':'2048','size':str(15*1024**3//512),
        'dev':'254:1','ro':'0'
    }.items():
        (part/key).write_text(value)
    (part/'holders').mkdir()
    rows=manager.report('Storage',root,home)
    joined='\n'.join(rows)
    assert 'Read-only inventory; no partition writes.' in joined
    assert 'Resize: unavailable' in joined
    assert 'vda1' in joined and 'start 2048' in joined
    assert 'end '+str(2048+15*1024**3//512-1) in joined
    assert 'Partition table: Unknown' in joined
    assert 'Filesystem: Unknown' in joined
print('Storage report partition geometry integration passed.')


# Parse only the explicitly supported util-linux blkid export fields.
assert manager.parse_blkid_export('PTTYPE=gpt\n') == {'PTTYPE':'gpt'}
assert manager.parse_blkid_export('TYPE=ext4\nUSAGE=filesystem\n') == {
    'TYPE':'ext4','USAGE':'filesystem'}
for output in ('TYPE=ext4\nTYPE=xfs\n', 'LABEL=private\n',
               'TYPE=bad value\n', 'not-export-data', 'TYPE=ext4\n' + 'X'*4096):
    assert manager.parse_blkid_export(output) is None
# A synthetic sysfs entry without a matching real block node is never probed.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/'sys/class/block/vda').mkdir(parents=True)
    (root/'sys/class/block/vda/dev').write_text('254:0')
    assert manager.probe_block_metadata('vda',root) is None
    assert manager.probe_block_metadata('../vda',root) is None
print('Read-only block metadata parser checks passed.')


# The probe requests only non-identifying fields and uses bounded execution.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    sysfs=root/'sys/class/block/vda'
    sysfs.mkdir(parents=True)
    (sysfs/'dev').write_text('254:0')
    (root/'dev').mkdir()
    node=root/'dev/vda'
    node.touch()
    real_stat=Path.stat
    def fake_stat(path, *args, **kwargs):
        if path == node:
            return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(254,0))
        return real_stat(path, *args, **kwargs)
    completed=SimpleNamespace(returncode=0,stdout='TYPE=ext4\nUSAGE=filesystem\n')
    with patch.object(Path,'stat',fake_stat), patch.object(manager.subprocess,'run',return_value=completed) as run:
        assert manager.probe_block_metadata('vda',root)=={'TYPE':'ext4','USAGE':'filesystem'}
        args,kwargs=run.call_args
        assert args[0] == ['/usr/sbin/blkid','-p','-o','export','-s','TYPE','-s','USAGE','-s','PTTYPE','--',str(node)]
        assert kwargs['timeout']==3 and kwargs['check'] is False

    # A failed or timed-out probe is unknown, never a partial metadata result.
    with patch.object(Path,'stat',fake_stat), patch.object(manager.subprocess,'run',return_value=SimpleNamespace(returncode=2,stdout='TYPE=ext4\\n')) as run:
        assert manager.probe_block_metadata('vda',root) is None
        run.assert_called_once()
    import subprocess
    with patch.object(Path,'stat',fake_stat), patch.object(manager.subprocess,'run',side_effect=subprocess.TimeoutExpired('blkid',3)):
        assert manager.probe_block_metadata('vda',root) is None
        # A changed major/minor number blocks the probe entirely.
    (sysfs/'dev').write_text('254:1')
    with patch.object(Path,'stat',fake_stat), patch.object(manager.subprocess,'run') as run:
        assert manager.probe_block_metadata('vda',root) is None
        run.assert_not_called()
print('Read-only block probe invocation checks passed.')
