"""Match timing everywhere it is offered (15 Dec): Local by the game's clock, Online by the hivegame.com game's clock
(HotFrass's game, or a watched one), never changed by the Local setup."""
import os, tempfile, unittest
from unittest.mock import patch
os.environ.setdefault('FOULBROOD_DATA_DIR', tempfile.mkdtemp(prefix='fb-mt-'))
import hivetv, hivebot
from server import App, match_budget_ms


def tv_game(turn, white, black, inc=10, finished=False):
    return dict(game_id='g1', time_mode='RealTime', time_base=600, time_increment=inc, turn=turn, finished=finished,
                white_time_left={'secs': white, 'nanos': 0}, black_time_left={'secs': black, 'nanos': 0}, last_interaction=None)


class MatchTimingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'FOULBROOD_ENGINES_FILE': self.temp.name + '/engines.json'}); self.env.start()
        self.app = App()
        self.nobot = patch.object(hivebot.BOT, 'view', return_value={}); self.nobot.start()
    def tearDown(self):
        self.nobot.stop()
        with self.app.lock: self.app.invalidate()
        self.env.stop(); self.temp.cleanup(); hivetv.FEED.games.pop('g1', None); hivetv.FEED.pinned.pop('g1', None)

    def online(self, moves):
        self.app.command(dict(action='mode', mode='analysis'))
        self.app.command(dict(action='live_view', on=True))
        self.app.session.data['ply'] = moves; self.app.session.data['side'] = moves % 2

    def test_local_follows_the_local_clock(self):
        self.app.command(dict(action='new', time='1+2', variant='Base+MLP', players=['Human', 'Human']))
        self.app.play.clock.remaining = [60, 300]
        self.assertEqual(self.app.analysis_budget_ms(), match_budget_ms(60, 2, self.app.play.data['ply']))

    def test_watched_game_follows_its_clock(self):
        hivetv.FEED.games['g1'] = tv_game(24, 420, 380)
        self.online(24); self.app.tv_game = 'g1'
        self.assertEqual(self.app.analysis_budget_ms(), match_budget_ms(420, 10, 24))  # about 51 s, not 2 s
        self.app.session.data['side'] = 1; self.app.session.data['ply'] = 24
        hivetv.FEED.games['g1'] = tv_game(25, 420, 380)
        self.app.session.data['ply'] = 25
        self.assertEqual(self.app.analysis_budget_ms(), match_budget_ms(380, 10, 25))

    def test_other_position_or_finished_game_is_not_timed_by_it(self):
        hivetv.FEED.games['g1'] = tv_game(24, 420, 380)
        self.online(10); self.app.tv_game = 'g1'
        self.assertEqual(self.app.analysis_budget_ms(), 2000)  # not the watched game's position
        hivetv.FEED.games['g1'] = tv_game(10, 420, 380, finished=True)
        self.assertEqual(self.app.analysis_budget_ms(), 2000)

    def test_bot_game_follows_its_clock(self):
        self.online(30)
        game = dict(finished=False, timed=True, white_left=200.0, black_left=150.0, increment=2, turn=30)
        with patch.object(hivebot.BOT, 'view', return_value=dict(current=game)):
            self.assertEqual(self.app.analysis_budget_ms(), match_budget_ms(200, 2, 30))

    def test_online_keeps_match_timing_when_local_is_untimed(self):
        self.app.command(dict(action='new', time='untimed', variant='Base+MLP', players=['Human', 'Human']))
        self.online(0)
        self.app.command(dict(action='insight_time', milliseconds=-1))
        self.app.view()
        self.assertEqual(self.app.analysis_ms, -1)


if __name__ == '__main__':
    unittest.main()
