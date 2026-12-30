"""Check QEMU screen expectations against the actual framebuffer renderer."""
import subprocess
import sys

from boot import matches_screen, TERMINAL


def render(key):
    bgra = subprocess.check_output([sys.argv[1], key])
    rgb = bytearray(len(bgra) // 4 * 3)
    for channel in range(3):
        rgb[channel::3] = bgra[2-channel::4]
    return rgb


welcome = render('H')
assert matches_screen(welcome, 'ce1028')
assert not matches_screen(welcome, 'ce1028', TERMINAL)
assert matches_screen(render('1'), 'ce1028', TERMINAL)
