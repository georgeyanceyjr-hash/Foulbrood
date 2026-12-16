"""A release keeps its Archive in its own data folder (no Documents/Codex folder, no macOS Documents prompt)."""
import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class DataFolderTests(unittest.TestCase):
    def test_archive_follows_the_data_folder(self):
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if k != 'FOULBROOD_HISTORY_DIR'}
            env['FOULBROOD_DATA_DIR'] = d
            with mock.patch.dict(os.environ, env, clear=True):
                import library
                library = importlib.reload(library)
                self.assertEqual(library.ROOT, Path(d) / 'game-history')
                library.add(dict(game='Base+MLP;InProgress;Black[1];wG1', white='a', black='b'))
                self.assertTrue((Path(d) / 'game-history' / 'index.json').exists())
        importlib.reload(library)

    def test_history_dir_still_wins(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as h:
            with mock.patch.dict(os.environ, dict(FOULBROOD_DATA_DIR=d, FOULBROOD_HISTORY_DIR=h)):
                import library
                self.assertEqual(importlib.reload(library).ROOT, Path(h))
        importlib.reload(library)


if __name__ == '__main__':
    unittest.main()
