"""Read-only partition geometry checks; no block devices or writes."""
from pathlib import Path
import sys
import tempfile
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
