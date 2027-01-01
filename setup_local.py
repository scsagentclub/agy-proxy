#!/usr/bin/env python3
"""Create private subscription configuration and local CLI entry points."""
import getpass
import json
import os
from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
DEFAULT_PROXY = 'http://127.0.0.1:17890'
WINDOWS = os.name == 'nt'
LOCAL_APP_DATA = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local'))
CONFIG_DIR = (LOCAL_APP_DATA / 'antigravity-proxy') if WINDOWS else (Path.home() / '.config/antigravity-proxy')
COMMAND_DIR = (CONFIG_DIR / 'bin') if WINDOWS else (Path.home() / '.local/bin')


def build_config(subscription):
    url = urlsplit(subscription)
    if url.scheme != 'https' or not url.hostname or url.hostname == 'example.com':
        raise ValueError('请输入有效的 HTTPS Clash/Mihomo 订阅链接。')
    config = json.loads((ROOT / 'config.example.json').read_text())
    config['secret'] = secrets.token_urlsafe(32)
    config['proxy-providers']['subscription']['url'] = subscription
    return config


def write_launcher_config(config_dir, proxy_url):
    try:
        parsed = urlsplit(proxy_url)
        hostname = parsed.hostname
        parsed.port
    except (TypeError, ValueError) as error:
        raise ValueError('代理地址不是有效 URL。') from error
    if parsed.scheme not in ('http', 'https', 'socks5', 'socks5h') or not hostname or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
        raise ValueError('代理地址必须是 http、https、socks5 或 socks5h URL。')
    config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not WINDOWS:
        config_dir.chmod(0o700)
    path = config_dir / 'launcher.json'
    with path.open('w') as output:
        json.dump({'proxy_url': proxy_url}, output, ensure_ascii=False, indent=2)
        output.write('\n')
    if not WINDOWS:
        path.chmod(0o600)
    return path


def write_windows_command(path, command, launcher, cli):
    path.write_text(
        '@echo off\r\n'
        f'set "AGY_LAUNCHER_COMMAND={command}"\r\n'
        f'set "AGY_CLI_PATH={cli}"\r\n'
        f'"{os.environ.get("PYTHON", sys.executable)}" "{launcher}" %*\r\n',
        encoding='utf-8')


def find_windows_cli():
    configured = os.environ.get('AGY_CLI_PATH')
    candidates = [
        Path(configured) if configured else None,
        LOCAL_APP_DATA / 'agy/bin/agy.exe',
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise RuntimeError(
        '未找到 agy.exe。请先运行 PowerShell：irm https://antigravity.google/cli/install.ps1 | iex，'
        '或设置 AGY_CLI_PATH。')


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--proxy-url',
        help=('供 agy 子进程使用的代理地址。默认使用本项目管理的 17890；'
              '接入外部第二跳时可填写例如 http://127.0.0.1:17990。'))
    args = parser.parse_args()
    if not WINDOWS:
        os.umask(0o077)
    cli_path = find_windows_cli() if WINDOWS else ROOT / 'bin/agy'
    mihomo_path = ROOT / ('bin/mihomo.exe' if WINDOWS else 'bin/mihomo')
    if not mihomo_path.is_file():
        raise RuntimeError('请先下载并安装 Mihomo：' + str(mihomo_path))
    if not WINDOWS and not cli_path.is_file():
        raise RuntimeError('请先下载并安装官方二进制：agy')
    launcher = ROOT / 'launcher.py'
    bindir = COMMAND_DIR
    config_dir = CONFIG_DIR
    config_path = config_dir / 'config.json'
    config = None
    if not config_path.exists():
        config = build_config(getpass.getpass('代理订阅 HTTPS 链接（输入不回显）：').strip())
    config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not WINDOWS:
        config_dir.chmod(0o700)
    if config is not None:
        with config_path.open('x') as output:
            json.dump(config, output, ensure_ascii=False, indent=2)
            output.write('\n')
        if not WINDOWS:
            config_path.chmod(0o600)
    (config_dir / 'providers').mkdir(exist_ok=True, mode=0o700)
    launcher_config = config_dir / 'launcher.json'
    if args.proxy_url:
        write_launcher_config(config_dir, args.proxy_url)
    elif not launcher_config.exists():
        write_launcher_config(config_dir, DEFAULT_PROXY)
    bindir.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        for name, command in [('agy.cmd', 'agy'), ('antigravity.cmd', 'agy'), ('agy-proxy.cmd', 'agy-proxy')]:
            path = bindir / name
            if path.exists():
                existing = path.read_text(encoding='utf-8', errors='ignore')
                if 'AGY_LAUNCHER_COMMAND' not in existing:
                    raise RuntimeError('保留现有命令，不覆盖：' + str(path))
            write_windows_command(path, command, launcher, cli_path)
        print('Windows 本地入口已创建；现有订阅配置（若存在）已保留。')
        print('当前 PowerShell 会话执行：')
        print(f'  $env:Path += ";{bindir}"')
        print('长期加入用户 PATH：')
        print(f'  $p = [Environment]::GetEnvironmentVariable("Path", "User"); if (($p -split ";") -notcontains "{bindir}") {{ [Environment]::SetEnvironmentVariable("Path", $p.TrimEnd(";") + ";{bindir}", "User") }}')
    else:
        links = [bindir / name for name in ('agy', 'antigravity', 'agy-proxy')]
        for link in links:
            if (link.exists() or link.is_symlink()) and not (
                link.is_symlink() and link.resolve() == launcher
            ):
                raise RuntimeError('保留现有命令，不覆盖：' + str(link))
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
