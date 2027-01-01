#!/usr/bin/env python3
"""Verify upstream hashes and install only the requested official executable."""
import gzip
import hashlib
from pathlib import Path
import shutil
import argparse
import platform
import tarfile
from artifacts import ROOT, DOWNLOADS, RELEASES, parts_for


def install(name):
    target = ROOT / 'bin' / name
    if target.exists():
        print(name + ': executable already exists; preserved ' + str(target))
        return
    selected = parts_for(name)
    if any(not Path(p['path']).exists() or Path(p['path']).stat().st_size != p['size'] for p in selected):
        raise SystemExit(name + ': download not complete')
    archive = DOWNLOADS / (name + '.archive.gz')
    algorithm, expected = RELEASES[name]['hash_algorithm'], RELEASES[name]['hash']
    digest = hashlib.new(algorithm)
    with archive.open('wb') as dest:
        for part in selected:
            with Path(part['path']).open('rb') as source:
                while data := source.read(1024 * 1024):
                    digest.update(data)
                    dest.write(data)
    if digest.hexdigest() != expected:
        raise SystemExit(name + ': upstream checksum mismatch; installation stopped')
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = target.with_suffix('.new')
    if name == 'mihomo':
        with gzip.open(archive, 'rb') as source, staged.open('wb') as dest:
            shutil.copyfileobj(source, dest)
    else:
        with tarfile.open(archive, 'r:gz') as tar:
            entry = tar.getmember('antigravity')
            if not entry.isfile():
                raise SystemExit('Unexpected CLI archive member')
            with tar.extractfile(entry) as source, staged.open('wb') as dest:
                shutil.copyfileobj(source, dest)
    staged.chmod(0o755)
    staged.replace(target)
    print(name + ': official ' + algorithm + ' verified; installed ' + str(target))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('components', nargs='*', metavar='COMPONENT', help='mihomo and/or agy; default: both')
    args = parser.parse_args()
    if platform.system() == 'Windows':
        parser.error('Windows 请运行 windows/install.ps1，不使用 Linux 固定版本安装器。')
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'amd64'):
        parser.error('Pinned binaries support Linux x86_64 only.')
    if any(name not in RELEASES for name in args.components):
        parser.error('Components must be mihomo or agy.')
    for name in args.components or ['mihomo', 'agy']:
        install(name)
