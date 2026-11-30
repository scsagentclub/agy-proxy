"""Pinned official artifacts and portable, regenerable download ranges."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOWNLOADS = ROOT / 'downloads'
RELEASES = json.loads((ROOT / 'releases.json').read_text())['artifacts']


def parts_for(name):
    size = RELEASES[name]['size']
    chunk = 2 * 1024 * 1024
    return [
        {'name': name, 'path': DOWNLOADS / f'{name}.{index:03}.part',
         'start': start, 'size': min(chunk, size - start)}
        for index, start in enumerate(range(0, size, chunk))
    ]
