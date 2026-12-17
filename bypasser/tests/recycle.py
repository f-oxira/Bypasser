"""Recycle Bin fixtures use only private directories, never the caller's HOME."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
from recycle import TRASH, scan, apply, gui


def refuse(home, row, operation):
    try:
        apply(home,row,operation)
    except (OSError,ValueError):
        return
    raise AssertionError('Unexpected change to trash')


with TemporaryDirectory() as temp:
    home=Path(temp)/'home'
    docs=home/'Documents'
    trash=docs/TRASH
    trash.mkdir(mode=0o700,parents=True)
    target=trash/'notes'
    target.write_text('content')
    rows,partial=scan(home)
    assert not partial and len(rows)==1 and rows[0].original()=='Documents/notes'
    assert scan(home,limit=0)==([],True)
    row=rows[0]
    (docs/'notes').write_text('occupied')
    refuse(home,row,'restore')
    assert (docs/'notes').read_text()=='occupied' and target.exists()
    (docs/'notes').unlink()
    target.write_text('replaced')
    refuse(home,row,'delete')
    assert target.read_text()=='replaced'
    row=scan(home)[0][0]
    docs.rename(home/'Elsewhere')
    docs.symlink_to(home/'Elsewhere',target_is_directory=True)
    refuse(home,row,'delete')
    docs.unlink()
    (home/'Elsewhere').rename(docs)
    assert target.exists()
    apply(home,row,'restore')
    assert (docs/'notes').read_text()=='replaced'
    target.symlink_to(docs/'notes')
    assert scan(home)==([],True)
    target.unlink()
    trash.chmod(0o755)
    target.write_text('new')
    assert scan(home)==([],True)
    trash.chmod(0o700)
    nested=trash/'folder'
    nested.mkdir()
    (nested/'important').touch()
    row=scan(home)[0][0]
    refuse(home,row,'delete')
    assert (nested/'important').is_file()
    apply(home,row,'restore')
    assert (docs/'folder/important').is_file()
    steps=iter([('Recycle Bin','1'),('Restore item','d'),('Delete permanently','delete'),
                ('Recycle Bin','1'),('Restore item','d'),('Delete permanently','DELETE'),
                ('Recycle Bin','')])
    def answer(kind,title,detail,body):
        expected,result=next(steps)
        assert title==expected
        if result: assert target.exists()
        else: assert not target.exists()
        return result
    gui(home,answer)
    assert not target.exists() and (docs/'notes').read_text()=='replaced'
    (docs/TRASH).rmdir()
    outside=Path(temp)/'outside'
    outside.mkdir(mode=0o700)
    (outside/'private').touch()
    (docs/TRASH).symlink_to(outside,target_is_directory=True)
    assert scan(home)==([],True) and (outside/'private').exists()
print('Recycle Bin: limited scan, no-overwrite restore, changed targets, symlinks and typed deletion passed.')
