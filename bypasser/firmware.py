"""Stage selected radio families, never copy an entire host firmware tree."""
from pathlib import Path
import argparse
import hashlib
import shutil

# Requested by built-in drivers, including combo cards with a separate USB BT function.
FAMILIES = {
    'Intel Wi-Fi': ('iwlwifi-*.ucode', 'iwlwifi-*.pnvm', 'intel/iwlwifi/*.ucode', 'intel/iwlwifi/*.pnvm'),
    'Intel Bluetooth': ('intel/ibt-*.sfi', 'intel/ibt-*.ddc', 'intel/ibt-*.bseq'),
    'Realtek': ('rtw88/*.bin', 'rtl_bt/*.bin'),
    'MediaTek': ('mediatek/*MT7961*.bin', 'mediatek/*mt7961*.bin', 'mediatek/*MT7922*.bin'),
    'Atheros USB': ('ath9k_htc/*.fw', 'htc_*.fw', 'ar3k/*.dfu'),
    'Regulatory database': ('regulatory.db', 'regulatory.db.p7s'),
}


def stage(source, target):
    source = source.resolve(strict=True)
    manifest = []
    for family, patterns in FAMILIES.items():
        matches = {f for pattern in patterns for suffix in ('', '.xz', '.zst')
                   for f in source.glob(pattern + suffix)}
        count = 0
        for f in sorted(matches):
            if not f.is_file() or not f.resolve().is_relative_to(source):
                continue
            rel = f.relative_to(source)
            dest = target / 'lib/firmware' / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dest)
            manifest.append(f'{hashlib.sha256(dest.read_bytes()).hexdigest()}  {rel}')
            count += 1
        print(f'{family}: {count} files')
    if not manifest:
        raise SystemExit('No matching radio firmware; check FIRMWARE_DIR')
    docs = target / 'usr/share/licenses/radio-firmware'
    docs.mkdir(parents=True, exist_ok=True)
    (docs / 'SHA256SUMS').write_text('\n'.join(manifest)+'\n')
    for pattern in ('LICENCE*', 'LICENSE*', 'WHENCE'):
        for f in source.glob(pattern):
            if f.is_file() and f.resolve().is_relative_to(source):
                shutil.copyfile(f, docs / f.name)
    for package in ('linux-firmware', 'wireless-regdb'):
        copyright_file = Path('/usr/share/doc') / package / 'copyright'
        if copyright_file.exists():
            shutil.copyfile(copyright_file, docs / (package + '.copyright'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    args = parser.parse_args()
    stage(args.source, args.target)
