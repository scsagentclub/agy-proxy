#!/usr/bin/env python3
"""Create private subscription configuration and local CLI entry points."""
import getpass
import json
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


def build_config(subscription):
    url = urlsplit(subscription)
    if url.scheme != 'https' or not url.hostname or url.hostname == 'example.com':
        raise ValueError('请输入有效的 HTTPS Clash/Mihomo 订阅链接。')
    config = json.loads((ROOT / 'config.example.json').read_text())
    config['secret'] = secrets.token_urlsafe(32)
    config['proxy-providers']['subscription']['url'] = subscription
    return config


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    os.umask(0o077)
    for binary in ('agy', 'mihomo'):
        if not os.access(ROOT / 'bin' / binary, os.X_OK):
            raise RuntimeError('请先下载并安装官方二进制：' + binary)
    launcher = ROOT / 'launcher.py'
    bindir = Path.home() / '.local/bin'
    links = [bindir / name for name in ('agy', 'antigravity', 'agy-proxy')]
    for link in links:
        if (link.exists() or link.is_symlink()) and not (
            link.is_symlink() and link.resolve() == launcher
        ):
            raise RuntimeError('保留现有命令，不覆盖：' + str(link))
    config_dir = Path.home() / '.config/antigravity-proxy'
    config_path = config_dir / 'config.json'
    config = None
    if not config_path.exists():
        config = build_config(getpass.getpass('代理订阅 HTTPS 链接（输入不回显）：').strip())
    config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    config_dir.chmod(0o700)
    if config is not None:
        with config_path.open('x') as output:
            json.dump(config, output, ensure_ascii=False, indent=2)
            output.write('\n')
        config_path.chmod(0o600)
    (config_dir / 'providers').mkdir(exist_ok=True, mode=0o700)
    bindir.mkdir(parents=True, exist_ok=True)
    launcher.chmod(0o755)
    for link in links:
        if not link.is_symlink():
            link.symlink_to(launcher)
    print('本地入口已创建；现有订阅配置（若存在）已保留。')
    print('运行 ~/.local/bin/agy 启动；使用前请确认 ~/.local/bin 在 PATH 中。')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError) as error:
        raise SystemExit(str(error))
