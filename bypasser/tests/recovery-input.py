"""Exercise QEMU console key encoding without launching a VM."""
import os
from unittest.mock import patch
import installed

keys=[]
with patch.object(installed,'send',side_effect=lambda vm,*event: keys.append(event)):
    installed.console_line(None,"grep persistence Documents/Notes.txt")
    assert ('shift','d') in keys and ('shift','n') in keys
    assert ('slash',) in keys and ('dot',) in keys and keys[-1]==('ret',)
    keys.clear()
    installed.console_line(None,"test -f .bypasser-desktop || echo 12''345")
    assert keys.count(('shift','backslash'))==2
    assert keys.count(('apostrophe',))==2
    keys.clear()
    installed.console_line(None,'echo recovervalue > .bypasser-desktop')
    assert ('shift','dot') in keys
    keys.clear()
    installed.console_line(None,'recover-desktop restore $(recover-desktop list)')
    assert ('shift','4') in keys and ('shift','9') in keys and ('shift','0') in keys
    try:
        installed.console_line(None,'bad\ncommand')
    except ValueError:
        pass
    else:
        raise AssertionError('Unexpected console key accepted')
with patch.dict(os.environ,{'CHECK_RECOVERY':'true','SECURE_INSTALL':'true'}):
    try:
        installed.main()
    except ValueError as exc:
        assert 'ordinary GRUB' in str(exc)
    else:
        raise AssertionError('Recovery probe must not use the owner UKI path')
print('Recovery probe console input and incompatible-mode guards passed.')
