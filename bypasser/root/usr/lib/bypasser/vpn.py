"""Owner-controlled WireGuard profiles with fixed split or dual-stack routing."""
import ipaddress
import os
from pathlib import Path
import stat
import subprocess
import sys

IP='/usr/lib/bypasser/iproute'
WG='/usr/bin/wg'
NAME='bpwg0'
PROFILE=Path('/etc/bypasser-vpn')


def checked(path):
    info=path.lstat()
    if info.st_uid or info.st_mode & 0o077 or not stat.S_ISREG(info.st_mode) or info.st_size>65536:
        raise ValueError('Unsafe profile')
    return path


def run(*args):
    subprocess.run(args,check=True,timeout=15,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


# Reserve one routing table for the session. Never touch the main table.
TABLE='51821'
MARKER=Path('/run/bypasser-full-tunnel')


def rule(family,op):
    return (IP,family,'rule',op,'priority','12000','not','fwmark',TABLE,'lookup',TABLE)


def enable_full(profile,config):
    address=ipaddress.IPv6Interface(checked(profile/'address6').read_text().strip())
    if not address.ip.is_private or address.ip.is_link_local or address.ip.is_loopback or address.ip.is_unspecified or address.network.prefixlen<48:
        raise ValueError('Expected private IPv6 interface')
    networks=set()
    for line in config.read_text().splitlines():
        key,_,values=line.partition('#')[0].partition('=')
        if key.strip().lower()=='allowedips':
            networks.update(part.strip() for part in values.split(','))
    if not {'0.0.0.0/0','::/0'}<=networks:
        raise ValueError('Missing default peers')
    run(IP,'-6','address','add',str(address),'dev',NAME)
    run(WG,'set',NAME,'fwmark',TABLE)
    installed=[]
    try:
        for family in ('-4','-6'):
            run(IP,family,'route','add','default','dev',NAME,'table',TABLE)
            run(*rule(family,'add'))
            installed.append(family)
        MARKER.touch(exist_ok=False)
    except Exception:
        for family in reversed(installed):
            try:
                run(*rule(family,'del'))
            except (OSError,subprocess.SubprocessError):
                pass
        raise


def change(action):
    if os.getuid() or action not in ('up','up2','up3','down','full1','full2','full3'):
        raise ValueError('Invalid request')
    if action=='down':
        run(WG,'show',NAME,'listen-port')
        if MARKER.exists():
            run(*rule('-6','del'))
            try:
                run(*rule('-4','del'))
            except Exception:
                run(*rule('-6','add'))
                raise
            MARKER.unlink()
        run(IP,'link','delete',NAME)
        return
    if not Path('/run/firewall-ready').is_file():
        raise ValueError('Firewall unavailable')
    full=action.startswith('full')
    if full:
        action=('up','up2','up3')[int(action[-1])-1]
    profile={'up':PROFILE,'up2':Path('/etc/bypasser-vpn2'),'up3':Path('/etc/bypasser-vpn3')}[action]
    folder=profile.lstat()
    if not stat.S_ISDIR(folder.st_mode) or folder.st_uid or folder.st_mode & 0o077:
        raise ValueError('Unsafe directory')
    config=checked(profile/'wg.conf')
    address=ipaddress.IPv4Interface(checked(profile/'address').read_text().strip())
    if not any(address.network.subnet_of(ipaddress.ip_network(block)) for block in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('Expected private subnet')
    run(IP,'link','add',NAME,'type','wireguard')
    try:
        run(WG,'setconf',NAME,str(config))
        run(IP,'address','add',str(address),'dev',NAME)
        run(IP,'link','set',NAME,'mtu','1380','up')
        if full:
            enable_full(profile,config)
    except Exception:
        run(IP,'link','delete',NAME)
        raise


if __name__=='__main__':
    change(sys.argv[1])
