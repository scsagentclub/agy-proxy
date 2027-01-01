import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import artifacts
import install_downloads
import launcher
import setup_local


class WorkflowTests(unittest.TestCase):
    def test_empty_or_direct_subscription_is_not_ready(self):
        for nodes, selected, expected in [
            ([], 'DIRECT', False),
            ([{'name': 'node', 'type': 'Direct'}], 'node', False),
            ([{'name': 'node', 'type': 'Vless'}], 'DIRECT', False),
            ([{'name': 'node', 'type': 'Vless'}], 'node', True),
        ]:
            with self.subTest(nodes=nodes, selected=selected), patch.object(
                launcher, 'api', side_effect=[{'proxies': nodes}, {'now': selected}]
            ):
                self.assertEqual(launcher.subscription_ready(), expected)

    def test_empty_subscription_does_not_send_connectivity_request(self):
        with patch.object(launcher, 'start'), \
                patch.object(launcher, 'subscription_ready', return_value=False), \
                patch.object(launcher.subprocess, 'run') as request, \
                patch.object(launcher.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, '订阅节点未就绪'):
                launcher.check()
            request.assert_not_called()

    def test_ranges_cover_each_artifact_exactly(self):
        for name, release in artifacts.RELEASES.items():
            cursor = 0
            for part in artifacts.parts_for(name):
                self.assertEqual(part['start'], cursor)
                cursor += part['size']
                self.assertEqual(part['path'].parent, artifacts.DOWNLOADS)
            self.assertEqual(cursor, release['size'])

    def test_proxy_failure_prevents_cli_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'agy'
            binary.touch()
            with patch.object(launcher, 'CLI', binary), patch('sys.argv', ['agy']), \
                    patch.object(launcher, 'check', side_effect=RuntimeError('offline')), \
                    patch.object(launcher.os, 'execve') as execute, \
                    patch.object(launcher.os, 'umask'):
                with self.assertRaisesRegex(RuntimeError, 'offline'):
                    launcher.main()
                execute.assert_not_called()

    def test_cli_starts_after_check_and_keeps_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'agy'
            binary.touch()
            events = []
            def execute(path, args, env):
                events.append('exec')
                self.assertEqual(args, [str(binary), '--project', 'a project'])
                self.assertEqual(env['HTTPS_PROXY'], launcher.PROXY)
            with patch.object(launcher, 'CLI', binary), \
                    patch('sys.argv', ['agy', '--project', 'a project']), \
                    patch.object(launcher, 'check', side_effect=lambda: events.append('check')), \
                    patch.object(launcher.os, 'execve', side_effect=execute), \
                    patch.object(launcher.os, 'umask'):
                launcher.main()
            self.assertEqual(events, ['check', 'exec'])

    def test_environment_is_scoped_to_child(self):
        before = dict(os.environ)
        with patch.dict(os.environ, {'HTTPS_PROXY': 'http://unrelated.invalid:8080'}):
            env = launcher.proxy_environment()
            self.assertEqual(env['HTTPS_PROXY'], launcher.PROXY)
            self.assertEqual(os.environ['HTTPS_PROXY'], 'http://unrelated.invalid:8080')
            self.assertNotIn('HTTPS_PROXY', launcher.direct_environment())
        self.assertEqual(dict(os.environ), before)

    def test_proxy_target_can_be_configured_without_global_environment_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            path = setup_local.write_launcher_config(
                config_dir, 'http://127.0.0.1:17990')
            self.assertEqual(json.loads(path.read_text())['proxy_url'],
                             'http://127.0.0.1:17990')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with patch.object(launcher, 'LAUNCHER_CONFIG', path), \
                    patch.dict(os.environ, {}, clear=True):
                self.assertEqual(launcher.configured_proxy(),
                                 'http://127.0.0.1:17990')
            with patch.object(launcher, 'LAUNCHER_CONFIG', path), \
                    patch.dict(os.environ, {'AGY_PROXY_URL': 'http://127.0.0.1:18090'}, clear=True):
                self.assertEqual(launcher.configured_proxy(),
                                 'http://127.0.0.1:18090')
            with self.assertRaises(ValueError):
                setup_local.write_launcher_config(config_dir, 'file:///tmp/proxy')

    def test_windows_command_wrapper_keeps_proxy_scoped_to_launcher(self):
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / 'agy.cmd'
            setup_local.write_windows_command(
                wrapper, 'agy', Path(directory) / 'launcher.py', Path(directory) / 'agy.exe')
            content = wrapper.read_text(encoding='utf-8')
            self.assertIn('AGY_LAUNCHER_COMMAND=agy', content)
            self.assertIn('AGY_CLI_PATH=', content)
            self.assertIn('launcher.py', content)
            self.assertTrue(wrapper.read_bytes().endswith(b'%*\r\n'))

    def test_setup_generates_private_proxy_without_global_routing(self):
        a = setup_local.build_config('https://example.net/subscription')
        b = setup_local.build_config('https://example.net/subscription')
        self.assertNotEqual(a['secret'], b['secret'])
        self.assertFalse(a['tun']['enable'])
        self.assertFalse(a['allow-lan'])
        self.assertEqual(a['bind-address'], '127.0.0.1')
        with self.assertRaises(ValueError):
            setup_local.build_config('http://example.net/subscription')
        template = json.loads((setup_local.ROOT / 'config.example.json').read_text())
        self.assertEqual(template['secret'], 'GENERATED_BY_SETUP')

    def test_checksum_failure_does_not_install_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            part = root / 'test.part'
            part.write_bytes(b'corrupt download')
            pieces = [{'path': part, 'size': part.stat().st_size}]
            with patch.object(install_downloads, 'ROOT', root), \
                    patch.object(install_downloads, 'DOWNLOADS', root), \
                    patch.object(install_downloads, 'parts_for', return_value=pieces):
                with self.assertRaisesRegex(SystemExit, 'checksum mismatch'):
                    install_downloads.install('mihomo')
            self.assertFalse((root / 'bin/mihomo').exists())

    def test_verified_payload_installs_and_existing_binary_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = gzip.compress(b'test executable')
            part = root / 'test.part'
            part.write_bytes(payload)
            release = {'mihomo': {'hash_algorithm': 'sha256', 'hash': hashlib.sha256(payload).hexdigest()}}
            with patch.object(install_downloads, 'ROOT', root), \
                    patch.object(install_downloads, 'DOWNLOADS', root), \
                    patch.object(install_downloads, 'RELEASES', release), \
                    patch.object(install_downloads, 'parts_for', return_value=[{'path': part, 'size': len(payload)}]):
                install_downloads.install('mihomo')
                installed = root / 'bin/mihomo'
                self.assertEqual(installed.read_bytes(), b'test executable')
                self.assertTrue(os.access(installed, os.X_OK))
                installed.write_bytes(b'keep local version')
                install_downloads.install('mihomo')
                self.assertEqual(installed.read_bytes(), b'keep local version')


if __name__ == '__main__':
    unittest.main()
