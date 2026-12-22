"""Check installed-VM title recognition against the desktop renderer."""
import os
import subprocess
import sys

from installed import title_matches

for title in ('Device Manager','Device properties','Troubleshooting','Services Manager','Service details','Run once'):
    env = dict(os.environ, TOOL_TITLE='Tools: '+title, TOOL_ACTION='Troubleshoot',
               TOOL_ROWS='1 / 1\nPCI / 0000:00:02.0\nDriver: bound')
    frame = subprocess.check_output([sys.argv[1], 'tool'], env=env)
    pixels = bytearray(len(frame)//4*3)
    for channel in range(3):
        pixels[channel::3] = frame[2-channel::4]
    ppm = b'P6\n960 600\n255\n'+pixels
    assert title_matches(ppm,title), title
    assert not title_matches(ppm,'Not this title'), title
print('Installed VM device-title recognition matches rendered dialogs.')
