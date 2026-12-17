"""Installed account password change. Only gate can write shadow."""
import os
import secrets
import sys
import socket
import subprocess


def prompt(title, message, info=False):
    kind = 'account-info' if info else 'account'
    result = subprocess.run(['/bin/desk', '--prompt', kind, title, message, ''],
                            stdout=subprocess.PIPE, close_fds=True)
    if result.returncode:
        raise SystemExit(0)
    return result.stdout.rstrip(b'\n')


def change(channel, show=prompt):
    old = show('Change password', 'Enter your current account password.')
    new = show('New password', '12 to 64 characters. No colon.')
    if not 12 <= len(new) <= 64 or b':' in new or old == new:
        show('Not changed', 'Choose a different valid password.', True)
        return
    if show('Confirm password', 'Enter the new password again.') != new:
        show('Not changed', 'The passwords did not match.', True)
        return
    channel.sendall(b'\0P' + old + b'\0' + new + b'\0')
    status = channel.recv(1)
    if status == b'\0':
        show('Password changed', 'Use the new password at next sign-in.', True)
    else:
        show('Not changed', 'Check your password and retry later.', True)


def issue(channel):
    old = prompt('Replace recovery code', 'Current password. Any old code expires.')
    code = secrets.token_hex(16).encode('ascii')
    channel.sendall(b'\0R' + old + b'\0' + code + b'\0')
    if channel.recv(1) != b'\0':
        prompt('Not changed', 'Check your password and retry later.', True)
        return
    # The code travels on a dedicated inherited pipe, never in argv or the environment.
    reader, writer = os.pipe()
    try:
        os.write(writer, code)
        os.close(writer)
        subprocess.run(['/bin/desk', '--prompt', 'account-code', 'Save this code offline',
                        'Single use. Not a disk unlock key.', str(reader)], pass_fds=(reader,))
    finally:
        os.close(reader)


def add_user(channel,name,show=prompt):
    import re
    if not re.fullmatch(rb'[a-z][a-z0-9]{0,23}',name) or name==b'root':
        show('Not added','Use lowercase letters and digits.',True)
        return
    owner=show('Verify owner','Enter your current password.')
    new=show('New user password','12 to 64 characters. No colon.')
    if not 12<=len(new)<=64 or b':' in new or owner==new:
        show('Not added','Choose a different valid password.',True)
        return
    if show('Confirm password','Repeat the new user password.')!=new:
        show('Not added','Passwords did not match.',True)
        return
    channel.sendall(b'\0A'+owner+b'\0'+name+b'\0'+new+b'\0')
    if channel.recv(1)==b'\0':
        show('User added','Sign out and use Tab to switch users.',True)
    else:
        show('Not added','Check owner password and username.',True)


def users(channel):
    import pwd
    from pathlib import Path
    if os.getuid()!=1000 or (Path('/etc/bypasser-running-slot').exists() and not Path('/etc/bypasser-slot-host').exists()):
        prompt('Not available','Requires a standard owner installation.',True)
        return
    start=0
    while True:
        entries=sorted((p.pw_uid,p.pw_name) for p in pwd.getpwall()
                       if 1000<=p.pw_uid<=1015 and p.pw_shell=='/bin/workspace')
        rows=[name+'\t'+('Owner' if uid==1000 else 'Standard') for uid,name in entries[start:start+4]]
        result=subprocess.run(['/bin/desk','--prompt','manage','Local users',
                               f'{len(entries)} accounts  /  Page {1+start//4}','\n'.join(rows)],capture_output=True)
        key=result.stdout.strip()
        if result.returncode or not key:
            return
        if key==b'>' and start+4<len(entries):
            start+=4
        if key==b'<':
            start=max(0,start-4)
        if key==b'n' and len(entries)<16:
            result=subprocess.run(['/bin/desk','--prompt','system-review','Add standard user',
                                   'Choose a username starting with a letter.',
                                   'Up to 24 lowercase letters and digits.'],capture_output=True)
            if not result.returncode:
                add_user(channel,result.stdout.rstrip(b'\n'))


if __name__ == '__main__':
    if not os.getuid():
        raise SystemExit(1)
    with socket.socket(fileno=3) as channel:
        if sys.argv[1:] == ['users']:
            users(channel)
        elif sys.argv[1:] == ['code']:
            issue(channel)
        else:
            change(channel)
