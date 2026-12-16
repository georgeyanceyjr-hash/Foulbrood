"""Live games on hivegame.com (the Online page's Live games panel).

Reads hivegame.com's public game feed, the same one its home page shows under the players: no login, read-only.
A small WebSocket client (standard library only) keeps the list while the Online page is open and drops the
connection a minute after the page stops asking.
"""
import base64
import json
import os
import socket
import ssl
import struct
import threading
import time
from datetime import datetime, timezone

HOST = 'hivegame.com'
PATH = '/ws/?format=json'
IDLE = 60          # seconds without a request before the connection is closed
KEEP_FINISHED = 90  # a finished game stays in the list (and on the board) this long
MAX_FRAME = 8_000_000


class Closed(Exception):
    pass


def _connect(timeout=15):
    """Open the TLS WebSocket to hivegame.com and return the socket."""
    raw = socket.create_connection((HOST, 443), timeout=timeout)
    sock = ssl.create_default_context().wrap_socket(raw, server_hostname=HOST)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((f'GET {PATH} HTTP/1.1\r\nHost: {HOST}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                  f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n'
                  'User-Agent: FoulBrood (live games)\r\n\r\n').encode())
    head = b''
    while b'\r\n\r\n' not in head:
        chunk = sock.recv(4096)
        if not chunk or len(head) > 65536:
            raise Closed('no handshake')
        head += chunk
    status = head.split(b'\r\n', 1)[0]
    if b' 101 ' not in status + b' ':
        raise Closed(status.decode('latin-1', 'replace'))
    rest = head.split(b'\r\n\r\n', 1)[1]
    return Socket(sock, rest)


class Socket:
    """Just enough of RFC 6455 for a text feed: masked client frames, fragments, ping/pong, close."""
    def __init__(self, sock, buffered=b''):
        self.sock, self.buf = sock, buffered

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise Closed('closed')
            self.buf += chunk
        data, self.buf = self.buf[:n], self.buf[n:]
        return data

    def send(self, opcode, payload=b''):
        mask = os.urandom(4)
        n = len(payload)
        head = bytes([0x80 | opcode])
        head += bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack('!H', n) if n < 65536 else bytes([0x80 | 127]) + struct.pack('!Q', n)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send_text(self, text):
        self.send(0x1, text.encode())

    def recv_text(self):
        parts, kind = [], None
        while True:
            b1, b2 = self._read(2)
            fin, opcode, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack('!H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('!Q', self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            if n > MAX_FRAME:
                raise Closed('frame too large')
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:
                raise Closed('server closed')
            if opcode == 0x9:
                self.send(0xA, data)
                continue
            if opcode == 0xA:
                continue
            if opcode in (0x1, 0x2):
                kind, parts = opcode, [data]
            elif opcode == 0x0:
                parts.append(data)
            if fin and kind is not None:
                text = b''.join(parts)
                if sum(map(len, parts)) > MAX_FRAME:
                    raise Closed('message too large')
                return text.decode('utf-8', 'replace') if kind == 0x1 else None

    def close(self):
        try:
            self.send(0x8)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def _seconds(value):
    if isinstance(value, dict) and isinstance(value.get('secs'), (int, float)):
        return value['secs'] + (value.get('nanos') or 0) / 1e9
    return None


def _when(text):
    try:
        return datetime.fromisoformat(str(text).replace('Z', '+00:00')).timestamp()
    except (TypeError, ValueError):
        return None


def _result(game):
    status = game.get('game_status')
    winner = status.get('Finished') if isinstance(status, dict) else None
    if winner == 'Draw':
        return 'Draw'
    if isinstance(winner, dict):
        return {'White': 'White wins', 'Black': 'Black wins'}.get(winner.get('Winner'), 'Finished')
    return 'Finished' if game.get('finished') else None


def summary(game, now=None):
    """What the panel shows for one game (small: the move list stays on the server)."""
    now = time.time() if now is None else now
    def player(side):
        p = game.get(side + '_player') or {}
        rating = game.get(side + '_rating')
        if not isinstance(rating, (int, float)):
            r = (p.get('ratings') or {}).get(game.get('speed')) or {}
            rating = r.get('rating')
        # The player bar's card, as the bot client sends for its own games: rating, its change once the game is over,
        # bot or not, and the record at this speed.
        record = (p.get('ratings') or {}).get(game.get('speed')) or {}
        num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        change = num(game.get(side + '_rating_change'))
        card = dict(rating=num(rating), change=change, bot=bool(p.get('bot')), patreon=bool(p.get('patreon')),
                    played=num(record.get('played')), win=num(record.get('win')), loss=num(record.get('loss')),
                    draw=num(record.get('draw')))
        return dict(name=str(p.get('username') or side.title())[:40], bot=bool(p.get('bot')),
                    rating=round(rating) if isinstance(rating, (int, float)) else None, card=card)
    white, black = player('white'), player('black')
    mode, base, inc = game.get('time_mode'), game.get('time_base'), game.get('time_increment')
    timed = mode == 'RealTime' and isinstance(base, int)
    turn = game.get('turn') if isinstance(game.get('turn'), int) else 0
    wl, bl = _seconds(game.get('white_time_left')), _seconds(game.get('black_time_left'))
    since = _when(game.get('last_interaction'))
    finished = bool(game.get('finished'))
    # Clocks as of now: the side to move has been thinking since the last move (clocks start after each side's first move).
    if timed and not finished and since and turn >= 2 and wl is not None and bl is not None:
        spent = max(0.0, now - since)
        if turn % 2 == 0:
            wl = max(0.0, wl - spent)
        else:
            bl = max(0.0, bl - spent)
    return dict(id=str(game.get('game_id')), white=white, black=black, turn=turn, rated=bool(game.get('rated')),
                time=f'{base // 60 if base % 60 == 0 else round(base / 60, 1)}+{inc or 0}' if timed else (str(mode or '').lower() or None),
                speed=game.get('speed'), timed=timed, white_left=wl, black_left=bl,
                finished=finished, result=_result(game), how=str(game.get('conclusion') or ''), expansions=game.get('game_type'))


class Feed:
    def __init__(self, connect=_connect):
        self.connect = connect
        self.lock = threading.Lock()
        self.games = {}     # id -> latest game from the feed
        self.ended = {}     # id -> when it finished
        self.asked = 0.0
        self.thread = None
        self.state = 'off'  # off, connecting, live, retrying
        self.error = None
        self.sock = None
        self.pinned = {}  # games put on the board: kept after they leave the feed, until something else is watched

    def touch(self):
        """The Online page is asking: keep (or start) the connection."""
        with self.lock:
            self.asked = time.time()
            if self.thread is None or not self.thread.is_alive():
                self.state = 'connecting'
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()

    def wanted(self):
        return time.time() - self.asked < IDLE

    def _run(self):
        wait = 2
        while self.wanted():
            try:
                self.sock = self.connect()
                self.sock.send_text(json.dumps({'TvSubscribe': 'Lobby'}))
                with self.lock:
                    self.state, self.error = 'live', None
                wait = 2
                while self.wanted():
                    text = self.sock.recv_text()
                    if text:
                        self.handle(text)
            except (OSError, Closed, ValueError) as exc:
                with self.lock:
                    self.state, self.error = 'retrying', str(exc)[:200]
            finally:
                if self.sock:
                    self.sock.close()
                    self.sock = None
            if self.wanted():
                time.sleep(wait)
                wait = min(wait * 2, 30)
        with self.lock:
            self.state = 'off'

    def handle(self, text):
        try:
            message = json.loads(text)
        except ValueError:
            return
        ok = message.get('Ok') if isinstance(message, dict) else None
        if not isinstance(ok, dict):
            return
        now = time.time()
        with self.lock:
            if isinstance(ok.get('TvSnapshot'), list):
                fresh = {str(g.get('game_id')): g for g in ok['TvSnapshot'] if isinstance(g, dict) and g.get('game_id')}
                # Keep a just-finished game a little while; drop anything else the snapshot no longer has.
                self.games = {k: g for k, g in self.games.items() if k in self.ended} | fresh
            game = ok.get('Game', {}).get('Tv') if isinstance(ok.get('Game'), dict) else None
            if isinstance(game, dict) and game.get('game_id'):
                gid = str(game['game_id'])
                self.games[gid] = game
                if game.get('finished'):
                    self.ended.setdefault(gid, now)
            for gid, at in list(self.ended.items()):
                if now - at > KEEP_FINISHED:
                    self.ended.pop(gid, None)
                    self.games.pop(gid, None)

    def view(self):
        """For the panel: the games, in-progress first and fastest time controls first."""
        now = time.time()
        with self.lock:
            games = [summary(g, now) for g in self.games.values()]
            state, error = self.state, self.error
        def order(s):
            base = s['time'] if s['timed'] else ''
            try:
                minutes, inc = (float(x) for x in base.split('+'))
                pace = minutes * 60 + 40 * inc
            except ValueError:
                pace = 1e9
            return (s['finished'], pace, -(max(s['white']['rating'] or 0, s['black']['rating'] or 0)))
        return dict(state=state, error=error, games=sorted(games, key=order))

    def game(self, game_id):
        with self.lock:
            game = self.games.get(str(game_id)) or self.pinned.get(str(game_id))
            if game is not None:
                self.pinned = {str(game_id): game}
        if game is None:
            raise ValueError('That game is no longer live on hivegame.com.')
        return game


FEED = Feed()
