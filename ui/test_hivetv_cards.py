"""A watched game's players carry what the bot's opponent card shows: bot or human, rating, and record at the game's speed."""
import unittest

import hivetv


def user(name, bot, played, win, loss, draw, rating):
    return dict(username=name, bot=bot, ratings={'Blitz': dict(rating=rating, played=played, win=win, loss=loss, draw=draw)})


class WatchedPlayerCards(unittest.TestCase):
    def test_cards_have_kind_and_record(self):
        game = dict(game_id='g1', speed='Blitz', time_mode='RealTime', time_base=180, time_increment=3, turn=4,
                    white_player=user('Formi', True, 5210, 4300, 800, 110, 2401.3),
                    black_player=user('someone', False, 312, 170, 140, 2, 1650.7), black_rating_change=-8.4)
        s = hivetv.summary(game, now=0)
        self.assertEqual(s['white']['card'], dict(rating=2401.3, change=None, bot=True, patreon=False, played=5210, win=4300, loss=800, draw=110))
        self.assertEqual((s['black']['card']['bot'], s['black']['card']['played'], s['black']['card']['change']), (False, 312, -8.4))

    def test_missing_record_is_empty_not_an_error(self):
        s = hivetv.summary(dict(game_id='g2', white_player=dict(username='a'), black_player=None), now=0)
        self.assertEqual(s['white']['card']['played'], None)
        self.assertFalse(s['black']['card']['bot'])


if __name__ == '__main__':
    unittest.main()
