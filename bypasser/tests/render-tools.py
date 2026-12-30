"""Render the real desktop prompt with offline, synthetic data only."""
import os
from pathlib import Path
import subprocess

pages = {
 'Control Panel': ('Open','> System Manager','  Device Manager','  Driver Manager','  Disk Management'),
 'Disk Cleanup': ('Review','26 files / 12.83 MiB','Only items older than 30 days:','Thumbnails, hardware reports, old log','No downloads or personal documents.'),
 'Disk Optimisation': ('Run TRIM','Installed system','System: 82.0 of 128.0 GiB free','Home: 82.0 of 128.0 GiB free','TRIM unused blocks on system volume.','Unsupported devices are left alone.'),
 'Clock': ('Set alarm','Local  Tue 15 Dec  16:30','Asia/Tokyo','Wed 16 Dec  01:30','Alarm: 2026-12-16 08:30','Prev / Next changes city.'),
 'Driver Manager': ('Export report','Page 1 / 4','Kernel   /   Linux','PCI   /   12 devices, 5 drivers','nvme','xhci_hcd'),
 'Task Manager': ('18 43 23 1 4 0 1 1 m','brave\t142\tRunning\t8.4%\t824 MB','discord\t306\tRunning\t4.1%\t513 MB','vlc\t239\tRunning\t2.2%\t192 MB','desk\t93\tRunning\t0.6%\t68 MB','python3\t201\tSleeping\t0.1%\t19 MB','sh\t98\tSleeping\t0.0%\t2 MB'),
 'Resource Monitor': ('','Page 1 / 5','Logical CPUs: 8','RAM: 5.1 of 8.0 GiB available','Load 1/5/15 min: 0.21 / 0.30 / 0.42','DRM render nodes: 1'),
 'Event Viewer': ('Export report','Page 1 / 1','12-17 14:52 Hardware reports completed','12-17 14:47 Schedule changed','12-17 14:41 Camera capture saved','12-17 14:30 Session started'),
 'Task Scheduler': ('Cycle interval','> Hardware reports: 60 min','  Downloads scans: Off','  Storage reports: 1440 min'),
 'Services Manager': ('@Pause / allow','> Hardware reports: Allowed / 60 min','  Downloads scans: Paused / Off','  Storage reports: Allowed / 1440 min'),
 'Startup Apps Manager': ('Pause / allow','> Hardware reports: Allowed / Off','  Downloads scans: Allowed / Off','  Package sync: Allowed','  OS checks: Allowed','  App notices: Paused'),
 'Camera': ('Start','10 seconds / Prev or Next to change','Saved in Pictures','Live studio opens the input device.'),
 'Sound Recorder': ('Start','30 seconds / Prev or Next to change','Saved in Music','Live studio opens the input device.'),
 'Device Manager': ('@Export report','Page 1 / 5','Secure Boot: Enabled','Storage: Detected','Framebuffer: Detected','Wi-Fi: Detected'),
 'Disk Management': ('Export report','Page 1 / 3','Installed system','Snapshots are not safe-to-format checks.','System: 82.0 of 128.0 GiB free','Home: 82.0 of 128.0 GiB free'),
 'Help and Support': ('','Page 1 / 4','Ctrl+Space: search Start','6: Atlas files / 1: Terminal','7: Settings / 2: Quill Notes','Ctrl+K: Clips / Ctrl+R: Record'),
 'Firewall Manager': ('Reapply','Reapply the shipped firewall policy.','Drops unsolicited inbound traffic.','Replaces temporary local rule changes.'),
 'Font Manager': ('Install','Download / 1 of 12','Example.ttf','','User fonts for fontconfig clients only.','Install only files you trust.'),
 'Calendar': ('Set event','1 31 18','Friday 18 December 2026','10:30 Team meeting','',''),
 'VPN Manager': ('Connect','WireGuard / profile 1 of 3','Interface down','Private subnet only. Not full VPN.','Interface status is not a handshake.'),
 'Printer Manager': ('Print PDF','printer.example','Idle / Documents PDFs','Project notes.pdf'),
}
root=Path('previews/apps')
# Synthetic page raster: exercise the viewer without relying on a host PDF.
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['convert','-size','700x940','xc:white','-font','DejaVu-Sans','-fill','#241f32','-pointsize','50','-annotate','+70+140','Project notes','-pointsize','28','-annotate','+70+210','December 2026   /   Progress report','-fill','#c01638','-draw','rectangle 70,260 630,266','-fill','#242234','-annotate','+70+360','01    Review the launch checklist','-annotate','+70+440','02    Test capture and playback','-annotate','+70+520','03    Check the backup schedule',tmp+'/page.png'],check=True)
    (root/'pdf-reader').mkdir(exist_ok=True)
    frame=subprocess.check_output(['out/render','pdf'],env=dict(os.environ,HOME=tmp))
    subprocess.run(['convert','-size','960x600','-depth','8','bgra:-','-alpha','off','-strip',root/'pdf-reader/preview.png'],input=frame,check=True)
pages['Remote Desktop']=('Open','Google Remote Desktop','Mode: access','Previous / Next changes mode.','Outgoing connections only.')
for name in ('Gmail','Password Manager'):
    pages[name]=('launcher',)
for name,mode in [('Local Users','users'),('Backups','backups'),('Recovery','factory'),('System Versions','versions'),('App Permissions','permissions'),('Bluetooth','bluetooth'),('Wi-Fi','wifi'),('Clipboard Manager','clipboard'),('Screenshot Tool','shot'),('Volume Mixer','mixer'),('Update Manager','update-list'),('Hardware Diagnostics','hardware'),('Shield','shield'),('Settings','settings')]:
    pages[name]=(mode,)
for name, (action,*rows) in pages.items():
    folder=root/name.lower().replace(' ','-')
    folder.mkdir(exist_ok=True)
    env=dict(os.environ,TOOL_TITLE='Tools: '+name if rows else name,TOOL_ACTION=action,TOOL_ROWS='\n'.join(rows))
    frame=subprocess.check_output(['out/render','tool' if rows else action],env=env)
    subprocess.run(['convert','-size','960x600','-depth','8','bgra:-','-alpha','off','-strip',folder/'preview.png'],input=frame,check=True)


# Illustrative PCI properties only; this is not a detected or verified device.
env=dict(os.environ, TOOL_TITLE='Tools: Device properties', TOOL_ACTION='Troubleshoot',
         TOOL_ROWS='1/8  PCI / 0000:00:02.0\nClass: 0x030000 / Display\nPCI vendor:device 1af4:1050\nDriver: virtio-pci\nStatus: Bound / not tested')
frame=subprocess.check_output(['out/render','tool'],env=env)
subprocess.run(['convert','-size','960x600','-depth','8','bgra:-','-alpha','off','-strip',root/'device-manager/properties.png'],input=frame,check=True)

env=dict(os.environ, TOOL_TITLE='Tools: Service details', TOOL_ACTION='',
         TOOL_ROWS='Downloads scans\nSchedule: 60 min\nMode: Auto paused / session only\nRequires Shield and definitions.\nJob lock: Not observed / snapshot')
frame=subprocess.check_output(['out/render','tool'],env=env)
subprocess.run(['convert','-size','960x600','-depth','8','bgra:-','-alpha','off','-strip',root/'services-manager/details.png'],input=frame,check=True)

# The media previews use generated test inputs, never a developer device.
import math
import struct
with tempfile.TemporaryDirectory() as tmp:
    sample=Path(tmp)/'sample'
    for title,folder in [('Camera','camera'),('Sound Recorder','sound-recorder')]:
        if folder=='camera':
            subprocess.run(['convert','previews/desktop/home-screen.png','-resize','640x360!','jpeg:'+str(sample)],check=True)
        else:
            sample.write_bytes(b''.join(struct.pack('<h',int(28000*math.sin(i*.16)*math.sin(i*.006)**2)) for i in range(1600)))
        frame=subprocess.check_output(['out/render','studio'],env=dict(os.environ,TOOL_TITLE=title,TOOL_FRAME=str(sample)))
        subprocess.run(['convert','-size','960x600','-depth','8','bgra:-','-alpha','off','-strip',root/folder/'studio.png'],input=frame,check=True)
