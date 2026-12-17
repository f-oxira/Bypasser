"""Direct IPPS for PDF-capable printers with trusted TLS certificates."""
import http.client
import re
import struct


def attributes(data,queue=False):
    # Only fixed-width integers from a bounded response are displayed.
    values={}
    jobs=[]
    offset=0
    while offset<len(data):
        tag=data[offset]
        offset+=1
        if tag==3:
            break
        if tag==2 and queue:
            values={}
            jobs.append(values)
        if tag<16:
            continue
        fields=[]
        for _ in range(2):
            if offset+2>len(data):
                return [] if queue else values
            size=int.from_bytes(data[offset:offset+2],'big')
            offset+=2
            if offset+size>len(data):
                return [] if queue else values
            fields.append(data[offset:offset+size])
            offset+=size
        name,value=fields
        if tag in (0x21,0x23) and len(value)==4 and name in (b'job-id',b'job-state',b'printer-state'):
            values[name]=int.from_bytes(value,'big')
    if queue:
        return [item for item in jobs if 0<item.get(b'job-id',0)<2**31]
    return values


def request(host,document=None,*,job=None,cancel=False,queue=False):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,62}',host):
        raise ValueError('Invalid printer hostname')
    def attr(tag,name,value):
        return struct.pack('>BH',tag,len(name))+name+struct.pack('>H',len(value))+value
    operation=10 if queue else 2 if document is not None else 11
    if job is not None:
        if not 0<job<2**31 or document is not None:
            raise ValueError('Invalid job')
        operation=8 if cancel else 9
    body=struct.pack('>HHIB',0x0101,operation,1,1)
    body+=attr(0x47,b'attributes-charset',b'utf-8')+attr(0x48,b'attributes-natural-language',b'en')
    body+=attr(0x45,b'printer-uri',f'ipps://{host}:631/ipp/print'.encode())
    if queue:
        body+=attr(0x21,b'limit',struct.pack('>I',100))
        body+=attr(0x44,b'requested-attributes',b'job-id')+attr(0x44,b'',b'job-state')
    if job is not None:
        body+=attr(0x21,b'job-id',struct.pack('>I',job))
    if document is not None:
        if not document.startswith(b'%PDF-') or len(document)>32*1024**2:
            raise ValueError('Expected PDF up to 32 MiB')
        body+=attr(0x49,b'document-format',b'application/pdf')
    connection=http.client.HTTPSConnection(host,631,timeout=12)
    if host.lower().endswith('.local'):
        import discovery
        import socket
        addresses=discovery.browse(tuple(host.lower().encode().split(b'.')))
        if addresses:
            # Resolve the TCP endpoint only. Preserve the original TLS hostname.
            def connect_local(endpoint,timeout,source_address):
                return socket.create_connection((addresses[0],endpoint[1]),timeout,source_address)
            connection._create_connection=connect_local
    try:
        connection.request('POST','/ipp/print',body+b'\x03'+(document or b''),{'Content-Type':'application/ipp'})
        response=connection.getresponse()
        header=response.read(8)
        if response.status!=200 or response.getheader('Content-Type')!='application/ipp' or len(header)!=8:
            raise ValueError('Invalid IPP response')
        version,status,identifier=struct.unpack('>HHI',header)
        if identifier!=1 or version not in (256,257,512,513,514) or status>=256:
            raise ValueError('Printer refused request')
        return attributes(response.read(65536),queue)
    finally:
        connection.close()
