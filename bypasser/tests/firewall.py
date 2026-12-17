"""Exercise the OS firewall only in disposable, disconnected network namespaces."""
import os
from pathlib import Path
import socket
import subprocess
import sys


def run(*args):
    subprocess.run(args, check=True, timeout=5)


def configure(link, address):
    run('ip','link','set','lo','up')
    run('ip','addr','add',address+'/24','dev',link)
    run('ip','link','set',link,'up')


def endpoint(address, port):
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind((address, port))
    udp.settimeout(3)
    return udp


local, remote = '192.0.2.1', '192.0.2.2'
if len(sys.argv) == 2 and sys.argv[1] == 'peer':
    print('ready', flush=True)
    if input() != 'connect':
        raise SystemExit(2)
    configure('peer0',remote)
    with endpoint(remote,42001) as peer:
        for _ in range(2):
            peer.sendto(b'incoming',(local,42002))
            msg, source = peer.recvfrom(64)
            assert msg == b'outgoing'
            peer.sendto(b'reply',source)
            if input() == 'done':
                break
    raise SystemExit(0)

if os.getpid()!=1 or socket.if_nameindex()!=[(1,'lo')]:
    raise SystemExit('Requires a fresh PID and network namespace; refusing host operations.')
run('ip','link','add','client0','type','veth','peer','name','peer0')
configure('client0',local)
with subprocess.Popen(['unshare','-n',sys.executable,__file__,'peer'],
                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
    try:
        assert child.stdout.readline().strip()=='ready'
        run('ip','link','set','peer0','netns',str(child.pid))
        with endpoint(local,42002) as inbound, endpoint(local,42003) as outbound:
            print('connect',file=child.stdin,flush=True)
            # Positive control: the unsolicited datagram reaches the listener before nft.
            assert inbound.recv(64)==b'incoming'
            outbound.sendto(b'outgoing',(remote,42001))
            assert outbound.recv(64)==b'reply'
            rules = Path(__file__).resolve().parents[1]/'root/etc/firewall.nft'
            run('nft','-f',str(rules))
            run('nft','add','element','inet','bypasser','blocked4','{',remote,'}')
            try:
                outbound.sendto(b'blocked',(remote,42001))
            except PermissionError:
                pass
            run('nft','delete','element','inet','bypasser','blocked4','{',remote,'}')
            print('again',file=child.stdin,flush=True)
            outbound.sendto(b'outgoing',(remote,42001))
            assert outbound.recv(64)==b'reply'
            inbound.settimeout(.5)
            try:
                inbound.recv(64)
                raise AssertionError('Unsolicited datagram passed the firewall')
            except socket.timeout:
                pass
            print('done',file=child.stdin,flush=True)
            assert child.wait(timeout=3)==0
    finally:
        if child.poll() is None:
            child.kill()
print('Isolated firewall blocked unsolicited UDP and preserved outbound replies.')
