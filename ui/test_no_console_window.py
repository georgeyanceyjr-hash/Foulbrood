"""Windows: every helper program FoulBrood starts runs without a console window (no flashing windows on Watch)."""
import os
import subprocess
import unittest
from unittest import mock

import platform_support


class NoConsoleWindowTests(unittest.TestCase):
    def test_every_popen_gets_create_no_window_on_windows(self):
        seen = []

        class FakePopen:
            def __init__(self, *args, **kwargs):
                seen.append(kwargs.get('creationflags'))

        with mock.patch.object(subprocess, 'Popen', FakePopen), mock.patch.object(os, 'name', 'nt'), \
                mock.patch.object(subprocess, 'CREATE_NO_WINDOW', 0x08000000, create=True):
            platform_support.hide_console_windows()
            subprocess.Popen(['board_view'])
            subprocess.Popen(['engine'], creationflags=0x200)  # a flag already given is kept
        self.assertEqual(seen, [0x08000000, 0x08000200])

    def test_nothing_changes_elsewhere(self):
        if os.name == 'nt':
            self.skipTest('Windows')
        before = subprocess.Popen
        platform_support.hide_console_windows()
        self.assertIs(subprocess.Popen, before)


if __name__ == '__main__':
    unittest.main()
