"""'Open all standard challenges' left on: the challenges go up when the bot connects, not only after a game."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import hivebot


class FakeProc:
    def __init__(self):
        self.stdin = io.StringIO()

    def poll(self):
        return 0

    def sent(self):
        return [json.loads(l) for l in self.stdin.getvalue().splitlines() if l.startswith('{')]


def line(**event):
    return 'HB\t' + json.dumps(event)


def lobby(*mine):
    return line(ev='lobby', challenges=[dict(id='Chall%07d' % n, mine=True, mode='RealTime', base=b, increment=i, rated=True)
                                        for n, (b, i) in enumerate(mine)])


class OpenAllOnConnect(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        patches = [mock.patch.object(hivebot, 'BOT_DIR', Path(self.dir.name)),
                   mock.patch.dict(hivebot._OPEN_ALL, {}, clear=True), mock.patch.dict(hivebot._STANDING, {}, clear=True)]
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)
        self.bot = hivebot.HiveBot()
        self.bot.proc = FakeProc()
        self.addCleanup(setattr, self.bot, 'proc', None)

    def connect_and_lobby(self, *mine):
        g = self.bot.generation
        self.bot._line(g, line(ev='connected', user='HotFrass'))
        self.bot._line(g, lobby(*mine))
        return [(c['base'], c['increment']) for c in self.bot.proc.sent() if c.get('cmd') == 'challenge']

    def test_switched_on_puts_all_up_on_connect(self):
        hivebot.open_all_set(True)
        self.assertEqual(sorted(self.connect_and_lobby()), sorted(hivebot.HiveBot.STANDARD))

    def test_only_the_missing_ones(self):
        hivebot.open_all_set(True)
        self.assertEqual(sorted(self.connect_and_lobby((60, 2), (180, 3))), [(300, 4), (600, 10), (1200, 20)])

    def test_switched_off_puts_nothing_up(self):
        hivebot.open_all_set(False)
        self.assertEqual(self.connect_and_lobby(), [])


if __name__ == '__main__':
    unittest.main()
