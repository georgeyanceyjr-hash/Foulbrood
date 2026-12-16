"""The shipped engine and bot client are found on Windows on ARM (Parallels on a Mac), where the hardware is ARM64."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import hivebot


class PlatformTagTests(unittest.TestCase):
    def test_x64_python_on_arm64_windows_uses_the_x64_build(self):
        with mock.patch('platform.system', return_value='Windows'), mock.patch('platform.machine', return_value='ARM64'), \
                mock.patch('sysconfig.get_platform', return_value='win-amd64'):
            self.assertEqual(hivebot._platform_tag(), 'windows-x64')

    def test_falls_back_to_the_only_shipped_build(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'windows-x64').mkdir()
            with mock.patch.object(hivebot, 'BUNDLED_DIR', Path(d)), mock.patch('platform.system', return_value='Windows'), \
                    mock.patch('platform.machine', return_value='ARM64'), mock.patch('sysconfig.get_platform', return_value='win-arm64'):
                self.assertEqual(hivebot._platform_tag(), 'windows-x64')

    def test_mac(self):
        with mock.patch('platform.system', return_value='Darwin'), mock.patch('platform.machine', return_value='arm64'), \
                mock.patch('sysconfig.get_platform', return_value='macosx-11.0-arm64'):
            self.assertEqual(hivebot._platform_tag(), 'macos-arm64')


if __name__ == '__main__':
    unittest.main()
