from pathlib import Path
import os
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser'))
import tools
import printing
import permissions

with tempfile.TemporaryDirectory() as tmp:
    tools.BASE=Path(tmp)
    assert permissions.policy(tools.BASE,'gmail')['network']
    permissions.policy(tools.BASE,'remote','playback',False)
    assert permissions.policy(tools.BASE,'brave')['playback'] and not permissions.policy(tools.BASE,'remote')['playback']
    assert not permissions.policy(tools.BASE,'gmail')['camera']
    for title in ('Task Manager','Resource Monitor','Event Viewer','Device Manager','Disk Management','Help and Support','Font Manager'):
        with patch.object(tools,'prompt',return_value='') as display:
            tools.gui(title)
            assert display.called and display.call_args.args[1]
    for title,flag in [('Task Scheduler','interval0'),('Services Manager','pause0'),('Startup Apps Manager','pause0')]:
        with patch.object(tools,'prompt',side_effect=['s','']):
            tools.gui(title)
        assert (tools.BASE/flag).exists()==(title!='Startup Apps Manager')
    assert (tools.BASE/'interval0').read_text()=='60'
    tools.scheduled(0)
    assert len(list((tools.BASE/'reports').glob('*.json')))==1
    with patch.object(tools,'processes',return_value=[(400,'worker','R',1,42)]), patch('os.getuid',return_value=1000), patch('os.pidfd_open',return_value=9), patch('os.close'), patch('signal.pidfd_send_signal') as send:
        try:
            tools.terminate((400,'worker','R',1,41))
            raise AssertionError('Reused PID accepted')
        except ValueError:
            assert not send.called
        tools.terminate((400,'worker','R',1,42))
        assert send.call_count==1
    with patch('http.client.HTTPSConnection') as connection,patch('discovery.browse',return_value=[]):
        response=connection.return_value.getresponse.return_value
        response.status=200
        response.getheader.return_value='application/ipp'
        response.read.return_value=bytes.fromhex('0101000000000001')
        printing.request('printer.local',b'%PDF-test')
        assert connection.return_value.request.call_args.args[2].endswith(b'\x03%PDF-test')

# Device Manager exposes its detail and radio actions in the main view.
with patch.object(tools,'prompt',side_effect=['a','']) as display, \
     patch.object(tools,'radio_controls') as radios:
    tools.gui('Device Manager',object())
    radios.assert_called_once()
    assert display.call_args_list[0].args[1][:2]==['d: device properties','a: radio power / owner session']
with patch.object(tools,'prompt',return_value='') as display:
    tools.gui('Device Manager')
    assert display.call_args.args[1][:2]==['d: device properties','Radio power: owner session only']

print('Session controls, PID identity, Gmail policy and mock IPPS passed.')

import vpn
from types import SimpleNamespace
with patch('os.getuid',return_value=0),patch.object(vpn,'run') as run,patch.object(Path,'is_file',return_value=True),patch.object(Path,'lstat',return_value=SimpleNamespace(st_uid=0,st_mode=0o40700)),patch.object(vpn,'checked',side_effect=lambda path:path),patch.object(Path,'read_text',return_value='10.42.0.2/24'):
    vpn.change('up')
    assert run.call_count==4
    run.reset_mock()
    run.side_effect=[None,OSError(),None]
    try:
        vpn.change('up')
        raise AssertionError('Failed profile accepted')
    except OSError:
        assert run.call_args.args==(vpn.IP,'link','delete',vpn.NAME)
    with patch.object(Path,'read_text',return_value='0.0.0.0/0'):
        try:
            vpn.change('up')
            raise AssertionError('Default route accepted')
        except ValueError:
            pass
print('Mocked VPN provisioning, rollback and subnet restriction passed.')

with tempfile.TemporaryDirectory() as tmp,patch.object(tools,'HOME',Path(tmp)):
    (tools.HOME/'Downloads').mkdir()
    (tools.HOME/'Downloads/sample.ttf').write_bytes(b'\x00\x01\x00\x00demo')
    with patch.object(tools,'prompt',side_effect=['s','s','']):
        tools.fonts()
    assert (tools.HOME/'.local/share/fonts/sample.ttf').is_file()
    with patch.object(tools,'prompt',side_effect=['>','s','s','']):
        tools.fonts()
    assert not (tools.HOME/'.local/share/fonts/sample.ttf').exists()
print('Personal font import and removal passed.')

with tempfile.TemporaryDirectory() as tmp, patch.object(tools,'HOME',Path(tmp)), patch.object(tools,'BASE',Path(tmp)/'system-tools'):
    reports=tools.BASE/'reports'
    reports.mkdir(parents=True)
    old=reports/'hardware-old.json'
    keep=reports/'hardware-recent.json'
    old.write_text('old')
    keep.write_text('keep')
    os.utime(old,(1,1))
    (reports/'hardware-link.json').symlink_to(keep)
    with patch.object(tools,'prompt',side_effect=['s','']):
        tools.cleanup()
    assert old.exists()
    with patch.object(tools,'prompt',side_effect=['s','s','']):
        tools.cleanup()
    assert not old.exists() and keep.read_text()=='keep' and (reports/'hardware-link.json').is_symlink()
    for name in ('Clock','Control Panel','Driver Manager','Disk Optimisation'):
        with patch.object(tools,'prompt',return_value='') as display:
            tools.gui(name)
            assert display.called
    with patch.object(tools,'entry',return_value='09:45'),patch.object(tools,'prompt',side_effect=['s','']):
        tools.clock()
    assert (tools.BASE/'alarm').read_text().endswith('09:45')
    with patch.object(tools,'prompt',side_effect=['>']*5+['s','']):
        tools.gui('Startup Apps Manager')
    assert (tools.BASE/'open5').exists()
    with patch.object(tools,'prompt',side_effect=['>','>','s','']):
        tools.gui('Task Scheduler')
    assert (tools.BASE/'interval5').read_text()=='60'
    tools.scheduled(2)
    assert 'Home:' in (tools.BASE/'storage.txt').read_text()
    with patch.object(tools,'prompt',side_effect=['s','','']):
        tools.gui('Disk Management')
    assert list((tools.HOME/'Documents').glob('Disk Management-*.txt'))
    for name in ('Camera','Sound Recorder'):
        with patch.object(tools,'prompt',side_effect=['>','s','']),patch.object(tools,'capture',return_value='capture') as record:
            tools.gui(name)
            record.assert_called_once_with(name=='Camera',1)
    with patch('os.getuid',return_value=1000), patch('socket.socket') as sock,patch.object(tools,'prompt',side_effect=['s','s','']*2):
        for title,code in [('Disk Optimisation',b'\0O'),('Firewall Manager',b'\0N')]:
            tools.storage_seat(title)
            sock.return_value.__enter__.return_value.sendall.assert_called_with(code)
assert printing.attributes(b'\x02\x21\x00\x06job-id\x00\x04\x00\x00\x00\x07\x03')=={b'job-id':7}
assert not printing.attributes(b'\x02\x21\xff')
print('Cleanup, reports, startup, clock, capture selection, owner requests and IPP parsing passed.')

sample=([(700,'demo','R',23,17,100)],{700:2.5},14,32,4096,2048)
with patch.object(tools,'task_snapshot',return_value=sample),patch.object(tools,'prompt',side_effect=['a','p','c','1','s','s','']) as screen,patch.object(tools,'terminate') as end,patch.object(tools,'event'):
    tools.task_manager()
    end.assert_called_once_with(sample[0][0])
    assert 'Logical processors' in screen.call_args_list[1].args[1][0]
    assert screen.call_args_list[4].args[2].endswith('0 1 c')

import studio
assert list(studio.frames(bytearray(b'ab\xff\xd9cd\xff\xd9'),True))==[b'ab\xff\xd9',b'cd\xff\xd9']
assert len(list(studio.frames(bytearray(6401),False)))==2
assert tools.valid_interval('37') and not tools.valid_interval('4') and not tools.valid_interval('10081')
with tempfile.TemporaryDirectory() as tmp,patch.object(tools,'BASE',Path(tmp)/'settings'),patch.object(tools,'HOME',Path(tmp)):
    with patch.object(tools,'entry',return_value='37'),patch.object(tools,'prompt',side_effect=['g','']):
        tools.gui('Task Scheduler')
    assert (tools.BASE/'interval0').read_text()=='37'
    assert any('Custom interval' in line for line in tools.event_rows('CUSTOM'))
    if Path('/usr/sbin/mke2fs').exists():
        with patch.object(tools,'entry',return_value='32'),patch.object(tools,'prompt',side_effect=['g','','']):
            tools.gui('Disk Management')
        image=next((tools.HOME/'Documents').glob('Disk-*.img'))
        with image.open('rb') as disk:
            disk.seek(1080)
            assert disk.read(2)==b'\x53\xef'
    with patch('os.getuid',return_value=1000),patch('socket.socket') as sock,patch.object(tools,'prompt',side_effect=['g','>','s','s','','']),patch.object(tools,'entry',return_value='192.0.2.8'):
        tools.storage_seat('Firewall Manager')
        sock.return_value.__enter__.return_value.sendall.assert_called_once_with(b'\0X\xc0\x00\x02\x08')
    with patch('os.getuid',return_value=1000),patch('socket.socket') as sock,patch.object(tools,'prompt',side_effect=['>','s','','']),patch.object(Path,'exists',return_value=False):
        tools.vpn_seat()
        sock.return_value.__enter__.return_value.sendall.assert_called_once_with(b'\0V')
packet=b'\x02\x21\x00\x06job-id\x00\x04\x00\x00\x00'
assert printing.attributes(packet+b'\x05'+packet+b'\x06\x03',True)==[{b'job-id':5},{b'job-id':6}]
print('Media chunks, custom scheduling, event search, scratch disk, firewall requests, VPN slots and queues passed.')

import discovery
import struct
import sessions

def rr(key,kind,data):
    return key+struct.pack('!HHIH',kind,1,60,len(data))+data

host=b'\x04desk\x05local\0'
packet=(struct.pack('!6H',0,0x8400,0,2,0,0)+rr(b'\x04Desk\x05_ipps\x04_tcp\x05local\0',33,struct.pack('!HHH',0,0,631)+host)+rr(host,1,bytes([192,168,1,40])))
assert list(discovery.records(packet))==['desk.local']
assert list(discovery.records(packet,(b'desk',b'local')))==['192.168.1.40']
try:
    discovery.name(b'\xc0\x00',0)
    raise AssertionError('Compression loop')
except ValueError:
    pass
with tempfile.TemporaryDirectory() as tmp,patch.object(vpn,'MARKER',Path(tmp)/'active'),patch.object(vpn,'run') as run,patch.object(vpn,'checked',side_effect=lambda p:p):
    profile=Path(tmp)
    (profile/'address6').write_text('fd01::2/64')
    config=profile/'wg.conf'
    config.write_text('AllowedIPs = 0.0.0.0/0, ::/0')
    vpn.enable_full(profile,config)
    assert vpn.MARKER.exists() and run.call_args.args==vpn.rule('-6','add')
    with patch('os.getuid',return_value=0):
        vpn.change('down')
    assert not vpn.MARKER.exists()
    run.reset_mock()
    run.side_effect=[None,None,None,None,None,OSError(),None]
    try:
        vpn.enable_full(profile,config)
        raise AssertionError('Partial route accepted')
    except OSError:
        assert run.call_args.args==vpn.rule('-4','del') and not vpn.MARKER.exists()
with patch.object(sessions,'Session') as session,patch('os.getuid',return_value=1000),patch('subprocess.check_output',return_value='960x600x24'),patch.object(sessions,'choose',return_value='discord'):
    from unittest.mock import MagicMock
    first,second=MagicMock(),MagicMock()
    for app in (first,second):
        app.client.poll.return_value=app.server.poll.return_value=None
    first.show.side_effect=[42,0]
    second.show.return_value=0
    session.side_effect=[first,second]
    assert sessions.main('brave')==0 and first.show.call_count==2
    second.show.assert_called_once_with(False)
    first.close.assert_called_once()
    second.close.assert_called_once()
print('IPPS advertisement parsing, VPN dual-stack rollback and graphical switching passed.')

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for number in (1,2,3):
        node=root/f'rfkill{number}'
        node.mkdir()
        for key,value in dict(type='wlan',name=f'adapter{number}',soft='0',hard=str(int(number==1))).items():
            (node/key).write_text(value)
    channel=MagicMock()
    channel.recv.return_value=b'\0'
    channel.sendall.side_effect=lambda _: (root/'rfkill2/soft').write_text('1')
    with patch.object(tools,'prompt',side_effect=['s','>','s','s','']) as dialog:
        tools.radio_controls(channel,root)
    assert dialog.call_args_list[0].args[2]==''
    assert dialog.call_args_list[-1].args[2]=='Enable'
    channel.sendall.assert_called_once_with(b'\0K\x01\x01\x00\x00\x00\x02'+(root/'rfkill2').stat().st_ino.to_bytes(8,'big'))
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    node=root/'rfkill2'
    node.mkdir()
    for key,value in dict(type='wlan',name='adapter',soft='0',hard='0').items():
        (node/key).write_text(value)
    channel=MagicMock()
    channel.recv.return_value=b'\0'
    def replace(_):
        node.rename(root/'removed')
        node.mkdir()
        for key,value in dict(type='wlan',name='replacement',soft='1',hard='0').items():
            (node/key).write_text(value)
    channel.sendall.side_effect=replace
    with patch.object(tools,'prompt',side_effect=['s','s','','']) as display:
        tools.radio_controls(channel,root)
    assert any('Change not verified' in str(call.args) for call in display.call_args_list)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    node=root/'rfkill2'
    node.mkdir()
    for key,value in dict(type='wlan',name='adapter',soft='0',hard='0').items():
        (node/key).write_text(value)
    original=tools.manager.read
    def replace_during_read(path):
        if path==node/'name' and not (root/'removed').exists():
            node.rename(root/'removed')
            node.mkdir()
            for key,value in dict(type='wlan',name='replacement',soft='0',hard='0').items():
                (node/key).write_text(value)
        return original(path)
    channel=MagicMock()
    with patch.object(tools.manager,'read',side_effect=replace_during_read), \
         patch.object(tools,'prompt',side_effect=['s','']) as display:
        tools.radio_controls(channel,root)
    assert display.call_args_list[0].args[2]=='' and not channel.sendall.called
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    node=root/'rfkill2'
    node.mkdir()
    for key,value in dict(type='wlan',name='adapter',soft='0',hard='0').items():
        (node/key).write_text(value)
    channel=MagicMock()
    channel.sendall.side_effect=BrokenPipeError()
    with patch.object(tools,'prompt',side_effect=['s','s','','']) as display:
        tools.radio_controls(channel,root)
    assert any('Change not verified' in str(call.args) for call in display.call_args_list)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    node=root/'rfkill2'
    node.mkdir()
    for key,value in dict(type='wlan',name='adapter',soft='0',hard='0').items():
        (node/key).write_text(value)
    channel=MagicMock()
    channel.recv.return_value=b'\0'
    def blocked_during_change(_):
        (node/'soft').write_text('1')
        (node/'hard').write_text('1')
    channel.sendall.side_effect=blocked_during_change
    with patch.object(tools,'prompt',side_effect=['s','s','','']) as display:
        tools.radio_controls(channel,root)
    assert any('Change not verified' in str(call.args) for call in display.call_args_list)
# Device-provided names are shown on one printable line, not interpreted as
# additional prompt rows or terminal controls; a dangling driver is unknown.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    node=root/'rfkill0'
    (node/'device').mkdir(parents=True)
    for key,value in dict(type='wlan',name='adapter\nspoof\x1b[31m',soft='0',hard='0').items():
        (node/key).write_text(value)
    (node/'device/driver').symlink_to(root/'missing-driver')
    with patch.object(tools,'prompt',return_value='') as display:
        tools.radio_controls(MagicMock(),root)
    rows=display.call_args.args[1]
    assert rows[1]=='adapter?spoof?[31m' and rows[3]=='Driver: See Driver Manager'
    assert all('\n' not in row and '\x1b' not in row for row in rows)

# A newly enumerated radio does not shift the selected adapter on refresh.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    def make_radio(number):
        node=root/f'rfkill{number}'
        node.mkdir()
        for key,value in dict(type='wlan',name=f'adapter{number}',soft='0',hard='0').items():
            (node/key).write_text(value)
    make_radio(2)
    make_radio(3)
    calls=[]
    def hotplug(title,rows,action=''):
        calls.append(rows)
        if len(calls)==1:
            return '>'
        if len(calls)==2:
            make_radio(1)
            return 'r'
        assert 'wlan / rfkill3' in rows[0]
        return ''
    with patch.object(tools,'prompt',side_effect=hotplug):
        tools.radio_controls(MagicMock(),root)
    assert len(calls)==3
print('Per-adapter selection, hardware block, replacement and state readback passed.')

# Individual properties use a fresh, read-only snapshot of PCI devices and USB
# interfaces, excluding parent devices, serials and malformed sysfs names.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    pci=root/'sys/bus/pci/devices/0000:00:02.0'
    usb=root/'sys/bus/usb/devices/1-2:1.0'
    parent=root/'sys/bus/usb/devices/1-2'
    malformed=root/'sys/bus/pci/devices/not-a-device'
    for node in (pci,parent,malformed):
        node.mkdir(parents=True)
    (parent/'1-2:1.0').mkdir()
    usb.symlink_to(parent/'1-2:1.0')
    (parent/'idVendor').write_text('1d6b\n')
    (parent/'idProduct').write_text('0002\n')
    (parent/'manufacturer').write_text('Example\nVendor')
    (parent/'product').write_text('USB\tCamera\x1bModel')
    (pci/'class').write_text('0x030000\n')
    (pci/'vendor').write_text('0x8086\n')
    (pci/'device').write_text('0x1234\n')
    (usb/'bInterfaceClass').write_text('03\n')
    (parent/'bDeviceClass').write_text('00\n')
    (usb/'serial').write_text('secret-serial')
    (malformed/'class').write_text('0x030000')
    driver=root/'drivers/i915'
    driver.mkdir(parents=True)
    (pci/'driver').symlink_to(driver)
    found=tools.manager.device_inventory(root)
    assert found==[{'bus':'PCI','address':'0000:00:02.0','class':'0x030000','driver':'i915','binding':'bound','ids':'8086:1234','description':''},
                   {'bus':'USB','address':'1-2:1.0','class':'03','driver':'','binding':'unbound','ids':'1d6b:0002',
                    'description':'Example Vendor USB Camera Model','_identity':(usb.stat().st_dev,usb.stat().st_ino)}]
    assert 'secret-serial' not in str(found)
    assert tools.manager.device_class(found[0])=='Display'
    assert tools.manager.device_class(found[1])=='HID'
    assert tools.manager.device_class({'bus':'USB','class':'07'})=='Printer'
    assert tools.manager.device_class({'bus':'USB','class':'ff'})=='Other / unknown'
    (parent/'idProduct').write_text('invalid-value')
    assert tools.manager.device_inventory(root)[1]['ids']=='1d6b:????'
    (pci/'class').write_text('0x03')
    assert [item['bus'] for item in tools.manager.device_inventory(root)]==['USB']
    (pci/'class').write_text('0x030000')
    (usb/'bInterfaceClass').write_text('030000')
    assert [item['bus'] for item in tools.manager.device_inventory(root)]==['PCI']
    (usb/'bInterfaceClass').write_text('03')
    (parent/'idProduct').write_text('0002')
    assert 'not tested' in tools.manager.device_advice(found[0])[0]
    assert 'intentionally unbound' in tools.manager.device_advice(found[1])[1]
    # Bus class is only a troubleshooting hint, never a claim of health.
    for bus,code,expected in [('PCI','0x020000','network settings'),
                              ('PCI','0x030000','display connection'),
                              ('USB','03','input settings'),
                              ('USB','07','printer queue'),
                              ('USB','08','removable storage'),
                              ('USB','0e','camera permissions'),
                              ('USB','e0','network settings'),
                              ('USB','ff','power and connections')]:
        for driver in ('','example'):
            result=tools.manager.device_advice({'bus':bus,'class':code,'driver':driver})
            assert any(expected in line for line in result), (bus,code,result)
            assert all(len(line)<=42 for line in result)
            assert ('not tested' in result[0]) if driver else ('intentionally unbound' in result[1])
    with patch.object(tools,'prompt',side_effect=['>','s','', '<','']) as display:
        tools.device_properties(root)
    assert 'USB / 1-2:1.0' in display.call_args_list[1].args[1][0]
    assert 'intentionally unbound' in str(display.call_args_list[2].args[1])
    assert 'PCI / 0000:00:02.0' in display.call_args_list[4].args[1][0]
    assert 'Class: 0x030000 / Display' in display.call_args_list[4].args[1]
    assert 'Name: Example Vendor USB Camera Model' in display.call_args_list[1].args[1]
    (pci/'driver').unlink()
    (pci/'driver').symlink_to(root/'drivers/gone')
    (usb/'bInterfaceClass').unlink()
    assert tools.manager.device_inventory(root)==[{'bus':'PCI','address':'0000:00:02.0','class':'0x030000','driver':'','binding':'unknown','ids':'8086:1234','description':''}]
    with patch.object(tools,'prompt',side_effect=['s','','']) as display:
        tools.device_properties(root)
    assert 'Status: Unknown / refresh' in display.call_args_list[0].args[1]
    assert 'could not be read' in str(display.call_args_list[1].args[1])
    (pci/'driver').unlink()
    (pci/'driver').symlink_to(pci/'driver')
    assert tools.manager.device_inventory(root)[0]['binding']=='unknown'
    (pci/'driver').unlink()
    (pci/'driver').write_text('not a sysfs driver link')
    assert tools.manager.device_inventory(root)[0]['binding']=='unknown'
    (pci/'driver').unlink()
    original_lstat=Path.lstat
    def denied_lstat(path, *args, **kwargs):
        if path==pci/'driver':
            raise PermissionError('simulated')
        return original_lstat(path, *args, **kwargs)
    with patch.object(Path,'lstat',denied_lstat):
        assert tools.manager.device_inventory(root)[0]['binding']=='unknown'
    assert tools.manager.device_inventory(root)[0]['binding']=='unbound'
    (pci/'vendor').write_bytes(b'\xff')
    assert tools.manager.device_inventory(root)[0]['ids']=='????:1234'
    with patch.object(tools,'prompt',return_value='') as display:
        tools.device_properties(root/'absent')
    assert 'No PCI devices' in display.call_args.args[1][0]
# Keep the selected address across a refresh that inserts another device.
a={'bus':'PCI','address':'0000:00:02.0','class':'0x030000','driver':'','ids':'????:????'}
b={**a,'address':'0000:00:03.0'}
c={**a,'address':'0000:00:01.0'}
with patch.object(tools.manager,'device_inventory',side_effect=[[a,b],[a,b],[c,a,b],[c,a,b]]), \
     patch.object(tools,'prompt',side_effect=['>','r','<','']) as display:
    tools.device_properties()
assert '0000:00:03.0' in display.call_args_list[2].args[1][0]
assert '0000:00:02.0' in display.call_args_list[3].args[1][0]

with patch.object(tools,'prompt',side_effect=['d','']),patch.object(tools,'device_properties') as properties:
    tools.gui('Device Manager')
    properties.assert_called_once_with()
print('Read-only per-device properties, hotplug refresh and troubleshooting passed.')

# Owner-only USB video interface authorization. Other classes and standard
# sessions never expose the power control. Changes require confirmation and
# a successful inode/state readback after the gate reply.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    parent=root/'sys/bus/usb/devices/1-2'
    node=parent/'1-2:1.0'
    node.mkdir(parents=True)
    (parent/'idVendor').write_text('1234')
    (parent/'idProduct').write_text('5678')
    (node/'bInterfaceClass').write_text('0e\n')
    (node/'authorized').write_text('1\n')
    (parent.parent/'1-2:1.0').symlink_to(node)
    item=tools.manager.device_inventory(root)[0]
    state=tools.usb_interface_state(item,root)
    assert state==(node.stat().st_ino,1)
    assert tools.usb_interface_state({**item,'address':'../invalid'},root) is None
    assert tools.usb_interface_state({**item,'class':'03'},root) is None
    assert tools.usb_interface_state({k:v for k,v in item.items() if k!='_identity'},root) is None
    # The same bus address can be reused by a different same-class device.
    replacement=parent/'replacement'
    replacement.mkdir()
    (replacement/'bInterfaceClass').write_text('0e\n')
    (replacement/'authorized').write_text('1\n')
    link=parent.parent/'1-2:1.0'
    link.unlink()
    link.symlink_to(replacement)
    assert tools.usb_interface_state(item,root) is None
    link.unlink()
    link.symlink_to(node)
    # Swap the backing inode between reading its class and completing the row.
    read=tools.manager.read
    def swap_during_inventory(path):
        result=read(path)
        if path==link/'bInterfaceClass':
            link.unlink()
            link.symlink_to(replacement)
        return result
    with patch.object(tools.manager,'read',side_effect=swap_during_inventory):
        assert tools.manager.device_inventory(root)==[]
    link.unlink()
    link.symlink_to(node)
    class VideoChannel:
        def __init__(self,change=True): self.packet=b''; self.change=change
        def sendall(self,packet):
            self.packet=packet
            if self.change: (node/'authorized').write_text(str(packet[2])+'\n')
        def recv(self,n): return b'\0'
    channel=VideoChannel()
    with patch.object(tools,'prompt',side_effect=['g','s','']) as display:
        tools.device_properties(root,channel)
    assert display.call_args_list[0].args[2]=='@Troubleshoot'
    assert channel.packet[:3]==b'\0k\0' and channel.packet[11:]==b'1-2:1.0\0'
    assert int.from_bytes(channel.packet[3:11],'big')==state[0]
    assert tools.usb_interface_state(item,root)==(state[0],0)
    with patch.object(tools,'prompt',side_effect=['g','']) as display:
        tools.device_properties(root)
    assert display.call_args_list[0].args[2]=='Troubleshoot'
    channel=VideoChannel(False)
    with patch.object(tools,'prompt',side_effect=['s','']) as display:
        tools.change_usb_interface(channel,item,root,(state[0],0))
    assert display.call_args_list[-1].args[0]=='Unavailable'
    channel=VideoChannel()
    with patch.object(tools,'prompt',return_value=''):
        tools.change_usb_interface(channel,item,root,(state[0],0))
    assert not channel.packet
print('Owner USB video confirmation, scope, packet and state readback passed.')

# An audio interface receives a distinct gate opcode, and never gains control
# of another class even if it replaces the selected sysfs node.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    parent=root/'sys/bus/usb/devices/1-3'
    node=parent/'1-3:1.0'
    node.mkdir(parents=True)
    (parent/'idVendor').write_text('1234')
    (parent/'idProduct').write_text('5678')
    (node/'bInterfaceClass').write_text('01\n')
    (node/'authorized').write_text('1\n')
    (parent.parent/'1-3:1.0').symlink_to(node)
    item=tools.manager.device_inventory(root)[0]
    state=tools.usb_interface_state(item,root)
    assert state==(node.stat().st_ino,1)
    class AudioChannel:
        def __init__(self): self.packet=b''
        def sendall(self,packet):
            self.packet=packet
            (node/'authorized').write_text(str(packet[2])+'\n')
        def recv(self,n): return b'\0'
    channel=AudioChannel()
    with patch.object(tools,'prompt',side_effect=['g','s','']) as display:
        tools.device_properties(root,channel)
    assert 'USB audio: Allowed' in display.call_args_list[0].args[1][-1]
    assert 'Audio or camera use may be interrupted.' in display.call_args_list[1].args[1]
    assert channel.packet[:3]==b'\0j\0' and channel.packet[11:]==b'1-3:1.0\0'
    assert tools.usb_interface_state(item,root)==(state[0],0)
    (node/'bInterfaceClass').write_text('03\n')
    assert tools.usb_interface_state(item,root) is None
    assert tools.usb_interface_state({**item,'class':'03'},root) is None
    assert tools.usb_interface_state({**item,'class':'08'},root) is None
    with patch.object(tools,'prompt',return_value='') as display:
        tools.device_properties(root,channel)
    assert display.call_args.args[2]=='Troubleshoot'

# USB printer interfaces have a distinct owner-gated opcode. HID and storage
# remain read-only and cannot be changed through this interface.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    parent=root/'sys/bus/usb/devices/1-4'
    node=parent/'1-4:1.0'
    node.mkdir(parents=True)
    (parent/'idVendor').write_text('1234')
    (parent/'idProduct').write_text('5678')
    (node/'bInterfaceClass').write_text('07\n')
    (node/'authorized').write_text('1\n')
    (parent.parent/'1-4:1.0').symlink_to(node)
    item=tools.manager.device_inventory(root)[0]
    state=tools.usb_interface_state(item,root)
    assert state==(node.stat().st_ino,1)
    class PrinterChannel:
        def __init__(self): self.packet=b''
        def sendall(self,packet):
            self.packet=packet
            (node/'authorized').write_text(str(packet[2])+'\n')
        def recv(self,n): return b'\0'
    channel=PrinterChannel()
    with patch.object(tools,'prompt',side_effect=['g','s','']) as display:
        tools.device_properties(root,channel)
    assert 'USB printer: Allowed' in display.call_args_list[0].args[1][-1]
    assert 'printer device may disconnect' in display.call_args_list[1].args[1][2]
    assert channel.packet[:3]==b'\0l\0'
    assert tools.usb_interface_state(item,root)==(state[0],0)

print('Owner USB audio/video/printer scope, warnings, packet and state readback passed.')

with tempfile.TemporaryDirectory() as tmp, patch.object(tools,'BASE',Path(tmp)):
    (tools.BASE/'interval1').write_text('60')
    (tools.BASE/'pause1').touch()
    with patch.object(tools,'prompt',return_value='') as display:
        tools.service_details(1)
    assert display.call_args.args[1]==['Downloads scans','Schedule: 60 min / Auto paused',
        'Requires Shield and definitions.','Job lock: Not observed / snapshot','Last: Unknown']
    (tools.BASE/'pause1').unlink()
    with patch.object(tools,'prompt',return_value='') as display:
        tools.service_details(1)
    assert 'Schedule: 60 min / Automatic' in display.call_args.args[1]
    (tools.BASE/'interval1').write_text('invalid')
    with patch.object(tools,'prompt',return_value='') as display:
        tools.service_details(1)
    assert 'Schedule: Off / Manual only' in display.call_args.args[1]
    (tools.BASE/'pause1').touch()
    with patch.object(tools,'prompt',return_value='') as display:
        tools.service_details(1)
    assert 'Schedule: Off / Manual / auto paused' in display.call_args.args[1]
    with patch.object(tools,'prompt',side_effect=['>','r','<','']) as display:
        tools.service_details(1)
    assert [call.args[1][0] for call in display.call_args_list]==[
        'Downloads scans','Storage reports','Storage reports','Downloads scans']
    with patch.object(tools,'prompt',side_effect=['2','d','']), \
         patch.object(tools,'service_details',return_value=1) as details:
        tools.gui('Services Manager')
    details.assert_called_once_with(1)
    with patch.object(tools,'prompt',side_effect=['d','>','','g','s','','']), \
         patch.object(tools,'scheduled',return_value='done') as run:
        tools.gui('Services Manager')
    run.assert_called_once_with(1)
print('Session-service details show configuration and dependencies.')

# A lock snapshot observes without taking a lock or starting a job. A missing
# lock file differs from a missing lock table, and symlinks are never followed.
with tempfile.TemporaryDirectory() as tmp, patch.object(tools,'BASE',Path(tmp)):
    import fcntl
    locks=tools.BASE/'proc-locks'
    locks.write_text('')
    assert tools.job_lock_snapshot(0,locks)=='Not observed'
    lock=tools.BASE/'job-0.lock'
    lock.touch()
    info=lock.stat()
    ident=f'{os.major(info.st_dev):x}:{os.minor(info.st_dev):x}:{info.st_ino}'
    locks.write_text(f'1: FLOCK ADVISORY WRITE 42 {ident} 0 EOF\n')
    assert tools.job_lock_snapshot(0,locks)=='Held'
    # Overlayfs can expose the same inode under a different device number in
    # /proc/locks. Resolve the owning process's fd without taking a lock.
    fakeproc=tools.BASE/'fakeproc'
    (fakeproc/'42/fd').mkdir(parents=True)
    (fakeproc/'42/fd/3').symlink_to(lock)
    locks.write_text(f'1: FLOCK ADVISORY WRITE 42 ff:ff:{info.st_ino} 0 EOF\n')
    assert tools.job_lock_snapshot(0,locks,fakeproc)=='Held'
    with patch.object(tools.os,'scandir',side_effect=PermissionError):
        assert tools.job_lock_snapshot(0,locks,fakeproc)=='Unknown'
    (fakeproc/'42/fd/3').unlink()
    assert tools.job_lock_snapshot(0,locks,fakeproc)=='Not observed'
    (fakeproc/'42/fd').rmdir()
    assert tools.job_lock_snapshot(0,locks,fakeproc)=='Unknown'
    locks.write_text(f'1: -> FLOCK ADVISORY WRITE 42 {ident} 0 EOF\n')
    assert tools.job_lock_snapshot(0,locks)=='Not observed'
    locks.write_text('1: FLOCK bad\n')
    assert tools.job_lock_snapshot(0,locks)=='Unknown'
    locks.write_bytes(b'\xff')
    assert tools.job_lock_snapshot(0,locks)=='Unknown'
    assert tools.job_lock_snapshot(0,tools.BASE/'missing')=='Unknown'
    assert tools.job_lock_snapshot(-1,locks)=='Unknown'
    with lock.open('r') as held:
        fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert tools.job_lock_snapshot(0)=='Held'
        with patch.object(tools,'prompt',return_value='') as display:
            tools.service_details(0)
        assert 'Job lock: Held / snapshot' in display.call_args.args[1]
    lock.unlink()
    lock.symlink_to(locks)
    assert tools.job_lock_snapshot(0,locks)=='Unknown'
print('Session job advisory-lock snapshots passed.')

# A manual run and worker run cannot overlap the same job. Locks are
# per job and released after exceptions; the file remains to avoid unlink races.
with tempfile.TemporaryDirectory() as tmp, patch.object(tools,'BASE',Path(tmp)):
    def nested(index):
        assert tools.scheduled(index)=='Already running.'
        with patch.object(tools,'_run_scheduled',return_value='other job'):
            assert tools.scheduled((index+1)%3)=='other job'
        return 'complete'
    with patch.object(tools,'_run_scheduled',side_effect=nested):
        assert tools.scheduled(0)=='complete'
    def other_process(index):
        script=("import sys; from pathlib import Path; "
                "sys.path.insert(0,sys.argv[1]); import tools; "
                "tools.BASE=Path(sys.argv[2]); "
                "assert tools.job_lock_snapshot(0)=='Held'; "
                "assert tools.scheduled(0)=='Already running.'")
        tools.subprocess.run([sys.executable,'-c',script,sys.path[0],str(tools.BASE)],
                             check=True,timeout=10)
        return 'complete'
    with patch.object(tools,'_run_scheduled',side_effect=other_process):
        assert tools.scheduled(0)=='complete'
    with patch.object(tools,'_run_scheduled',side_effect=ValueError('failed')):
        try:
            tools.scheduled(0)
            assert False, 'failure should propagate'
        except ValueError:
            pass
    with patch.object(tools,'_run_scheduled',return_value='retry'):
        assert tools.scheduled(0)=='retry'
    for bad in (-1,3,'1'):
        try:
            tools.scheduled(bad)
            assert False, 'unknown job should be rejected'
        except ValueError:
            pass
    (tools.BASE/'job-1.lock').unlink()
    (tools.BASE/'job-1.lock').symlink_to(tools.BASE/'job-0.lock')
    try:
        tools.scheduled(1)
        assert False, 'symlink lock should be rejected'
    except OSError:
        pass
print('Per-session job overlap, retry and lock safety passed.')

# Read only bounded, labelled regular-file tails, even when a path names a
# symlink or FIFO. Ordering is newest within each source, not across sources.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    first,second=root/'events',root/'syslog'
    first.write_bytes(b'older\nnewer\x1b[31m\n')
    second.write_text('system\n')
    link=root/'link'
    link.symlink_to(first)
    fifo=root/'fifo'
    os.mkfifo(fifo)
    assert tools.event_rows('',[first,link,fifo,second])==[
        'events: newer?[31m','events: older','syslog: system']
    assert tools.event_rows('NEWER',[first])==['events: newer?[31m']
    first.write_bytes(b'x'*131072+b'\ncomplete\n')
    assert tools.event_rows('',[first])==['events: complete']
    first.write_bytes(b'x\n'+b'complete\n'+b'y'*131062+b'\n')
    assert tools.event_rows('complete',[first])==['events: complete']
    first.write_text('z'*600+'\n')
    row=tools.event_rows('',[first])[0]
    assert row=='events: '+'z'*512+'…'
    first.write_text('entry\n'*2100)
    assert len(tools.event_rows('',[first]))==2000
    assert tools.event_rows('',[link,fifo])==['No matching readable events']
print('Event tails are bounded, labelled and skip unsafe or incomplete inputs.')

# Last return is a bounded historical observation, not a success or health
# claim; an overlapping attempt must not replace the currently running result.
with tempfile.TemporaryDirectory() as tmp, patch.object(tools,'BASE',Path(tmp)):
    assert tools.last_job_return(0)=='Unknown' and tools.last_job_return(3)=='Unknown'
    with patch.object(tools.time,'strftime',return_value='2026-01-02 03:04'), \
         patch.object(tools,'_run_scheduled',return_value='Not scanned'):
        assert tools.scheduled(0)=='Not scanned'
    assert tools.last_job_return(0)=='Returned 2026-01-02 03:04 UTC'
    assert (tools.BASE/'job-0.last').stat().st_mode & 0o777==0o600
    with patch.object(tools.time,'strftime',return_value='2026-01-03 04:05'), \
         patch.object(tools,'_run_scheduled',side_effect=OSError('fixture')):
        try:
            tools.scheduled(0)
            raise AssertionError('job error was swallowed')
        except OSError:
            pass
    assert tools.last_job_return(0)=='Error 2026-01-03 04:05 UTC'
    def overlap(index):
        assert tools.scheduled(index)=='Already running.'
        assert tools.last_job_return(index)=='Error 2026-01-03 04:05 UTC'
        return 'returned'
    with patch.object(tools,'_run_scheduled',side_effect=overlap), \
         patch.object(tools.time,'strftime',return_value='2026-01-04 05:06'):
        assert tools.scheduled(0)=='returned'
    assert tools.last_job_return(0)=='Returned 2026-01-04 05:06 UTC'
    with patch.object(tools,'_run_scheduled',return_value='still runs'), \
         patch.object(tools.os,'replace',side_effect=OSError('disk full')):
        assert tools.scheduled(0)=='still runs'
    assert tools.last_job_return(0)=='Returned 2026-01-04 05:06 UTC'
    assert not list(tools.BASE.glob('.job-result-*'))
    record=tools.BASE/'job-0.last'
    record.write_text('returned 2026-99-50 55:99')
    assert tools.last_job_return(0)=='Unknown'
    record.write_text('returned '+('x'*100))
    assert tools.last_job_return(0)=='Unknown'
    record.unlink()
    record.symlink_to(tools.BASE/'job-0.lock')
    assert tools.last_job_return(0)=='Unknown'
    with patch.object(tools,'prompt',return_value='') as display:
        tools.service_details(0)
    assert 'Last: Unknown' in display.call_args.args[1]
    assert all(len(row)<=42 for row in display.call_args.args[1])
print('Service last-return records are bounded, private and best effort.')

# Exercise scheduler decisions without sleeping, launching real jobs or touching
# a real user profile. Paused jobs resume on the next poll; interval edits reset
# their deadlines; failed jobs must not crash the worker.
with tempfile.TemporaryDirectory() as tmp, patch.object(tools,'BASE',Path(tmp)):
    (tools.BASE/'interval0').write_text('5')
    (tools.BASE/'interval1').write_text('5')
    (tools.BASE/'interval5').write_text('invalid')
    (tools.BASE/'pause1').touch()
    cycles=iter(range(3))
    def tick(_):
        cycle=next(cycles)
        if cycle==0:
            (tools.BASE/'pause1').unlink()
        elif cycle==1:
            (tools.BASE/'interval0').write_text('10')
        else:
            raise StopIteration
    with patch.object(tools,'scheduled',return_value='done') as run, \
         patch.object(tools,'event') as log, \
         patch.object(tools.time,'monotonic',return_value=100), \
         patch.object(tools.time,'sleep',side_effect=tick):
        try:
            tools.worker()
        except StopIteration:
            pass
    assert [call.args[0] for call in run.call_args_list]==[0,1,0]
    assert log.call_args_list[0].args==('Session started',)
with tempfile.TemporaryDirectory() as tmp, patch.object(tools,'BASE',Path(tmp)):
    (tools.BASE/'interval0').write_text('5')
    with patch.object(tools,'scheduled',side_effect=OSError('fixture')), \
         patch.object(tools,'event') as log, \
         patch.object(tools.time,'monotonic',return_value=100), \
         patch.object(tools.time,'sleep',side_effect=StopIteration):
        try:
            tools.worker()
        except StopIteration:
            pass
    assert any(call.args==('Hardware reports failed',) for call in log.call_args_list)
print('Session worker pause, resume, scheduling and failure isolation passed.')

# Empty device views must really rescan when Refresh is selected.
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    def device_prompt(title,rows,action=''):
        if 'No PCI devices' in rows[0]:
            node=root/'sys/bus/pci/devices/0000:00:02.0'
            node.mkdir(parents=True)
            (node/'class').write_text('0x030000')
            return 'r'
        assert 'PCI / 0000:00:02.0' in rows[0]
        return ''
    with patch.object(tools,'prompt',side_effect=device_prompt) as display:
        tools.device_properties(root)
    assert display.call_count==2
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    def radio_prompt(title,rows,action=''):
        if 'No Wi-Fi' in rows[0]:
            node=root/'rfkill0'
            node.mkdir()
            for key,value in dict(type='wlan',name='adapter',soft='0',hard='0').items():
                (node/key).write_text(value)
            return 'r'
        assert 'wlan / rfkill0' in rows[0]
        return ''
    with patch.object(tools,'prompt',side_effect=radio_prompt) as display:
        tools.radio_controls(MagicMock(),root)
    assert display.call_count==2
print('Empty device and radio views rescan after Refresh.')
