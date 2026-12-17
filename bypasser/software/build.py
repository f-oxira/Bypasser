"""Build the offline utility catalogue from checked-in HTML, without network access."""
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo


# Increment versions for changed payloads. These notes are part of the signed
# index, not a release description retrieved from an unauthenticated feed.
UPDATES = {
    'calculator': ('3', 'Keypad and keyboard calculations with a 20-entry history.'),
    'timer': ('3', 'Pause, resume or restart the countdown. Reset returns to the chosen duration.'),
}


def build(dest):
    dest.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).parent
    catalog = {}
    for pkg, title, description in [('calculator','Calculator','Add, subtract, multiply and divide'),
                                    ('contrast','Contrast','Check text and background accessibility'),
                                    ('dates','Date distance','Count days between two dates'),
                                    ('split','Split bill','Divide a bill and tip to the penny'),
                                    ('stopwatch','Stopwatch','Measure elapsed time and record laps'),
                                    ('words','Word count','Count words, characters and reading time'),
                                    ('converter','Converter','Convert distance, weight and temperature'),
                                    ('timer','Timer','Run a countdown with a visual alert')]:
        path = dest / (pkg+'.zip')
        with ZipFile(path,'w') as z:
            z.writestr(ZipInfo('share/index.html'), (source/'base.html').read_text().replace('TITLE',title)
                       + (source/(pkg+'.html')).read_text())
            z.writestr(ZipInfo('bin/'+pkg), '''#!/bin/sh
exec /opt/brave.com/brave/brave --user-data-dir="$HOME/.config/bpm-tools" --no-first-run --disable-gpu --ozone-platform=x11 --app="file://$HOME/.local/share/bpm/''' + pkg + '''/share/index.html"
''')
        version, changes = UPDATES.get(pkg, ('2', 'New desktop layout and keyboard focus.'))
        catalog[pkg] = dict(title=title, description=description, app=pkg, version=version,
                            changes=changes, bytes=path.stat().st_size,
                            sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    (dest/'index.json').write_text(json.dumps(catalog, indent=2))


if __name__ == '__main__':
    build(Path(sys.argv[1]))
