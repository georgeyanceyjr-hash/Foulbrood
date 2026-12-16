"""Every text file the app reads or writes says UTF-8: Windows otherwise uses cp1252 when UTF-8 mode is off
(an About > Restart without it could not even read index.html, 16 Dec)."""
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parent


class TextEncodingTests(unittest.TestCase):
    def test_no_read_or_write_text_without_encoding(self):
        bad = []
        for path in sorted(UI.glob('*.py')):
            if path.name.startswith(('test_', 'package_')):
                continue
            for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if re.search(r'\.read_text\(\)', line) or ('write_text(' in line and 'encoding=' not in line):
                    bad.append('%s:%d' % (path.name, n))
        self.assertEqual(bad, [])

    def test_restart_keeps_utf8_mode(self):
        self.assertIn("'-X','utf8'", (UI / 'server.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
