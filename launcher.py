#!/usr/bin/env python3
"""Start a private Mihomo proxy before running the official Antigravity CLI."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import socket
import shutil
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlsplit

if os.name != 'nt':
    import fcntl

ROOT = Path(__file__).resolve().parent
WINDOWS = os.name == 'nt'
LOCAL_APP_DATA = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local'))
CONFIG_DIR = (LOCAL_APP_DATA / 'antigravity-proxy') if WINDOWS else (Path.home() / '.config/antigravity-proxy')
STATE = (LOCAL_APP_DATA / 'antigravity-proxy/state') if WINDOWS else (Path.home() / '.local/state/antigravity-proxy')
CONFIG = CONFIG_DIR / 'config.json'
LAUNCHER_CONFIG = CONFIG_DIR / 'launcher.json'
PID_FILE = STATE / 'mihomo.pid'
DEFAULT_PROXY = 'http://127.0.0.1:17890'
CONTROL = 'http://127.0.0.1:17891'
MIHOMO = ROOT / ('bin/mihomo.exe' if WINDOWS else 'bin/mihomo')
DEFAULT_WINDOWS_CLI = LOCAL_APP_DATA / 'agy/bin/agy.exe'
CLI = Path(os.environ.get('AGY_CLI_PATH', DEFAULT_WINDOWS_CLI if WINDOWS else ROOT / 'bin/agy'))
LOG = STATE / 'mihomo.log'


def chmod_private(path, mode):
    if not WINDOWS:
        path.chmod(mode)


@contextmanager
def locked_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as lock:
        if WINDOWS:
            import msvcrt
            lock.seek(0)
            if lock.read(1) == b'':
                lock.seek(0)
                lock.write(b'0')
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield lock
        finally:
            if WINDOWS:
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def valid_proxy_url(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('代理地址必须是 http、https、socks5 或 socks5h URL。')
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        parsed.port
    except ValueError as error:
        raise ValueError('代理地址不是有效 URL。') from error
    if parsed.scheme not in ('http', 'https', 'socks5', 'socks5h') or not hostname or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
        raise ValueError('代理地址必须是 http、https、socks5 或 socks5h URL。')
    return value


def configured_proxy():
    value = os.environ.get('AGY_PROXY_URL')
    if value:
        return valid_proxy_url(value)
    if LAUNCHER_CONFIG.is_file():
        try:
            data = json.loads(LAUNCHER_CONFIG.read_text())
            if not isinstance(data, dict):
                raise ValueError('配置内容不是 JSON 对象')
            value = data.get('proxy_url', DEFAULT_PROXY)
        except (OSError, ValueError) as error:
            raise RuntimeError('无法读取启动器配置：' + str(LAUNCHER_CONFIG)) from error
        return valid_proxy_url(value)
    return DEFAULT_PROXY


PROXY = configured_proxy()


def api(path):
    cfg = json.loads(CONFIG.read_text())
    request = urllib.request.Request(CONTROL + path, headers={
        'Authorization': 'Bearer ' + cfg['secret']})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=2) as response:
        return json.load(response)


def own_pid():
    try:
        pid = int(PID_FILE.read_text())
        if WINDOWS:
            import ctypes
            from ctypes import wintypes
            process = ctypes.WinDLL('kernel32', use_last_error=True)
            handle = process.OpenProcess(0x1000, False, pid)
            if not handle:
                return None
            try:
                buffer = ctypes.create_unicode_buffer(32768)
                length = wintypes.DWORD(len(buffer))
                if not process.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)):
                    return None
                return pid if Path(buffer.value).resolve() == MIHOMO.resolve() else None
            finally:
                process.CloseHandle(handle)
        executable = Path(f'/proc/{pid}/exe').resolve(strict=True)
        return pid if executable == MIHOMO.resolve() else None
    except (OSError, ValueError):
        return None


def proxy_environment():
    env = {k: v for k, v in os.environ.items()
           if k.lower() not in ('http_proxy', 'https_proxy', 'all_proxy', 'no_proxy')}
    for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'):
        env[key] = env[key.lower()] = PROXY
    env['NO_PROXY'] = env['no_proxy'] = 'localhost,127.0.0.1,::1'
    return env


def direct_environment():
    return {k: v for k, v in os.environ.items()
            if k.lower() not in ('http_proxy', 'https_proxy', 'all_proxy', 'no_proxy')}


def start():
    if not CONFIG.is_file():
        raise RuntimeError('缺少订阅配置：' + str(CONFIG))
    if not MIHOMO.is_file():
        raise RuntimeError('Mihomo 尚未安装完成。')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with locked_file(STATE / 'launcher.lock'):
        if own_pid():
            try:
                api('/version')
                return
            except Exception:
                raise RuntimeError('专用代理进程存在，但尚未就绪。请运行 agy-proxy status 检查。')
        for port in (17890, 17891):
            with socket.socket() as sock:
                if sock.connect_ex(('127.0.0.1', port)) == 0:
                    raise RuntimeError(f'本机端口 {port} 被其他进程占用，未启动 CLI。')
        if LOG.exists() and LOG.stat().st_size > 5 * 1024 * 1024:
            LOG.replace(STATE / 'mihomo.previous.log')
        with LOG.open('ab') as log:
            creationflags = 0
            if WINDOWS:
                creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            proc = subprocess.Popen(
                [str(MIHOMO), '-d', str(CONFIG_DIR), '-f', str(CONFIG)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                start_new_session=not WINDOWS, creationflags=creationflags,
                env=direct_environment())
        PID_FILE.write_text(str(proc.pid))
        for _ in range(100):
            if proc.poll() is not None:
                PID_FILE.unlink(missing_ok=True)
                raise RuntimeError('代理启动失败，查看日志：' + str(LOG))
            try:
                api('/version')
                return
            except Exception:
                time.sleep(0.2)
        proc.terminate()
        raise RuntimeError('代理启动超时，未启动 CLI。查看日志：' + str(LOG))


def subscription_ready():
    provider = api('/providers/proxies/subscription')
    selected = api('/proxies/ANTIGRAVITY').get('now')
    return any(
        node.get('name') == selected
        and node.get('type')
        and node['type'].casefold() not in ('direct', 'reject', 'rejectdrop', 'compatible', 'pass')
        for node in provider.get('proxies', [])
    )


def check():
    start()
    # A listening port alone does not prove the upstream subscription works.
    for attempt in range(3):
        try:
            ready = subscription_ready()
        except (OSError, ValueError):
            ready = False
        if ready:
            if shutil.which('curl'):
                result = subprocess.run([
                    'curl', '--silent', '--show-error', '--output', os.devnull,
                    '--write-out', '%{http_code}', '--proxy', PROXY, '--noproxy', '',
                    '--connect-timeout', '8', '--max-time', '15',
                    'https://www.gstatic.com/generate_204'],
                    capture_output=True, text=True, env=proxy_environment())
                status = result.stdout.strip() if result.returncode == 0 else ''
            else:
                try:
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({
                        'http': PROXY, 'https': PROXY}))
                    with opener.open('https://www.gstatic.com/generate_204', timeout=15) as response:
                        status = str(response.status)
                except OSError:
                    status = ''
            if status == '204':
                return
        if attempt < 2:
            time.sleep(1)
    raise RuntimeError('订阅节点未就绪或代理未能连通 Google，已停止启动 CLI。日志：' + str(LOG))


def stop():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with locked_file(STATE / 'launcher.lock'):
        pid = own_pid()
        if pid:
            if WINDOWS:
                subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                               capture_output=True, check=False)
            else:
                os.kill(pid, signal.SIGTERM)
            for _ in range(50):
                if not own_pid():
                    break
                time.sleep(0.1)
            if own_pid():
                raise RuntimeError('代理尚未退出，请稍后重试。')
        PID_FILE.unlink(missing_ok=True)
    print('AntiGravity 专用代理已停止。')


def manage(args):
    command = args[0] if args else 'status'
    if command == 'start':
        check()
        print('AntiGravity 专用代理已启动，Google 连通检查通过。')
    elif command == 'check':
        check()
        print('Google 连通检查通过。代理：' + PROXY)
    elif command == 'stop':
        stop()
    elif command == 'status':
        if not own_pid():
            print('AntiGravity 专用代理未运行。')
            return
        version = api('/version')['version']
        node = api('/proxies/ANTIGRAVITY').get('now', 'unknown')
        print(f'运行中：Mihomo {version}；监听 {PROXY}；节点 {node}')
    else:
        print('用法：agy-proxy [start|check|status|stop]')
        if command not in ('help', '--help', '-h'):
            raise SystemExit(2)


def main():
    if not WINDOWS:
        os.umask(0o077)
    args = sys.argv[1:]
    if Path(sys.argv[0]).name == 'agy-proxy' or os.environ.get('AGY_LAUNCHER_COMMAND') == 'agy-proxy':
        manage(args)
        return
    if not CLI.is_file():
        raise RuntimeError('AntiGravity CLI 尚未安装完成。')
    if args in (['--version'], ['version'], ['--help'], ['-h'], ['help']):
        os.execve(str(CLI), [str(CLI)] + args, os.environ.copy())
    print('正在检查 AntiGravity 专用代理…', file=sys.stderr, flush=True)
    check()
    print('代理已就绪，启动 AntiGravity CLI。', file=sys.stderr, flush=True)
    os.execve(str(CLI), [str(CLI)] + args, proxy_environment())


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as error:
        print('AntiGravity 启动失败：' + str(error), file=sys.stderr)
        raise SystemExit(1)
