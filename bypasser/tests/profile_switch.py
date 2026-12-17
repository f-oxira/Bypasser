from pathlib import Path
import os,sys,tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import profile_switch as profile

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    home=root/'alex'
    home.mkdir(mode=0o700)
    def act(action):
        profile.switch(home,action,os.getuid())
    doc=home/'notes'
    doc.write_text('keep')
    act('reset'); act('cancel'); act('apply')
    assert doc.exists()
    act('reset')
    assert doc.exists()
    with patch.object(profile,'exchange',side_effect=OSError('interrupted')):
        try: act('apply')
        except OSError: pass
        else: raise AssertionError('Expected failure')
    assert doc.exists()
    with patch.object(profile,'sync',side_effect=OSError('interrupted')):
        try: act('apply')
        except OSError: pass
        else: raise AssertionError('Expected failure')
    act('apply')
    assert not doc.exists()
    doc.write_text('second')
    try: act('reset')
    except FileExistsError: pass
    else: raise AssertionError('Overwrote original')
    act('restore'); act('cancel'); act('apply')
    assert doc.read_text()=='second'
    act('restore'); act('apply')
    assert doc.read_text()=='keep'
    act('restore'); act('apply')
    assert doc.read_text()=='second'
print('Profile reset, interruption, cancellation and reversible exchange passed.')

from recovery import profile_gui
from types import SimpleNamespace
with patch('recovery.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=b' example password \n')) as password, patch('os.dup',return_value=99), patch('socket.socket') as socket:
    channel=socket.return_value.__enter__.return_value
    channel.recv.return_value=b'\0'
    answers=iter(['1','wrong'])
    profile_gui(lambda *_:next(answers))
    assert not password.called and not channel.sendall.called
    for key,word,code in [('1','RESET',b'N'),('2','SWITCH',b'S'),('3','CANCEL',b'C')]:
        answers=iter([key,word,''])
        profile_gui(lambda *_:next(answers))
        channel.sendall.assert_called_with(b'\0J'+code+b' example password \0')
        assert 'example password' not in str(password.call_args)
print('Profile selection, cancellation and private confirmation channel passed.')

from recovery import versions_gui
import json
with tempfile.TemporaryDirectory() as tmp, patch('recovery.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=b' password test \n')) as password, patch('os.dup',return_value=99), patch('socket.socket') as socket:
    channel=socket.return_value.__enter__.return_value
    channel.recv.return_value=b'\0'
    summary=Path(tmp)/'summary'
    for action,phrase,code in [('install','INSTALL',b'I'),('restore','RESTORE',b'V'),('cancel','CANCEL',b'X')]:
        summary.write_text(json.dumps({'choice':action,'running':{'revision':'1'*40},'target':{'revision':'2'*40}}))
        for key in ('1','2'):
            channel.sendall.reset_mock()
            password.reset_mock()
            replies=iter([key,'WRONG'])
            versions_gui(lambda *_:next(replies),summary)
            assert not password.called and not channel.sendall.called
            replies=iter([key,phrase+(' RESTART' if key=='2' else ''),''])
            versions_gui(lambda *_:next(replies),summary)
            if key=='2' and action=='cancel':
                assert not channel.sendall.called
                continue
            channel.sendall.assert_called_once_with(b'\0J'+(code.lower() if key=='2' else code)+b' password test \0')
            assert 'password test' not in str(password.call_args)
print('Graphical installation, restore, restart and cancellation require exact confirmation.')
