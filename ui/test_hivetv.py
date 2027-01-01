import json, socket, struct, threading, time, unittest
import hivetv
from hivegame import pgn_from_data
from import_game import read_export

def game(gid='abc123', turn=3, finished=False, winner=None, white='Formi', black='Antsy', base=60, inc=2, left=(50.5, 40.25), since=None):
    hist = [['wP', ''], ['bG1', '\\wP'], ['wQ', 'wP\\'], ['bQ', 'bG1/'], ['wA1', '-wQ']][:turn]
    return {'game_id': gid, 'turn': turn, 'finished': finished, 'history': hist, 'game_type': 'MLP',
            'game_status': {'Finished': {'Winner': winner}} if finished and winner else ('InProgress' if not finished else {'Finished': 'Draw'}),
            'white_player': {'username': white, 'bot': True, 'ratings': {'Bullet': {'rating': 2593}}},
            'black_player': {'username': black, 'bot': False, 'ratings': {'Bullet': {'rating': 2400}}},
            'white_rating': None, 'black_rating': 2410.4, 'rated': True, 'speed': 'Bullet',
            'time_mode': 'RealTime', 'time_base': base, 'time_increment': inc,
            'white_time_left': {'secs': int(left[0]), 'nanos': int(left[0] % 1 * 1e9)},
            'black_time_left': {'secs': int(left[1]), 'nanos': int(left[1] % 1 * 1e9)},
            'last_interaction': since or time.strftime('%Y-%m-%dT%H:%M:%S.000000Z', time.gmtime())}

def ok(x): return json.dumps({'Ok': x})

class FeedTests(unittest.TestCase):
    def test_snapshot_updates_and_finish(self):
        f = hivetv.Feed()
        f.handle(ok({'TvSnapshot': [game('a1'), game('b2', base=600, inc=5)]}))
        self.assertEqual([g['id'] for g in f.view()['games']], ['a1', 'b2'])  # fastest first
        f.handle(ok({'Game': {'Tv': game('a1', turn=4)}}))
        self.assertEqual(f.view()['games'][0]['turn'], 4)
        f.handle(ok({'Game': {'Tv': game('a1', turn=5, finished=True, winner='White')}}))
        v = {g['id']: g for g in f.view()['games']}
        self.assertTrue(v['a1']['finished']); self.assertEqual(v['a1']['result'], 'White wins')
        self.assertEqual(f.view()['games'][-1]['id'], 'a1')  # finished games last
        f.handle(ok({'TvSnapshot': [game('b2')]}))  # a just-finished game is kept a little while
        self.assertIn('a1', {g['id'] for g in f.view()['games']})
        f.ended['a1'] -= hivetv.KEEP_FINISHED + 1; f.handle(ok({'Ping': {}}))
        self.assertNotIn('a1', {g['id'] for g in f.view()['games']})

    def test_summary(self):
        s = hivetv.summary(game(turn=3, left=(50, 40)), now=time.time() + 5)
        self.assertEqual((s['white']['name'], s['white']['rating'], s['white']['bot']), ('Formi', 2593, True))
        self.assertEqual(s['black']['rating'], 2410)  # the game's own rating first
        self.assertEqual(s['time'], '1+2')
        self.assertAlmostEqual(s['black_left'], 35, delta=1.5)  # Black to move has been thinking ~5 s
        self.assertAlmostEqual(s['white_left'], 50, delta=.01)
        self.assertEqual(hivetv.summary(game(base=90))['time'], '1.5+2')

    def test_junk_is_ignored(self):
        f = hivetv.Feed()
        for text in ['nope', '[]', ok(None), ok({'TvSnapshot': 'x'}), ok({'Game': {'Tv': {'no': 'id'}}}), json.dumps({'Err': {}})]:
            f.handle(text)
        self.assertEqual(f.view()['games'], [])
        with self.assertRaises(ValueError):
            f.game('missing')

    def test_feed_game_becomes_a_pgn(self):
        pgn = pgn_from_data(game(turn=5), 'abc123')
        self.assertIn('[White "Formi"]', pgn); self.assertIn('5. wA1 -wQ', pgn)
        read_export(pgn, 'game.pgn')

class SocketTests(unittest.TestCase):
    def test_frames(self):
        a, b = socket.socketpair()
        s = hivetv.Socket(a)
        big = 'x' * 70000
        def frame(op, payload, fin=True):
            n = len(payload); h = bytes([(0x80 if fin else 0) | op])
            h += bytes([n]) if n < 126 else bytes([126]) + struct.pack('!H', n) if n < 65536 else bytes([127]) + struct.pack('!Q', n)
            return h + payload
        data = frame(0x9, b'hi') + frame(0x1, b'hel', fin=False) + frame(0x0, b'lo') + frame(0x1, big.encode()) + frame(0x8, b'')
        threading.Thread(target=b.sendall, args=(data,), daemon=True).start()  # more than a Mac's socket holds, so it has to be read while it is sent
        self.assertEqual(s.recv_text(), 'hello')
        pong = b.recv(100); self.assertEqual(pong[0], 0x8A)  # answered the ping, masked
        mask = pong[2:6]; self.assertEqual(bytes(x ^ mask[i % 4] for i, x in enumerate(pong[6:8])), b'hi')
        self.assertEqual(s.recv_text(), big)
        with self.assertRaises(hivetv.Closed):
            s.recv_text()
        s.send_text('{"TvSubscribe":"Lobby"}'); raw = b.recv(100)
        self.assertEqual(raw[0], 0x81); mask = raw[2:6]
        self.assertEqual(bytes(x ^ mask[i % 4] for i, x in enumerate(raw[6:])).decode(), '{"TvSubscribe":"Lobby"}')

    def test_connects_and_stops_when_unwanted(self):
        sent = []
        class Fake:
            def __init__(self): self.n = 0
            def send_text(self, t): sent.append(t)
            def recv_text(self):
                self.n += 1; time.sleep(.02)
                return ok({'TvSnapshot': [game('z9')]}) if self.n == 1 else ok({'Ping': {}})
            def close(self): pass
        f = hivetv.Feed(connect=Fake)
        f.touch(); time.sleep(.2)
        self.assertEqual(f.view()['state'], 'live'); self.assertEqual(sent, ['{"TvSubscribe": "Lobby"}'])
        self.assertEqual(f.view()['games'][0]['id'], 'z9')
        f.asked -= hivetv.IDLE + 1; f.thread.join(2)
        self.assertFalse(f.thread.is_alive()); self.assertEqual(f.view()['state'], 'off')

    def test_retries_when_unreachable(self):
        def down(): raise OSError('no route')
        f = hivetv.Feed(connect=down); f.touch(); time.sleep(.1)
        v = f.view(); self.assertEqual(v['state'], 'retrying'); self.assertIn('no route', v['error'])
        f.asked = 0

if __name__ == '__main__': unittest.main()
