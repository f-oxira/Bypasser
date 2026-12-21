"""Check the experimental user guides' local links and safety boundaries."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parents[2]
guides = [root/'docs'/name for name in ('installation.md', 'user-manual.md', 'recovery.md', 'requirements.md', 'redistribution-review.md', 'release-channels.md')]
for guide in guides:
    text = guide.read_text(encoding='utf-8')
    for address in re.findall(r'\]\(([^)]+)\)', text):
        url = urlsplit(address)
        if url.scheme or url.netloc:
            raise AssertionError(f'{guide.name}: unexpected external link {address}')
        target = (guide.parent/unquote(url.path)).resolve() if url.path else guide
        if not target.is_file() or not target.is_relative_to(root):
            raise AssertionError(f'{guide.name}: missing or out-of-tree link {address}')
        if url.fragment:
            headings = re.findall(r'^#{1,6}\s+(.+?)\s*$', target.read_text(encoding='utf-8'), re.M)
            anchors = [re.sub(r'[^\w\- ]', '', heading.lower()).replace(' ', '-') for heading in headings]
            if unquote(url.fragment) not in anchors:
                raise AssertionError(f'{guide.name}: missing heading {address}')

installation, manual, recovery, requirements, redistribution, channels = (guide.read_text(encoding='utf-8').lower() for guide in guides)
assert 'physical' in installation and 'irreversible' in installation and 'unsigned' in installation
assert 'temporary' in manual and 'not' in manual and 'luks' in manual
assert 'luks' in recovery and 'backup' in recovery and 'not' in recovery
assert 'physical' in requirements and 'not established' in requirements and '4096' in requirements
assert 'not legal' in redistribution and 'over-inclusive' in redistribution and 'independent legal approval' in redistribution
assert 'does not provide separate' in channels and 'both' in (root/'bypasser/README.md').read_text(encoding='utf-8').lower()
print('Experimental guide links and core safety boundaries passed.')
