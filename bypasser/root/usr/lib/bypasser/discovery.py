"""One short, local DNS-SD browse for advertised secure IPP services."""
import ipaddress
import re
import socket
import struct
import time

SERVICE=(b'_ipps',b'_tcp',b'local')


def name(packet,pos):
    labels=[]
    end=None
    for _ in range(64):
        size=packet[pos]
        pos+=1
        if not size:
            return tuple(labels),end or pos
        if size>=192:
            end=end or pos+1
            pos=(size&63)*256+packet[pos]
            continue
        if size>63 or pos+size>len(packet):
            break
        labels.append(packet[pos:pos+size].lower())
        pos+=size
    raise ValueError('Bad DNS name')


def records(packet,address_for=None):
    _,flags,q,a,ns,extra=struct.unpack_from('!6H',packet)
    if not flags&0x8000 or q+a+ns+extra>128:
        return
    pos=12
    for _ in range(q):
        _,pos=name(packet,pos)
        pos+=4
    for _ in range(a+ns+extra):
        key,pos=name(packet,pos)
        kind,cls,ttl,length=struct.unpack_from('!HHIH',packet,pos)
        start=pos+10
        pos=start+length
        if pos>len(packet):
            raise ValueError('Truncated DNS record')
        if not ttl or cls&0x7fff!=1:
            continue
        if address_for is not None:
            if kind==1 and key==address_for and length==4:
                addr=ipaddress.IPv4Address(packet[start:pos])
                if any(addr in ipaddress.ip_network(net) for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16')):
                    yield str(addr)
            continue
        if kind==33 and len(key)==4 and key[1:]==SERVICE and length>=7:
            port=struct.unpack_from('!H',packet,start+4)[0]
            target,end=name(packet,start+6)
            if port==631 and end==pos and len(target)==2 and target[1]==b'local' and re.fullmatch(rb'[a-z0-9][a-z0-9-]{0,55}',target[0]):
                yield b'.'.join(target).decode()


def browse(address_for=None):
    # Legacy unicast reply requested from the local multicast group. No port
    # sweep or automatic connection. TLS identity is checked after selection.
    labels=address_for or SERVICE
    query=struct.pack('!6H',0,0,1,0,0,0)+b''.join(bytes([len(v)])+v for v in labels)+struct.pack('!BHH',0,1 if address_for else 12,0x8001)
    hosts=set()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as channel:
        channel.bind(('',55353))
        channel.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1)
        channel.sendto(query,('224.0.0.251',5353))
        until=time.monotonic()+2
        for _ in range(64):
            remaining=until-time.monotonic()
            if remaining<=0:
                break
            channel.settimeout(remaining)
            try:
                packet,(addr,port)=channel.recvfrom(9000)
                if port==5353 and ipaddress.ip_address(addr).is_private:
                    hosts.update(records(packet,address_for))
                    if address_for and hosts:
                        break
            except TimeoutError:
                break
            except (IndexError,struct.error,ValueError):
                continue
    return sorted(hosts)[:24]
