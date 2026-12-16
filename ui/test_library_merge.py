"""The board's own nameless copy of a bot game merges with the bot's record, even when a move names another neighbour."""
import importlib
import os
import tempfile
import unittest
from unittest import mock

SITE = 'Base+MLP;InProgress;Black[2];wP;bS1 wP-;wB1 \\bS1'
BOARD = 'Base+MLP;WhiteWins;Black[2];wP;bS1 wP-;wB1 bS1/'
OTHER = 'Base+MLP;InProgress;Black[2];wP;bS1 wP-;wQ \\bS1'
FULL = dict(game=SITE, white='HotFrass', black='Opponent', source='Live', result='White won')


class LibraryMergeTests(unittest.TestCase):
    def library(self, d):
        with mock.patch.dict(os.environ, dict(FOULBROOD_HISTORY_DIR=d)):
            import library
            return importlib.reload(library)

    def test_bare_copy_after_the_full_record(self):
        with tempfile.TemporaryDirectory() as d:
            library = self.library(d)
            gid = library.add(dict(FULL))
            self.assertEqual(library.add(dict(game=BOARD)), gid)
            self.assertEqual(len(library._load()), 1)

    def test_bare_copy_before_the_full_record(self):
        with tempfile.TemporaryDirectory() as d:
            library = self.library(d)
            library.add(dict(game=BOARD))
            gid = library.add(dict(FULL))
            games = library._load()
            self.assertEqual([(g['id'], g['white']) for g in games], [(gid, 'HotFrass')])

    def test_different_game_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            library = self.library(d)
            library.add(dict(FULL))
            library.add(dict(game=OTHER))
            self.assertEqual(len(library._load()), 2)


if __name__ == '__main__':
    unittest.main()
