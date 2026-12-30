"""Boot the unmodified ISO and exercise the framebuffer via QEMU's monitor."""
import json
import os
from pathlib import Path
import subprocess
import time


def read_reply(vm):
    for line in vm.stdout:
        data = json.loads(line)
        if 'error' in data:
            raise RuntimeError(data['error'])
        if 'event' not in data:
            return data
    raise RuntimeError('VM exited before completing the desktop test')


def command(vm, name, **args):
    print(json.dumps({'execute': name, 'arguments': args}), file=vm.stdin, flush=True)
    return read_reply(vm)


def send(vm, *keys):
    command(vm, 'send-key', keys=[{'type': 'qcode', 'data': key} for key in keys])
    time.sleep(0.25)


PANEL = '17181d'  # style.h: panel_color
TERMINAL = '0c0e14'  # terminal.h: draw_terminal


def matches_screen(frame, color, surface=PANEL):
    return frame.count(bytes.fromhex(color)) >= 1300 and frame.count(bytes.fromhex(surface)) > 40000


def wait_screen(vm, path, color, timeout, surface=PANEL):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        command(vm, 'screendump', filename=str(path))
        # Match the active button fill and window surface. Require the dark
        # panel as well so the firmware splash cannot satisfy this test.
        frame = path.read_bytes()
        if matches_screen(frame, color, surface):
            return
        time.sleep(1)
    resolution = frame.split(b'\n', 2)[1][:32]
    raise TimeoutError(f'Desktop did not reach {path.name}: {resolution!r}, '
                       f'{frame.count(bytes.fromhex(color))} accent pixels, '
                       f'{frame.count(bytes.fromhex(surface))} surface pixels')


def browser(vm, out):
    # The local first-run page is unique to Brave and requires no network.
    send(vm,'8')
    wait_screen(vm,out/'brave.ppm','bb1031',240,surface='242028')
    send(vm,'ctrl','bracket_right')
    wait_screen(vm,out/'browser-return.ppm','b83413',40)
    print('Brave rendered its offline page via Xvfb and returned to the desktop.')


def main():
    out = Path(__file__).resolve().parents[1] / 'out'
    args = ['qemu-system-x86_64', '-m', '4096', '-vga', 'std', '-display', 'none',
            '-nic', 'none', '-qmp', 'stdio', '-serial', 'none', '-no-reboot',
            '-cdrom', os.environ.get('TEST_REPLAY_ISO',str(out / 'bypasser.iso'))]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as vm:
        try:
            read_reply(vm)
            command(vm, 'qmp_capabilities')
            wait_screen(vm, out / 'welcome.ppm', 'ce1028', 360)
            send(vm, '7')
            send(vm, 'p')
            wait_screen(vm, out / 'settings.ppm', 'b83413', 15)
            send(vm, '3')
            send(vm, 'v')
            # The large inventory panel is unique to the separate manager process.
            wait_screen(vm, out / 'manager.ppm', 'b83413', 30, surface='202024')
            send(vm, 'esc')
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                command(vm, 'screendump', filename=str(out / 'system.ppm'))
                screen = (out / 'system.ppm').read_bytes()
                if (screen.count(bytes.fromhex('202024')) < 40000 and
                        screen.count(bytes.fromhex(PANEL)) > 40000):
                    break
                time.sleep(.25)
            else:
                raise TimeoutError('System Manager did not return to desktop')
            send(vm, '1')
            wait_screen(vm, out / 'terminal.ppm', 'b83413', 15, surface=TERMINAL)
            send(vm, 'ctrl', 'bracket_right')
            if os.environ.get('CHECK_BROWSER')=='true':
                browser(vm,out)
            send(vm, '4')
            send(vm, 'y')
            if vm.wait(timeout=30):
                raise RuntimeError('VM exited with an error')
        finally:
            if vm.poll() is None:
                vm.kill()
    print('ISO reached the desktop, changed palette and powered off.')


if __name__ == '__main__':
    main()
