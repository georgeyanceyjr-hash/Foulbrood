"""The bot's game on the board comes from the move list the bot client sends with every update (15 Dec)."""
import os, tempfile, unittest
os.environ.setdefault('FOULBROOD_DATA_DIR', tempfile.mkdtemp(prefix='fb-board-'))
import hivebot


class BoardPgnTests(unittest.TestCase):
    def bot(self, **game):
        b = hivebot.HiveBot()
        b.games['abc'] = dict(dict(id='abc', turn=3, finished=False, white='HotFrass', black='Hammerhead', game_type='MLP',
                                   moves=[['wP', ''], ['bP', 'wP-'], ['wQ', '-wP']]), **game)
        return b

    def test_in_progress_game_from_the_move_list(self):
        pgn = self.bot().board_pgn('https://hivegame.com/game/abc')
        self.assertIn('[White "HotFrass"]', pgn)
        self.assertIn('[GameType "Base+MLP"]', pgn)
        self.assertIn('3. wQ -wP', pgn)

    def test_falls_back_when_the_list_is_behind_or_the_game_is_over(self):
        self.assertIsNone(self.bot(turn=4).board_pgn('https://hivegame.com/game/abc'))
        self.assertIsNone(self.bot(finished=True).board_pgn('https://hivegame.com/game/abc'))
        self.assertIsNone(self.bot().board_pgn('https://hivegame.com/game/other'))

    def test_the_panel_does_not_receive_the_move_list(self):
        b = self.bot()
        b.order = ['abc']
        self.assertNotIn('moves', b.view()['games'][0])


if __name__ == '__main__':
    unittest.main()
