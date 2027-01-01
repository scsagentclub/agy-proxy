#!/usr/bin/env python3
"""Resume official release byte ranges without discarding partial downloads."""
import concurrent.futures
import argparse
from pathlib import Path
import platform
import time
import urllib.request
from artifacts import DOWNLOADS, RELEASES, parts_for

def download(part, proxy=None):
    path = Path(part['path'])
    end = part['start'] + part['size'] - 1
    for attempt in range(8):
        have = path.stat().st_size if path.exists() else 0
        if have == part['size']:
            return
        if have > part['size']:
            raise RuntimeError('Oversized partial file: ' + path.name)
        start = part['start'] + have
        req = urllib.request.Request(RELEASES[part['name']]['url'], headers={
            'Range': f'bytes={start}-{end}', 'User-Agent': 'Antigravity-local-installer'})
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler(
                {'http': proxy, 'https': proxy} if proxy else {}))
            with opener.open(req, timeout=60) as response:
                if response.status != 206 or not response.headers.get('Content-Range', '').startswith(f'bytes {start}-{end}/'):
                    raise RuntimeError('Server did not honor byte range')
                with path.open('ab') as output:
                    remaining = part['size'] - have
                    while remaining:
                        data = response.read(min(32768, remaining))
                        if not data:
                            raise RuntimeError('Incomplete response')
                        output.write(data)
                        output.flush()
                        remaining -= len(data)
            return
        except Exception as error:
            print(f'Retrying {path.name}: {type(error).__name__}', flush=True)
            time.sleep(min(attempt + 1, 5))
    raise RuntimeError('Download failed: ' + path.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proxy', help='HTTP proxy used only for this download, e.g. http://127.0.0.1:17890')
    parser.add_argument('--workers', type=int, default=8, choices=range(1, 17))
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'amd64'):
        parser.error('此固定版本下载器用于 Linux x86_64。Windows 请运行 windows/install.ps1。')
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    # Finish the proxy first so its subscription can be validated early.
    for name in ('mihomo', 'agy'):
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for _ in pool.map(lambda part: download(part, args.proxy), parts_for(name)):
                pass
        print(name + ': all ranges downloaded', flush=True)
