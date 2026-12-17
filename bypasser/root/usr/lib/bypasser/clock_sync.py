"""Coarse opt-in wall-clock correction, not a precision or bootstrap time source."""
from email.utils import parsedate_to_datetime
import http.client
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time

ENABLED = Path('/etc/bypasser-clock')
READY = Path('/run/firewall-ready')
STATUS = Path('/run/clock-synced')
SOURCES = ('www.google.com', 'www.cloudflare.com')


def sample(host):
    start = time.monotonic()
    conn = http.client.HTTPSConnection(host, timeout=4, context=ssl.create_default_context())
    try:
        conn.request('HEAD', '/', headers={'Cache-Control':'no-cache', 'Connection':'close'})
        reply = conn.getresponse()
        if reply.status not in (200, 301, 302) or reply.getheader('Age','0') != '0':
            raise ValueError('Unavailable or stale response')
        date = parsedate_to_datetime(reply.getheader('Date',''))
        if date.tzinfo is None or time.monotonic()-start > 5:
            raise ValueError('Unusable response')
        return int(date.timestamp())
    finally:
        conn.close()


def query(host):
    # Only a fixed-size timestamp crosses from the unprivileged network worker.
    result = subprocess.run([sys.executable, '-I', __file__, 'sample', host],
                            user=65534, group=65534, extra_groups=[], cwd='/', env={},
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=7, check=True)
    if len(result.stdout)!=11 or not result.stdout[:10].isdigit() or result.stdout[-1:]!=b'\n':
        raise ValueError('Malformed response')
    return int(result.stdout)


def sync(enabled, fetch, wall, elapsed, set_clock):
    if not enabled():
        return False
    start = elapsed()
    first = fetch(SOURCES[0])
    midpoint = elapsed()
    if not enabled():
        return False
    second = fetch(SOURCES[1])
    end = elapsed()
    if end-start>12 or abs(first+(end-midpoint)-second)>3:
        return False
    delta = second-wall()
    if abs(delta)>300 or not enabled():
        return False
    if abs(delta)>2:
        set_clock(time.CLOCK_REALTIME, second)
    return True


def enabled():
    return ENABLED.is_file() and READY.is_file() and not Path('/run/recovery-mode').exists()


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='sample' and sys.argv[2] in SOURCES and os.getuid()==65534:
        print(sample(sys.argv[2]))
    elif len(sys.argv)==1 and not os.getuid():
        STATUS.unlink(missing_ok=True)
        if not sync(enabled, query, time.time, time.monotonic, time.clock_settime):
            raise SystemExit(1)
        STATUS.touch()
    else:
        raise SystemExit(1)
