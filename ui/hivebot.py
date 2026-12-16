"""hivegame.com bot control for the viewer.

Runs the Hive-hydra bot client (hivegame.com's own UHP bot client, with the HotFrass clock
and open-challenge patches) as a child process, and turns its status lines into a small state
the bot panel can show.  The account password is handed to the child through its environment
and is never written to a file.  If asked to remember it, it goes into the macOS Keychain or the Windows Credential Manager.
"""
import atexit
import collections
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

try:  # the History tab's store; refreshed whenever this module is reloaded
    import importlib
    import library
    importlib.reload(library)
except Exception:  # pragma: no cover - history must never stop the bot
    library = None

BOT_DIR = Path(os.environ.get('FOULBROOD_BOT_DIR', str(Path(os.environ.get('FOULBROOD_DATA_DIR', str(Path.home() / 'Documents/Codex/FoulBroodData'))) / 'hivegame-bot')))
CLIENT_DIR = BOT_DIR / 'client'
EXE = '.exe' if os.name == 'nt' else ''
BUILT = CLIENT_DIR / 'target' / 'release' / ('hive-hydra' + EXE)
# The ready-built bot client shipped inside the app (bot/<system>-<cpu>/hive-hydra[.exe]).
BUNDLED_DIR = Path(__file__).resolve().parent.parent / 'bot'


def _platform_tag():
    """Which shipped build of the engine and bot client to use: the one matching this Python program, not the
    hardware. (On Windows on ARM, e.g. Parallels on a Mac, platform.machine() says ARM64 while the app's own
    x64 programs run fine under emulation: asking the hardware found no engine and no bot client, 16 Dec.)"""
    import platform
    import sysconfig
    system = {'darwin': 'macos', 'windows': 'windows', 'linux': 'linux'}.get(platform.system().lower(), platform.system().lower())
    build = sysconfig.get_platform().lower()  # e.g. win-amd64, macosx-11.0-arm64, linux-x86_64
    cpu = 'arm64' if build.endswith(('arm64', 'aarch64')) else 'x64' if build.endswith(('amd64', 'x86_64')) else platform.machine().lower()
    tag = system + '-' + {'arm64': 'arm64', 'aarch64': 'arm64', 'x86_64': 'x64', 'amd64': 'x64'}.get(cpu, cpu)
    # Only one build ships for each system: use it if the exact one is not there.
    for root in (BUNDLED_DIR, Path(__file__).resolve().parent.parent / 'engines'):
        if root.is_dir() and not (root / tag).is_dir():
            shipped = sorted(d.name for d in root.iterdir() if d.is_dir() and d.name.startswith(system + '-'))
            if len(shipped) == 1:
                return shipped[0]
    return tag


def _bundled():
    path = BUNDLED_DIR / _platform_tag() / ('hive-hydra' + EXE)
    return path if path.is_file() else None


def _from_source():
    """Build the client from FoulBroodData/hivegame-bot/client only where its source and Rust are present (development)."""
    return (CLIENT_DIR / 'Cargo.toml').exists() and _cargo() is not None


def bot_binary():
    return BUILT if _from_source() or _bundled() is None else _bundled()
ANSI = re.compile(r'\x1b\[[0-9;]*m')
NAME = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
ABORT_AFTER = 90.0  # seconds an opponent gets to make its first move
GAME_ID = re.compile(r'^[A-Za-z0-9_-]{6,64}$')


SECURITY = '/usr/bin/security'
KEYCHAIN_SERVICE = 'FoulBrood hivegame.com bot'
SAVED_LOGIN = BOT_DIR / 'saved-login.txt'


def saved_login():
    """The login whose password is kept in the Keychain or Credential Manager, if any (the password is not in this file)."""
    try:
        value = SAVED_LOGIN.read_text(encoding='utf-8').strip()
        return value if 0 < len(value) <= 200 else None
    except OSError:
        return None


class _WinCred:
    """Windows Credential Manager (generic credential "FoulBrood hivegame.com bot"), through advapi32."""
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes

        class CREDENTIAL(ctypes.Structure):
            _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD), ('TargetName', wintypes.LPWSTR),
                        ('Comment', wintypes.LPWSTR), ('LastWritten', wintypes.FILETIME),
                        ('CredentialBlobSize', wintypes.DWORD), ('CredentialBlob', ctypes.POINTER(ctypes.c_char)),
                        ('Persist', wintypes.DWORD), ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
                        ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR)]
        self.CREDENTIAL = CREDENTIAL
        self.api = ctypes.WinDLL('advapi32', use_last_error=True)
        self.api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
        self.api.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
        self.api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self.api.CredFree.argtypes = [ctypes.c_void_p]

    def write(self, login, password):
        ct = self.ct
        blob = password.encode('utf-16-le')
        c = self.CREDENTIAL()
        c.Type = 1  # CRED_TYPE_GENERIC
        c.TargetName = KEYCHAIN_SERVICE
        c.UserName = login
        c.CredentialBlobSize = len(blob)
        c.CredentialBlob = ct.cast(ct.create_string_buffer(blob, len(blob)), ct.POINTER(ct.c_char))
        c.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE
        return bool(self.api.CredWriteW(ct.byref(c), 0))

    def read(self, login):
        ct = self.ct
        p = ct.POINTER(self.CREDENTIAL)()
        if not self.api.CredReadW(KEYCHAIN_SERVICE, 1, 0, ct.byref(p)):
            return None
        try:
            c = p.contents
            if (c.UserName or '') != login:
                return None
            return ct.string_at(c.CredentialBlob, c.CredentialBlobSize).decode('utf-16-le') or None
        finally:
            self.api.CredFree(p)

    def delete(self):
        self.api.CredDeleteW(KEYCHAIN_SERVICE, 1, 0)


def keychain_save(login, password):
    if os.name == 'nt':
        if not _WinCred().write(login, password):
            raise ValueError('Windows did not accept the password.')
        BOT_DIR.mkdir(parents=True, exist_ok=True)
        SAVED_LOGIN.write_text(login + '\n', encoding='utf-8')
        return
    if not Path(SECURITY).exists():
        raise ValueError('Saving the password needs the macOS Keychain.')
    done = subprocess.run([SECURITY, 'add-generic-password', '-U', '-a', login, '-s', KEYCHAIN_SERVICE, '-w', password],
                          capture_output=True, text=True, timeout=20)
    if done.returncode != 0:
        raise ValueError('The Keychain did not accept the password.')
    BOT_DIR.mkdir(parents=True, exist_ok=True)
    SAVED_LOGIN.write_text(login + '\n', encoding='utf-8')


def keychain_load(login):
    if os.name == 'nt':
        try:
            return _WinCred().read(login)
        except Exception:
            return None
    if not Path(SECURITY).exists():
        return None
    done = subprocess.run([SECURITY, 'find-generic-password', '-a', login, '-s', KEYCHAIN_SERVICE, '-w'],
                          capture_output=True, text=True, timeout=20)
    return done.stdout.rstrip('\n') if done.returncode == 0 and done.stdout.strip() else None


def keychain_forget():
    login = saved_login()
    if login and os.name == 'nt':
        try:
            _WinCred().delete()
        except Exception:
            pass
    elif login and Path(SECURITY).exists():
        subprocess.run([SECURITY, 'delete-generic-password', '-a', login, '-s', KEYCHAIN_SERVICE],
                       capture_output=True, text=True, timeout=20)
    try:
        SAVED_LOGIN.unlink()
    except OSError:
        pass


def _cargo():
    for candidate in (Path.home() / '.cargo/bin' / ('cargo' + EXE), Path('/opt/homebrew/bin/cargo'), Path('/usr/local/bin/cargo')):
        if candidate.exists():
            return str(candidate)
    return None


def _needs_build():
    if not _from_source():
        return False
    if not BUILT.exists():
        return True
    built = BUILT.stat().st_mtime
    sources = list((CLIENT_DIR / 'src').glob('*.rs')) + [CLIENT_DIR / 'Cargo.toml']
    return any(p.exists() and p.stat().st_mtime > built for p in sources)


def _friendly(message):
    text = str(message)
    if 'Not found' in text:
        return 'hivegame.com has no account with that login. Use the username (for example HotFrass) or the account email.'
    if 'Not a bot' in text:
        return 'That account is not marked as a bot on hivegame.com.'
    if 'token request refused' in text:
        if re.search(r'assword|credential|401|403', text):
            return 'hivegame.com refused the login. Check the password.'
        return 'hivegame.com refused the login: ' + text[-160:]
    return text[:240]


_RANGE = {}


def _direct_range(key):
    """The lowest or highest time control taken automatically from direct challenges (kept in a file)."""
    if not _RANGE:
        _RANGE.update(direct_min=(60, 2), direct_max=(1200, 20))
        try:
            saved = json.loads((BOT_DIR / 'direct-range.json').read_text(encoding='utf-8'))
            for k in ('direct_min', 'direct_max'):
                if isinstance(saved.get(k), list) and len(saved[k]) == 2:
                    _RANGE[k] = (int(saved[k][0]), int(saved[k][1]))
        except (OSError, ValueError, TypeError):
            pass
    return _RANGE[key]


def _set_direct_range(key, clock):
    _direct_range(key)
    _RANGE[key] = tuple(clock)
    _save_direct()


_CHOICES = dict(direct_who=('bots', 'both', 'humans'), direct_rated=('rated', 'both', 'casual'), direct_color=('white', 'both', 'black'))


def _direct_choice(key):
    """Who direct challenges are taken from (bots / both / humans) and which kind (rated / both / casual),
    and which colour we play, kept in the same file as the time range. Fresh install: both, both, both."""
    _direct_range('direct_min')
    if key not in _RANGE:
        _RANGE[key] = 'both'
        try:
            saved = json.loads((BOT_DIR / 'direct-range.json').read_text(encoding='utf-8')).get(key)
            if saved in _CHOICES[key]:
                _RANGE[key] = saved
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return _RANGE[key]


def _set_direct_choice(key, value):
    if value in _CHOICES[key]:
        _direct_choice(key)
        _RANGE[key] = value
        _save_direct()


def _save_direct():
    try:
        (BOT_DIR / 'direct-range.json').write_text(json.dumps({k: (list(v) if isinstance(v, tuple) else v) for k, v in _RANGE.items()}), encoding='utf-8')
    except OSError:
        pass


def _length(clock, default):
    """Estimated length of a game at this clock: base + 40 x increment, in seconds."""
    try:
        return int(clock[0]) + 40 * int(clock[1])
    except (TypeError, ValueError, IndexError):
        return default


class HiveBot:
    def __init__(self):
        self.lock = threading.RLock()
        self.proc = None
        self.generation = 0
        self._reset('stopped', 'Not running.')
        atexit.register(self.stop)

    def _reset(self, state, message):
        self.state = state
        self.message = message
        self.user = None
        self.engine_name = None
        self.games = {}
        self.order = []
        self._restore()
        self.accepted = 0
        self.thinking = None
        self.manual = False   # moves made by hand on the viewer's board instead of by the engine
        self.refused = None
        self.log = collections.deque(maxlen=12)
        self.started = None
        self.accept = []
        self.max_games = 0
        self.anyone = False
        self.humans = False
        self.clock = None
        self.lobby = []
        self.online = []
        self.repeat = False        # 'Repeat accepted challenge': challenge the same opponent again after each game
        self.repeat_target = None  # dict(opponent, base, increment, rated, color)
        self.repeat_color = None   # our colour in the challenge just accepted
        self.lobby_at = 0.0
        self.lobby_asked = 0.0

    # ---- control -------------------------------------------------------------------------
    def start(self, login, password, engine, accept, max_games, min_base, remember=False, anyone=False, clock=None):
        if not isinstance(login, str) or not login.strip() or len(login) > 200 or '\n' in login:
            raise ValueError('Enter the bot account username or email.')
        login = login.strip()
        if not password and saved_login() == login:
            password = keychain_load(login)
            if not password:
                raise ValueError('The saved password could not be read. Type it again.')
        if not isinstance(password, str) or not password or len(password) > 500 or '\n' in password:
            raise ValueError('Enter the bot account password.')
        if not engine or not engine.get('path') or not Path(engine['path']).exists():
            raise ValueError('Choose an installed engine for the bot.')
        accept = [n for n in (accept or []) if isinstance(n, str) and NAME.match(n)][:12]
        max_games = max(0, min(int(max_games or 0), 1000000))
        min_base = max(60, min(int(min_base or 600), 10800))
        if not _from_source() and _bundled() is None:
            raise ValueError('The bot client is missing from this copy of FoulBrood.')
        with self.lock:
            if self.proc is not None or self.state in ('building', 'starting'):
                raise ValueError('The bot is already running.')
            self.generation += 1
            generation = self.generation
            self._reset('starting', 'Starting…')
            self.engine_name = engine.get('name')
            self.anyone = bool(anyone)
            self.clock = self._clock(clock)
            self.accept = list(accept)
            self.max_games = max_games if (accept or anyone) else 0
            self.started = time.time()
        BOT_DIR.mkdir(parents=True, exist_ok=True)
        if remember:
            try:
                keychain_save(login, password)
            except Exception as exc:
                with self.lock:
                    self.log.append(str(exc)[:200])
        # The client runs the engine file itself, from the engine's folder, with the engine's own defaults
        # (any UHP engine; paths with spaces are fine; same on Mac and Windows).
        lines = ['max_concurrent_processes: 1', 'base_url: "https://hivegame.com"', 'bots:', '  - name: hotfrass',
                 '    ai_command: %s' % json.dumps(str(Path(engine['path']).resolve())), '    bestmove_command_args: time 00:02:00',
                 '    email: set-at-start', '    password: set-at-start',
                 '    accept_open_from: []', '    min_base_secs: %d' % min_base, '    max_auto_games: 0']
        (BOT_DIR / 'hive-hydra.yaml').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        env = dict(os.environ, HIVE_HYDRA_BOT_HOTFRASS_EMAIL=login, HIVE_HYDRA_BOT_HOTFRASS_PASSWORD=password)
        threading.Thread(target=self._run, args=(generation, env), daemon=True).start()
        return self.view()

    def stop(self):
        with self.lock:
            proc = self.proc
            self.generation += 1
            self.proc = None
            if self.state != 'error':
                self.state, self.message = 'stopped', 'Stopped.'
            self.thinking = None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        return self.view()

    def _repeat_from(self, game, color=None):
        """The challenge to repeat, from a game of ours: the other player, same time control and rated."""
        white, black = str(game.get('white') or ''), str(game.get('black') or '')
        opponent = black if white == self.user else white if black == self.user else ''
        if not NAME.match(opponent) or not game.get('base'):
            return None
        return dict(opponent=opponent, base=int(game['base']), increment=int(game.get('increment') or 0),
                    rated=game.get('rated') is not False, color=color or 'Random')

    def _repeat_after(self, game):
        """A game ended while repeating (lock held). Aborted: stop repeating. Otherwise: the challenge to send."""
        target = self.repeat_target
        if not target or target['opponent'] not in (game.get('white'), game.get('black')):
            return None
        if str(game.get('result') or '').startswith('Aborted'):
            self._repeat_off()
            self.log.append('The game was aborted: stopped repeating the challenge to %s.' % target['opponent'])
            self._send_rules()
            return None
        return dict(target)

    def _repeat_challenge(self, target, generation):
        with self.lock:
            if generation != self.generation or not self.repeat or self.repeat_target != target:
                return
            if any(not g.get('finished') for g in self.games.values()):
                return
            if self.online and target['opponent'] not in {u['name'] for u in self.online}:
                self._repeat_off()
                self.log.append('%s left: stopped repeating the challenge.' % target['opponent'])
                self._send_rules()
                return
        try:
            self.challenge(target['opponent'], target['base'], target['increment'], target['rated'], target['color'])
            with self.lock:
                self.log.append('Repeating: challenged %s again (%d+%d%s).' % (
                    target['opponent'], target['base'] // 60, target['increment'], '' if target['rated'] else ', casual'))
                known = set(self.games)
            # Not taken within the time an opponent gets to make a first move: stop repeating.
            timer = threading.Timer(ABORT_AFTER, self._repeat_unanswered, args=(target, generation, known))
            timer.daemon = True
            timer.start()
        except ValueError as e:
            with self.lock:
                self._repeat_off()
                self.log.append('Could not repeat the challenge (%s): stopped repeating it.' % e)
                self._send_rules()

    def _repeat_unanswered(self, target, generation, known):
        """ABORT_AFTER seconds after a repeated challenge: if no new game came of it, take it back and stop repeating."""
        with self.lock:
            if generation != self.generation or not self.repeat or self.repeat_target != target:
                return
            if set(self.games) - known:
                return  # it was taken (or another game began)
            mine = [c for c in self.lobby if c.get('mine') and c.get('to') == target['opponent'] and GAME_ID.match(str(c.get('id')))]
            self.cancelled = (getattr(self, 'cancelled', []) + [str(c['id']) for c in mine])[-40:]
            self.lobby = [c for c in self.lobby if c not in mine]
            self._repeat_off()
            self.log.append('%s did not take the challenge: stopped repeating it.' % target['opponent'])
        for c in mine:
            try:
                self._send(dict(cmd='withdraw', id=str(c['id'])))
            except ValueError:
                pass
        try:
            with self.lock:
                self._send_rules()
        except ValueError:
            pass

    def _repeat_candidate(self):
        """The game to repeat: the one being played, else the latest, however it started (an open challenge we
        accepted, one of ours someone took, or a direct challenge). Lock held."""
        games = [g for g in self.games.values() if self._repeat_from(g)]
        live = [g for g in games if not g.get('finished')]
        pool = live or games
        return max(pool, key=lambda g: g.get('updated', 0)) if pool else None

    def _repeat_off(self):
        """Stop repeating (lock held); 'Accept all direct challenges' comes back on if repeating turned it off."""
        was = self.repeat
        if self.repeat and getattr(self, 'repeat_restore_direct', False):
            self.direct = True
        self.repeat, self.repeat_target, self.repeat_restore_direct = False, None, False
        # The open challenges from the 'Open a challenge' box go back up (now, unless a game is being played).
        if was and standing_get() and self.proc is not None and not any(not g.get('finished') for g in self.games.values()):
            self.reopen = True
            try:
                self._send(dict(cmd='resync'))
            except ValueError:
                pass

    def _withdraw_open(self):
        """While repeating, none of our open challenges stay up (one game at a time); they are kept in the list
        to put back when repeating stops (lock held)."""
        mine = [c for c in self.lobby if c.get('mine') and not c.get('to') and GAME_ID.match(str(c.get('id')))]
        self.cancelled = (getattr(self, 'cancelled', []) + [str(c['id']) for c in mine])[-40:]
        self.lobby = [c for c in self.lobby if c not in mine]
        for c in mine:
            try:
                self._send(dict(cmd='withdraw', id=str(c['id'])))
            except ValueError:
                pass
        if mine:
            self.log.append('Repeating: took down %d open challenge%s until it stops.' % (len(mine), '' if len(mine) == 1 else 's'))

    def _send_rules(self):
        if self.proc is not None and getattr(self.proc, 'stdin', None):
            try:
                self.proc.stdin.write(self._rules_command() + '\n')
                self.proc.stdin.flush()
            except (OSError, ValueError):
                pass

    def set_repeat(self, on):
        """'Repeat accepted challenge'. Only after an open challenge was accepted, and never together with
        'Accept all direct challenges' (one game at a time): turning it on turns that off."""
        send = None
        with self.lock:
            if on:
                game = self._repeat_candidate()
                target = self._repeat_from(game, game.get('open_color')) if game else None
                if not target:
                    raise ValueError('Play a game first: that is the one repeated.')
                if not self.repeat:
                    self.repeat_restore_direct = bool(getattr(self, 'direct', False))  # put back when repeating stops
                self.repeat, self.repeat_target, self.direct = True, target, False
                self._withdraw_open()
                if game.get('finished') and not any(not g.get('finished') for g in self.games.values()):
                    send = dict(target)  # the game is over already: challenge again now
            else:
                self._repeat_off()
            self._send_rules()
        if send:
            timer = threading.Timer(0.5, self._repeat_challenge, args=(send, self.generation))
            timer.daemon = True
            timer.start()
        return self.view()

    def challenge(self, opponent, base, increment, rated, color=None, min_rating=None, max_rating=None):
        """Ask the running client to post a challenge: to one user, or open when `opponent` is empty."""
        opponent = (opponent or '').strip()
        if opponent and not NAME.match(opponent):
            raise ValueError('That is not a hivegame.com username.')
        base = max(60, min(int(base or 600), 10800))
        increment = max(0, min(int(increment if increment is not None else 10), 180))
        details = dict(cmd='challenge', opponent=opponent or None, base=base, increment=increment, rated=bool(rated),
                       color=color if color in ('White', 'Black') else 'Random')
        for name, value in (('min_rating', min_rating), ('max_rating', max_rating)):
            if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value < 4000:
                details[name] = int(value)
        command = json.dumps(details)
        with self.lock:
            if self.proc is None or self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
            if not opponent:
                keep = {k: v for k, v in details.items() if k not in ('cmd', 'opponent')}
                standing_set([r for r in standing_get() if _standing_key(r) != _standing_key(keep)] + [keep])
            try:
                self.proc.stdin.write(command + '\n')
                self.proc.stdin.flush()
            except (OSError, ValueError):
                raise ValueError('The bot client is not listening. Stop and start the bot.')
        return self.view()

    STANDARD = ((60, 2), (180, 3), (300, 4), (600, 10), (1200, 20))

    def open_all(self, on, rated=True, color=None, min_rating=None, max_rating=None):
        """Keep an open challenge up at every standard time control (put back after each game), or, when
        switched off, take back all of our open challenges."""
        with self.lock:
            if self.proc is None or self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
        open_all_set(on)
        if on:
            have = {_standing_key(r) for r in standing_get()} | {_standing_key(c) for c in self.lobby if c.get('mine') and not c.get('to')}
            todo = [(b, i) for b, i in self.STANDARD if _standing_key(dict(base=b, increment=i, rated=bool(rated))) not in have]
            with self.lock:
                self.batch_pending, self.batch_message = len(todo), 'All standard timings open.'
            if not todo:
                with self.lock:
                    self.log.append('All standard timings open.')
            for base, increment in todo:
                self.challenge('', base, increment, rated, color, min_rating, max_rating)
            return self.view()
        with self.lock:
            standing_set([])
            mine = [c for c in self.lobby if c.get('mine') and not c.get('to') and GAME_ID.match(str(c.get('id')))]
            self.cancelled = (getattr(self, 'cancelled', []) + [str(c['id']) for c in mine])[-40:]
            self.lobby = [c for c in self.lobby if c not in mine]
            self.batch_pending = 0
            self.log.append('All standard timings closed.')
        for c in mine:
            self._send(dict(cmd='withdraw', id=str(c['id'])))
        return self.view()

    def _send(self, command):
        with self.lock:
            if self.proc is None:
                raise ValueError('Start the bot first.')
            try:
                self.proc.stdin.write(json.dumps(command) + '\n')
                self.proc.stdin.flush()
            except (OSError, ValueError):
                raise ValueError('The bot client is not listening. Stop and start the bot.')

    def set_manual(self, on, game_id=None, move=None):
        """Play by hand (the engine stays idle) or hand the moves back to the engine. Handing back on our turn with
        the engine's move for this position already worked out (`move`): that move is played at once, as the engine's."""
        play = None
        with self.lock:
            if self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
            if not on and self.manual and move and game_id is not None:
                game = self.games.get(str(game_id))
                move = ' '.join(str(move).split())[:40]
                if game and not game.get('finished') and game.get('our_turn') and move:
                    play = dict(cmd='move', id=str(game_id), turn=int(game.get('turn') or 0), move=move)
            self.manual = bool(on)
        if play:
            self._send(play)  # before handing back, so the client does not start thinking about this position again
        self._send(dict(cmd='manual', on=bool(on)))
        return self.view()

    def _own_game(self, game_id):
        game = self.games.get(str(game_id))
        if not game or game.get('finished'):
            raise ValueError('That game is not being played any more.')
        return game

    def hand_move(self, game_id, move):
        """Send a move made on the viewer's board."""
        move = ' '.join(str(move or '').split())[:40]
        with self.lock:
            if self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
            if not self.manual:
                raise ValueError('Turn on playing by hand first.')
            game = self._own_game(game_id)
            if not game.get('our_turn'):
                raise ValueError('It is not your turn.')
            if not move:
                raise ValueError('Choose a move.')
            turn = int(game.get('turn') or 0)
            self.refused = None
            hand = game.setdefault('hand', [])  # moves played by hand: these have no engine rating
            if turn not in hand:
                hand.append(turn)
        self._send(dict(cmd='move', id=str(game_id), turn=turn, move=move))
        return self.view()

    def _abort_if_idle(self, gid, generation):
        """90 s after a game appeared: if the opponent still has not made its first move, abort it."""
        with self.lock:
            game = self.games.get(gid)
            if (generation != self.generation or self.state != 'connected' or not game or game.get('finished')
                    or game.get('turn', 0) >= 2 or game.get('our_turn')):
                return
            game['aborted_by'] = self.user
            color = 'White' if game.get('white') == self.user else 'Black'
        try:
            self._send(dict(cmd='control', id=str(gid), what='Abort', color=color))
        except ValueError:
            pass

    def control(self, game_id, what):
        """Resign, ask for a takeback, or offer / accept / decline a draw, in the game being played by hand."""
        if what not in ('Resign', 'DrawOffer', 'DrawAccept', 'DrawReject', 'Abort', 'TakebackRequest'):
            raise ValueError('The viewer did not understand that.')
        with self.lock:
            if self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
            game = self._own_game(game_id)
            color = 'White' if game.get('white') == self.user else 'Black'
            waiting = {'TakebackRequest': 'Takeback asked for · waiting for the opponent',
                       'DrawOffer': 'Draw offered · waiting for the opponent'}.get(what)
            if waiting:
                game['pending'], game['pending_turn'] = waiting, game.get('turn')
        self._send(dict(cmd='control', id=str(game_id), what=what, color=color))
        return self.view()

    def withdraw(self, challenge_id):
        """Take back one of our own waiting challenges."""
        if not GAME_ID.match(str(challenge_id)):
            raise ValueError('The viewer did not understand that.')
        with self.lock:
            if self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
            if not any(c.get('id') == challenge_id and c.get('mine') for c in self.lobby):
                raise ValueError('That challenge is not waiting any more.')
            for c in self.lobby:
                if c.get('id') == challenge_id and not c.get('to'):
                    standing_set([r for r in standing_get() if _standing_key(r) != _standing_key(c)])
            self.cancelled = (getattr(self, 'cancelled', []) + [str(challenge_id)])[-40:]
            self.lobby = [c for c in self.lobby if c.get('id') != challenge_id]
        self._send(dict(cmd='withdraw', id=str(challenge_id)))
        return self.view()

    def take(self, challenge_id):
        """Accept one challenge the user picked from the list."""
        if not GAME_ID.match(str(challenge_id)):
            raise ValueError('That challenge is no longer available.')
        with self.lock:
            if self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
            if any(not g.get('finished') for g in self.games.values()):
                raise ValueError('The bot is already playing a game.')
        self._send(dict(cmd='take', id=challenge_id))
        self._send(dict(cmd='resync'))
        return self.view()

    def reject(self, challenge_id):
        """Turn down a challenge someone sent to us by name."""
        if not GAME_ID.match(str(challenge_id)):
            raise ValueError('That challenge is no longer available.')
        with self.lock:
            if self.state != 'connected':
                raise ValueError('Start the bot and wait until it is connected.')
            if not any(c.get('id') == challenge_id and not c.get('mine') and c.get('to') for c in self.lobby):
                raise ValueError('That challenge is no longer available.')
            self.rejected = (getattr(self, 'rejected', []) + [str(challenge_id)])[-60:]
            self.lobby = [c for c in self.lobby if c.get('id') != challenge_id]
        self._send(dict(cmd='withdraw', id=str(challenge_id)))
        return self.view()

    def refresh_lobby(self):
        """Ask for a fresh list of open challenges, at most every few seconds."""
        with self.lock:
            due = self.proc is not None and self.state == 'connected' and time.time() - self.lobby_asked > 5
            if due:
                self.lobby_asked = time.time()
        if due:
            try:
                self._send(dict(cmd='resync'))
            except ValueError:
                pass

    @staticmethod
    def _clock(clock):
        """(base seconds, increment seconds) for an exact time control, or None for any game of 10 minutes or more."""
        try:
            base, increment = int(clock[0]), int(clock[1])
        except (TypeError, ValueError, IndexError):
            return None
        return (base, increment) if 60 <= base <= 10800 and 0 <= increment <= 180 else None

    def _rules_command(self):
        command = dict(cmd='accept', max_games=self.max_games, min_base=600, anyone=self.anyone,
                       humans=bool(getattr(self, 'humans', False)),
                       # While repeating an open challenge, no direct challenge is taken: one game at a time.
                       direct=bool(getattr(self, 'direct', False)) and not getattr(self, 'repeat', False),
                       direct_min=_length(_direct_range('direct_min'), 0), direct_max=_length(_direct_range('direct_max'), 2000),
                       direct_who=_direct_choice('direct_who'), direct_rated=_direct_choice('direct_rated'), direct_color=_direct_choice('direct_color'),
                       **{'from': self.accept})
        if self.clock:
            command.update(base=self.clock[0], increment=self.clock[1])
        return json.dumps(command)

    def set_accept(self, accept, max_games, anyone=False, clock=None):
        """Change, while running, whose open challenges the bot takes and at which time control."""
        accept = [n for n in (accept or []) if isinstance(n, str) and NAME.match(n)][:12]
        max_games = max(0, min(int(max_games or 0), 1000000)) if (accept or anyone) else 0
        with self.lock:
            if self.proc is None:
                raise ValueError('Start the bot first.')
            self.accept, self.max_games, self.accepted = accept, max_games, 0
            self.anyone, self.clock = bool(anyone), self._clock(clock)
            try:
                self.proc.stdin.write(self._rules_command() + '\n')
                self.proc.stdin.flush()
            except (OSError, ValueError):
                raise ValueError('The bot client is not listening. Stop and start the bot.')
        return self.view()

    # ---- child process -------------------------------------------------------------------
    def _run(self, generation, env):
        try:
            if _needs_build():
                cargo = _cargo()
                if cargo is None:
                    raise RuntimeError('Rust (cargo) is needed once to build the bot client, and was not found.')
                with self.lock:
                    if generation != self.generation:
                        return
                    self.state, self.message = 'building', 'Building the bot client (first run only, a few minutes)…'
                build = subprocess.run([cargo, 'build', '--release'], cwd=str(CLIENT_DIR), capture_output=True, text=True,
                                       env=dict(os.environ, PATH=str(Path(cargo).parent) + os.pathsep + os.environ.get('PATH', '')))
                if build.returncode != 0:
                    raise RuntimeError('Could not build the bot client: ' + build.stderr.strip()[-300:])
            with self.lock:
                if generation != self.generation:
                    return
                self.state, self.message = 'starting', 'Connecting to hivegame.com…'
                proc = subprocess.Popen([str(bot_binary()), '-c', str(BOT_DIR / 'hive-hydra.yaml')], cwd=str(BOT_DIR), env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, bufsize=1)
                self.proc = proc
                # The challenge rules go in as the first command, so they hold from the first lobby snapshot.
                proc.stdin.write(self._rules_command() + '\n')
                proc.stdin.flush()
            env = None
            for line in proc.stdout:
                self._line(generation, line.rstrip('\n'))
            code = proc.wait()
            with self.lock:
                if generation == self.generation:
                    self.proc = None
                    if self.state != 'error':
                        self.state, self.message = 'stopped', 'The bot client stopped (exit %s).' % code
        except Exception as exc:  # shown in the panel
            with self.lock:
                if generation == self.generation:
                    self.proc = None
                    self.state, self.message = 'error', str(exc)[:400]

    def _line(self, generation, line):
        if not line.startswith('HB\t'):
            clean = ANSI.sub('', line)
            if ' WARN ' in clean or 'ERROR' in clean:
                with self.lock:
                    self.log.append(re.sub(r'^\S+\s+', '', clean)[:200])
            return
        try:
            event = json.loads(line[3:])
        except ValueError:
            return
        refused = False
        resign = None
        withdraws, resync = [], False  # our other waiting challenges are taken back once a game starts: one game at a time
        creates = []  # and put back when the game is over
        repeat_send = None  # the same challenge again, to the same opponent
        with self.lock:
            if generation != self.generation:
                return
            kind = event.get('ev')
            if kind == 'connected':
                self.user = str(event.get('user') or '')[:60]
                self.state, self.message = 'connected', 'Connected as %s. Waiting for a game.' % self.user
                # 'Open all standard challenges' left on: put them up as soon as the bot is back (the next lobby update
                # sends those not already open, and none while a game is being played).
                if open_all_get():
                    if not standing_get():
                        standing_set([dict(base=b, increment=i, rated=True, color='Random') for b, i in self.STANDARD])
                    self.reopen = True
            elif kind == 'error':
                message = _friendly(event.get('msg'))
                self.log.append(message)
                if 'token request refused' in str(event.get('msg')):
                    self.state, self.message, refused = 'error', message, True
                elif self.state != 'connected':
                    self.message = message
            elif kind == 'lobby':
                rows = []
                allc = [c for c in (event.get('challenges') or []) if isinstance(c, dict)]
                # Ours always (the site's list can be long: a cut at 60 used to hide our own open challenges), then others.
                allc = [c for c in allc if c.get('mine')][:40] + [c for c in allc if not c.get('mine')][:60]
                for c in allc:
                    if not isinstance(c, dict) or not GAME_ID.match(str(c.get('id'))) or c.get('id') in getattr(self, 'rejected', []):
                        continue
                    rows.append(dict(id=c['id'], who=str(c.get('from') or '')[:40], mine=bool(c.get('mine')),
                                     to=(str(c.get('to'))[:40] if c.get('to') else None), rating=c.get('rating'),
                                     rated=c.get('rated'), mode=str(c.get('mode') or '')[:20],
                                     base=c.get('base'), increment=c.get('increment'), bot=bool(c.get('bot')),
                                     color=c.get('color') if c.get('color') in ('White', 'Black') else None))
                if any(not g.get('finished') for g in self.games.values()):
                    withdraws += [c['id'] for c in rows if c.get('mine')]
                    rows = [c for c in rows if not c.get('mine')]
                else:
                    mine_open = [c for c in rows if c.get('mine') and not c.get('to') and c.get('mode') == 'RealTime'
                                 and c['id'] not in getattr(self, 'cancelled', [])]
                    have = {_standing_key(c) for c in mine_open}
                    if getattr(self, 'reopen', False):
                        self.reopen = False
                        creates += [r for r in standing_get() if _standing_key(r) not in have]
                    else:
                        known = {_standing_key(r) for r in standing_get()}
                        fresh = [dict(base=int(c['base']), increment=int(c.get('increment') or 0), rated=c.get('rated') is not False,
                                      color='Random') for c in mine_open if _standing_key(c) not in known and c.get('base')]
                        if fresh:
                            standing_set(standing_get() + fresh)
                self.lobby, self.lobby_at = rows, time.time()
                if isinstance(event.get('online'), list):
                    self.online = [dict(name=str(u.get('name'))[:40], bot=bool(u.get('bot')),
                                        ratings={k: int(v) for k, v in (u.get('ratings') or {}).items()
                                                 if k in ('Bullet', 'Blitz', 'Rapid', 'Classic') and isinstance(v, (int, float))})
                                   for u in event['online'][:400] if isinstance(u, dict) and NAME.match(str(u.get('name') or ''))]
                    # Repeating, between games, and the opponent has left the site: stop repeating.
                    tgt = self.repeat_target if self.repeat else None
                    if tgt and self.online and tgt['opponent'] not in {u['name'] for u in self.online} \
                            and not any(not g.get('finished') for g in self.games.values()):
                        gone_mine = [c for c in self.lobby if c.get('mine') and c.get('to') == tgt['opponent'] and GAME_ID.match(str(c.get('id')))]
                        self.cancelled = (getattr(self, 'cancelled', []) + [str(c['id']) for c in gone_mine])[-40:]
                        self.lobby = [c for c in self.lobby if c not in gone_mine]
                        for c in gone_mine:
                            try:
                                self._send(dict(cmd='withdraw', id=str(c['id'])))
                            except ValueError:
                                pass
                        self._repeat_off()
                        self.log.append('%s left: stopped repeating the challenge.' % tgt['opponent'])
                        self._send_rules()
            elif kind == 'gone' and str(event.get('id')) in self.games:
                game = self.games[event['id']]
                if not game.get('finished'):
                    game.update(finished=True, result='Aborted or ended', our_turn=False, updated=time.time())
                    self.log.append('The game %s vs %s was aborted.' % (game.get('white') or 'White', game.get('black') or 'Black'))
                    if self.repeat:
                        self._repeat_after(game)
                    if not self.repeat and standing_get() and reopen_get() and not any(not g.get('finished') for g in self.games.values()):
                        self.reopen, resync = True, True
                if self.thinking == event['id']:
                    self.thinking = None
            elif kind == 'manual':
                self.manual = bool(event.get('on'))
            elif kind == 'busy':
                self.log.append('Not accepted: still waiting on the last challenge. Try again in a moment.')
            elif kind == 'refused':
                self.refused = dict(id=str(event.get('id') or ''), msg=str(event.get('msg') or '')[:200], at=time.time())
                self.log.append('hivegame.com did not accept that: %s' % (str(event.get('msg') or 'no reason given')[:160]))
                try:
                    self._send(dict(cmd='resync'))  # our optimistic turn count is wrong now: ask for the real state
                except Exception:
                    pass
            elif kind == 'note':
                self.log.append(str(event.get('msg') or '')[:200])
            elif kind == 'control' and str(event.get('id')) in self.games:
                # The opponent answered our takeback request or draw offer.
                self.games[str(event['id'])].pop('pending', None)
                self.log.append(str(event.get('msg') or '')[:200])
            elif kind == 'challenge_sent':
                who = str(event.get('opponent') or '')[:40]
                # Open challenges posted together (all standard timings) give one message once they are all up.
                if not who and getattr(self, 'batch_pending', 0) > 0:
                    self.batch_pending -= 1
                    if self.batch_pending == 0:
                        self.log.append(getattr(self, 'batch_message', '') or 'Challenges open.')
                else:
                    self.log.append('Challenge sent%s: %d+%d, %s.' % (
                        ' to ' + who if who else ' (open to anyone)', int(event.get('base') or 0) // 60,
                        int(event.get('increment') or 0), 'rated' if event.get('rated') else 'casual'))
            elif kind == 'accept':
                if event.get('open'):
                    self.accepted += 1
                # Only an OPEN challenge we accepted can be repeated (direct challenges have their own switch).
                theirs = next((c.get('color') for c in self.lobby if str(c.get('id')) == str(event.get('id'))), None)
                self.repeat_color = {'White': 'Black', 'Black': 'White'}.get(theirs, 'Random') if event.get('open') else None
                self.log.append('Accepted a challenge%s.' % (' from ' + str(event.get('from'))[:40] if event.get('from') else ''))
            elif kind == 'game' and GAME_ID.match(str(event.get('id'))):
                gid = event['id']
                if gid not in self.games and not event.get('finished'):
                    if self.repeat_color:
                        self.games.setdefault(gid, {'id': gid, 'last_move': None})['open_color'] = self.repeat_color
                        if self.repeat and self.repeat_target is None:
                            self.repeat_target = self._repeat_from(event, self.repeat_color)
                        self.repeat_color = None
                    withdraws += [c['id'] for c in self.lobby if c.get('mine')]
                    self.lobby = [c for c in self.lobby if not c.get('mine')]
                    resync = True  # the list may be stale: ask again, and anything of ours still waiting goes too
                game = self.games.setdefault(gid, {'id': gid, 'last_move': None})
                was_finished = bool(game.get('finished'))
                if gid not in self.order:
                    self.order.append(gid)
                status = event.get('status')
                result = None
                if event.get('finished') and isinstance(status, dict):
                    outcome = status.get('Finished')
                    if isinstance(outcome, dict) and outcome.get('Winner') in ('White', 'Black'):
                        result = outcome['Winner'] + ' won'
                    elif outcome == 'Draw':
                        result = 'Draw'
                    else:
                        result = 'Finished'
                elif event.get('finished'):
                    # Finished without a result: the game was aborted (hivegame.com deletes it, unrated).
                    white, black = str(event.get('white') or 'White')[:40], str(event.get('black') or 'Black')[:40]
                    who = game.get('aborted_by') or (black if white == self.user else white)
                    result = 'Aborted by ' + who
                    if not game.get('finished'):
                        self.log.append('%s vs %s was aborted by %s before it got going. Nothing was rated.' % (white, black, who))
                if game.get('turn') != int(event.get('turn') or 0) or 'turn_at' not in game:
                    game['turn_at'] = time.time()  # when this move began, for 'thinking so far' (the site may repeat an update mid-move)
                game.update(turn=int(event.get('turn') or 0), finished=bool(event.get('finished')), result=result,
                            white=str(event.get('white') or '')[:40], black=str(event.get('black') or '')[:40],
                            our_turn=bool(event.get('our_turn')), updated=time.time(),
                            timed=bool(event.get('timed')), increment=event.get('increment'),
                            white_left=event.get('white_left'), black_left=event.get('black_left'))
                if isinstance(event.get('history'), list) and len(event['history']) == int(event.get('turn') or 0) <= 10000:
                    game['moves'] = event['history']  # the move list as the site has it: the board shows each move from it (see board_pgn)
                    game['game_type'] = str(event.get('game_type') or '')[:20]
                if game.get('pending') and (game.get('finished') or game.get('turn') != game.get('pending_turn')):
                    game.pop('pending', None)  # answered by the game moving on (a takeback changes the turn too)
                if event.get('finished') and isinstance(event.get('how'), str):
                    game['how'] = event['how'][:20]  # Board, Resigned, Timeout, Repetition ...: for the end-of-game stamp
                # The clocks count down from when they last CHANGED: the site can repeat an update mid-move
                # with the same figures, and restarting the count there made the opponent's clock jump back up.
                # When each move was first seen, so the History entry can say how long every move took.
                game.setdefault('turn_seen', {}).setdefault(int(game.get('turn') or 0), time.time())
                clocks = (game.get('turn'), game.get('white_left'), game.get('black_left'))
                if clocks != game.get('clock_seen') or 'clock_at' not in game:
                    game['clock_seen'], game['clock_at'] = clocks, time.time()
                # An opponent who never makes a first move: abort after 90 seconds (the site allows it until both have moved).
                if not game['finished'] and game['turn'] < 2 and not game.get('abort_timer'):
                    game['abort_timer'] = True
                    timer = threading.Timer(ABORT_AFTER, self._abort_if_idle, args=(gid, self.generation))
                    timer.daemon = True
                    timer.start()
                if game['finished'] and not was_finished and self.repeat:
                    repeat_send = self._repeat_after(game)
                if game['finished'] and not was_finished and not self.repeat and standing_get() and reopen_get() and not any(not g.get('finished') for g in self.games.values()):
                    self.reopen, resync = True, True
                if game['finished'] and self.thinking == gid:
                    self.thinking = None
                game['base'] = event.get('base')
                game['speed'] = str(event.get('speed') or '')[:20]
                game['rated'] = event.get('rated')
                for side in ('white', 'black'):
                    card = event.get(side + '_card')
                    if isinstance(card, dict):
                        game[side + '_card'] = {k: card.get(k) for k in ('rating', 'change', 'bot', 'patreon', 'played', 'win', 'loss', 'draw', 'certainty')}
                if game['finished'] and isinstance(event.get('history'), list) and not game.get('saved'):
                    game['saved'] = True
                    self._record(game, event['history'])
            elif kind == 'think' and str(event.get('id')) in self.games:
                self.thinking = event['id']
                self.games[event['id']]['budget'] = str(event.get('args') or '')[:40]
            elif kind == 'info' and str(event.get('id')) in self.games:
                try:
                    self.games[event['id']].setdefault('evals', {})[str(int(event.get('turn') or 0))] = [
                        int(event['depth']), int(event['score']), str(event.get('move') or '')[:40]]
                    self.games[event['id']]['info'] = dict(turn=int(event.get('turn') or 0), depth=int(event['depth']),
                                                           score=int(event['score']), move=str(event.get('move') or '')[:40])
                except (KeyError, TypeError, ValueError):
                    pass
            elif kind == 'move' and str(event.get('id')) in self.games:
                game = self.games[event['id']]
                game['last_move'] = str(event.get('move') or '')[:40]
                moves = game.get('moves')
                if isinstance(moves, list) and len(moves) == int(event.get('turn') or 0) and game['last_move']:
                    piece, _, where = game['last_move'].partition(' ')
                    game['moves'] = moves + [[piece, where]]  # our move, on the board at once (the site's update confirms it)
                game['turn'] = int(event.get('turn') or 0) + 1
                game['our_turn'] = False
                game['turn_at'] = time.time()  # the opponent's move begins now: its 'thinking so far' counts from here
                game['updated'] = time.time()
                # Our move is on its way: the opponent's clock starts now. (Counting it from the site's last
                # update - the start of OUR turn - took our thinking time off the opponent's clock until the
                # next update, and the spoken countdown was scheduled from that wrong figure.)
                game['clock_at'] = time.time()
                game['clock_seen'] = (game['turn'], game.get('white_left'), game.get('black_left'))
                if self.thinking == event['id']:
                    self.thinking = None
                # The engine's final word on the move it just played: a forced loss (it is mated however it plays).
                info = game.get('info') or {}
                if (resign_lost_get() and not self.manual and not game.get('finished') and not game.get('resigned')
                        and info.get('turn') == int(event.get('turn') or 0) and int(info.get('score') or 0) < -99000
                        and int(info.get('depth') or 0) >= 4):
                    game['resigned'] = True
                    resign = (str(event['id']), 'White' if game.get('white') == self.user else 'Black', 100000 + int(info['score']))
        if refused:
            self.stop()
        if creates:
            try:
                with self.lock:
                    if open_all_get() and len(creates) > 1:
                        self.batch_pending, self.batch_message = len(creates), 'All standard timings open again.'
                for r in creates:
                    self._send(dict(r, cmd='challenge', opponent=None))
                with self.lock:
                    if not (open_all_get() and len(creates) > 1):
                        self.log.append('Game over: put %d open challenge%s back up.' % (len(creates), '' if len(creates) == 1 else 's'))
            except ValueError:
                pass
        if withdraws or resync:
            try:
                for cid in dict.fromkeys(withdraws):
                    self._send(dict(cmd='withdraw', id=str(cid)))
                if withdraws:
                    with self.lock:
                        if open_all_get() and len(set(withdraws)) > 1:
                            self.log.append('Game started: all standard timings closed until it ends.')
                        else:
                            self.log.append('A game started: took back %d other waiting challenge%s.' % (
                                len(set(withdraws)), '' if len(set(withdraws)) == 1 else 's'))
                elif resync:
                    self._send(dict(cmd='resync'))
            except ValueError:
                pass
        if repeat_send:
            timer = threading.Timer(3, self._repeat_challenge, args=(repeat_send, self.generation))
            timer.daemon = True
            timer.start()
        if resign:
            try:
                self._send(dict(cmd='control', id=resign[0], what='Resign', color=resign[1]))
                with self.lock:
                    self.log.append('Resigned: the engine saw a forced loss in %d.' % resign[2])
            except ValueError:
                pass

    def _restore(self):
        """Bring the last few finished games back after a restart, with the engine's scores, so they can still be stepped through."""
        try:
            lines = [line for line in (BOT_DIR / 'games.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()][-8:]
        except Exception:
            return
        now = time.time()
        for n, line in enumerate(lines):
            try:
                row = json.loads(line)
                gid = str(row['id'])
                moves = row.get('moves') or []
                if len(moves) < 2:
                    continue
                evals = {str(k): v for k, v in (row.get('evals') or {}).items()}
                game = dict(id=gid, white=row.get('white'), black=row.get('black'), result=row.get('result'), finished=True, saved=True,
                            turn=len(moves), last_move=moves[-1] if moves else '', our_turn=False, updated=now - (len(lines) - n),
                            timed=False, base=row.get('base'), increment=row.get('increment'), speed=row.get('speed'), rated=row.get('rated'),
                            white_card=row.get('white_card'), black_card=row.get('black_card'), evals=evals)
                if evals:
                    last = max(evals, key=lambda k: int(k))
                    game['info'] = dict(turn=int(last), depth=int(evals[last][0]), score=int(evals[last][1]), move=str(evals[last][2]))
                self.games[gid] = game
                if gid in self.order:
                    self.order.remove(gid)
                self.order.append(gid)
            except Exception:
                continue

    def _record(self, game, history):
        """Append a finished game to FoulBroodData/hivegame-bot/games.jsonl (moves, result, our evaluations)."""
        try:
            moves = [' '.join(str(x) for x in pair).strip() for pair in history if isinstance(pair, list)][:2000]
            if len(moves) < 2:
                return  # aborted before the clock started: nothing to keep
            row = dict(id=game['id'], white=game.get('white'), black=game.get('black'), result=game.get('result'),
                       bot=self.user, engine=self.engine_name, base=game.get('base'), increment=game.get('increment'),
                       finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), moves=moves,
                       speed=game.get('speed'), rated=game.get('rated'), white_card=game.get('white_card'), black_card=game.get('black_card'),
                       evals=game.get('evals') or {}, hand=sorted(set(game.get('hand') or [])))
            BOT_DIR.mkdir(parents=True, exist_ok=True)
            with (BOT_DIR / 'games.jsonl').open('a') as out:
                out.write(json.dumps(row) + '\n')
            # The viewer's History tab.
            import library
            n = len(moves)
            seen = {int(k): v for k, v in (game.get('turn_seen') or {}).items()}
            cards = [game.get('white_card') or {}, game.get('black_card') or {}]
            clock = '%d+%d' % (int(game['base']) // 60, int(game.get('increment') or 0)) if game.get('base') else ''
            library.add(dict(
                game='Base+MLP;InProgress;%s[%d];%s' % ('White' if n % 2 == 0 else 'Black', n // 2 + 1, ';'.join(moves)),
                white=game.get('white'), black=game.get('black'),
                result=(game.get('result') or 'Finished') + ({'Resigned': ' by resignation', 'Timeout': ' on time'}.get(str(game.get('how') or ''), '')
                                                             if str(game.get('result') or '').endswith(' won') else ''), source='Live',
                time_control=(clock + (' rated' if game.get('rated') else ' casual' if game.get('rated') is False else '')).strip(),
                played=time.strftime('%Y-%m-%dT%H:%M:%S'), url='https://hivegame.com/game/' + str(game['id']),
                white_rating=cards[0].get('rating'), black_rating=cards[1].get('rating'),
                white_change=cards[0].get('change'), black_change=cards[1].get('change'),
                white_kind='Bot' if cards[0].get('bot') else 'Human', black_kind='Bot' if cards[1].get('bot') else 'Human',
                note=(('Played by ' + self.engine_name) if self.engine_name else '') + (
                    ' · %d move%s by hand' % (len(set(game['hand'])), '' if len(set(game['hand'])) == 1 else 's') if game.get('hand') else ''),
                times=[(round(seen[i] - seen[i - 1], 1) if i in seen and i - 1 in seen else None) for i in range(1, n + 1)]
                      if len(seen) > 2 else None))
        except Exception as exc:  # never let record-keeping disturb play
            self.log.append('Could not save the game record: %s' % str(exc)[:120])

    def board_pgn(self, url):
        """A game the bot is playing, as PGN from the move list the bot client sends with every update, or None.
        The board shows each new move from this at once: downloading the game page from hivegame.com after every move
        took seconds in a long game, and the board (and the engine insight on it) lagged the game."""
        from hivegame import pgn_from_data
        with self.lock:
            for gid, game in self.games.items():
                moves = game.get('moves')
                if (str(url or '').rstrip('/').split('/')[-1] != gid or game.get('finished') or not isinstance(moves, list)
                        or len(moves) != int(game.get('turn') or 0)):
                    continue
                data = dict(finished=False, game_status='InProgress' if moves else 'NotStarted', history=[list(m) for m in moves],
                            turn=len(moves), game_type=game.get('game_type') or 'MLP',
                            white_player=dict(username=game.get('white') or 'White'), black_player=dict(username=game.get('black') or 'Black'))
                try:
                    return pgn_from_data(data, gid)
                except ValueError:
                    return None
        return None

    # ---- what the panel sees -------------------------------------------------------------
    def view(self):
        with self.lock:
            games = [{k: v for k, v in self.games[g].items() if k not in ('saved', 'moves')} for g in self.order[-8:]]  # evals go along so a finished game can be stepped through with its scores
            for game in games:
                game['url'] = 'https://hivegame.com/game/' + game['id']
                game['thinking'] = self.thinking == game['id']
                game['clock_age'] = max(0.0, time.time() - game.get('clock_at', time.time()))
                game['turn_age'] = max(0.0, time.time() - game.get('turn_at', game.get('clock_at', time.time())))
            live = [g for g in games if not g.get('finished')]
            current = max(live, key=lambda g: g.get('updated', 0)) if live else None
            return dict(state=self.state, message=self.message, user=self.user, engine=self.engine_name,
                        running=self.proc is not None or self.state in ('building', 'starting'),
                        current=current, games=games, accepted=self.accepted, log=list(self.log)[-6:],
                        client_ready=_from_source() or _bundled() is not None, needs_build=_needs_build(),
                        saved_login=saved_login(), accept=list(self.accept), max_games=self.max_games,
                        anyone=self.anyone, humans=bool(getattr(self, 'humans', False)), direct=bool(getattr(self, 'direct', False)), clock=list(self.clock) if self.clock else None,
                        direct_min=list(_direct_range('direct_min')), direct_max=list(_direct_range('direct_max')),
                        direct_who=_direct_choice('direct_who'), direct_rated=_direct_choice('direct_rated'), direct_color=_direct_choice('direct_color'),
                        lobby=list(self.lobby) if self.state == 'connected' else [],
                        online=list(getattr(self, 'online', [])) if self.state == 'connected' else [],
                        site=True if self.state == 'connected' else site_online(),
                        manual=bool(self.manual) and self.state == 'connected', refused=self.refused, cleared=cleared_get(),
                        resign_lost=resign_lost_get(), standing=len(standing_get()), reopen=reopen_get(), open_all=open_all_get(),
                        repeat=bool(self.repeat), repeat_target=dict(self.repeat_target) if self.repeat_target else None,
                        repeat_available=self._repeat_candidate() is not None)


_CLEARED = {}


def cleared_get():
    """The finished game the user cleared off the Online board; kept in a file so every window and a restart agree."""
    if 'v' not in _CLEARED:
        try:
            _CLEARED['v'] = (BOT_DIR / 'live-cleared.txt').read_text(encoding='utf-8').strip() or None
        except Exception:
            _CLEARED['v'] = None
    return _CLEARED['v']


_REOPEN = {}


_OPEN_ALL = {}


def open_all_get():
    """Whether an open challenge is kept up at every standard time control; kept in a file."""
    if 'v' not in _OPEN_ALL:
        try:
            _OPEN_ALL['v'] = (BOT_DIR / 'open-all-standard.txt').read_text(encoding='utf-8').strip() == '1'
        except OSError:
            _OPEN_ALL['v'] = False
    return _OPEN_ALL['v']


def open_all_set(on):
    _OPEN_ALL['v'] = bool(on)
    try:
        (BOT_DIR / 'open-all-standard.txt').write_text('1' if on else '0', encoding='utf-8')
    except OSError:
        pass


def reopen_get():
    """Whether open challenges are put back up after each game (on unless switched off); kept in a file."""
    if 'v' not in _REOPEN:
        try:
            _REOPEN['v'] = (BOT_DIR / 'reopen-challenges.txt').read_text(encoding='utf-8').strip() != '0'
        except Exception:
            _REOPEN['v'] = True
    return _REOPEN['v']


def reopen_set(on):
    _REOPEN['v'] = bool(on)
    try:
        (BOT_DIR / 'reopen-challenges.txt').write_text('1' if on else '0', encoding='utf-8')
    except Exception:
        pass


_STANDING = {}


def standing_get():
    """Open challenges the bot keeps up: put back after each game. Kept in a file so restarts do not lose them."""
    if 'v' not in _STANDING:
        try:
            rows = json.loads((BOT_DIR / 'standing-challenges.json').read_text(encoding='utf-8'))
            _STANDING['v'] = [r for r in rows if isinstance(r, dict) and isinstance(r.get('base'), int)][:8]
        except Exception:
            _STANDING['v'] = []
    return _STANDING['v']


def standing_set(rows):
    _STANDING['v'] = list(rows)[:8]
    try:
        (BOT_DIR / 'standing-challenges.json').write_text(json.dumps(_STANDING['v']), encoding='utf-8')
    except Exception:
        pass


def _standing_key(row):
    return (int(row.get('base') or 0), int(row.get('increment') or 0), row.get('rated') is not False)


_RESIGN = {}


def resign_lost_get():
    """Whether the bot resigns once its engine sees a forced loss; kept in a file so it survives restarts."""
    if 'v' not in _RESIGN:
        try:
            _RESIGN['v'] = (BOT_DIR / 'resign-when-lost.txt').read_text(encoding='utf-8').strip() == '1'
        except Exception:
            _RESIGN['v'] = False
    return _RESIGN['v']


def resign_lost_set(on):
    _RESIGN['v'] = bool(on)
    try:
        (BOT_DIR / 'resign-when-lost.txt').write_text('1' if on else '0', encoding='utf-8')
    except Exception:
        pass


def cleared_set(value):
    _CLEARED['v'] = str(value)[:64] if value else None
    try:
        (BOT_DIR / 'live-cleared.txt').write_text(_CLEARED['v'] or '', encoding='utf-8')
    except Exception:
        pass


_SITE = {'ok': None, 'at': 0.0, 'busy': False}


def _site_check():
    ok = False
    try:
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError
        try:
            with urlopen(Request('https://hivegame.com/', headers={'User-Agent': 'FoulBrood/1.0 (connection check)'}), timeout=6) as r:
                ok = r.status < 500
        except HTTPError as e:
            ok = e.code < 500
    except Exception:
        ok = False
    _SITE.update(ok=ok, at=time.time(), busy=False)


def site_online():
    """Whether hivegame.com can be reached from this computer (checked in the background, at most every 30 s)."""
    if not _SITE['busy'] and time.time() - _SITE['at'] > 30:
        _SITE['busy'] = True
        threading.Thread(target=_site_check, daemon=True).start()
    return _SITE['ok']


BOT = HiveBot()


def _backfill_history():
    """First run of the History tab: bring in the bot games recorded before it existed."""
    if library is None or library.INDEX.exists():
        return
    try:
        rows = [json.loads(line) for line in (BOT_DIR / 'games.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    except (OSError, ValueError):
        return
    for row in rows:
        try:
            moves = [m for m in row.get('moves') or [] if isinstance(m, str) and m]
            if not moves or not row.get('result'):
                continue  # aborted before it got going
            n = len(moves)
            cards = [row.get('white_card') or {}, row.get('black_card') or {}]
            clock = '%d+%d' % (int(row['base']) // 60, int(row.get('increment') or 0)) if row.get('base') else ''
            played = ''
            try:
                played = time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(__import__('calendar').timegm(time.strptime(row['finished'], '%Y-%m-%dT%H:%M:%SZ'))))
            except (KeyError, ValueError):
                pass
            library.add(dict(
                game='Base+MLP;InProgress;%s[%d];%s' % ('White' if n % 2 == 0 else 'Black', n // 2 + 1, ';'.join(moves)),
                white=row.get('white'), black=row.get('black'), result=row.get('result'), source='Live',
                time_control=(clock + (' rated' if row.get('rated') else ' casual' if row.get('rated') is False else '')).strip(),
                played=played, url='https://hivegame.com/game/' + str(row.get('id')),
                white_rating=cards[0].get('rating'), black_rating=cards[1].get('rating'),
                white_change=cards[0].get('change'), black_change=cards[1].get('change'),
                white_kind='Bot' if cards[0].get('bot') else ('Human' if cards[0] else ''),
                black_kind='Bot' if cards[1].get('bot') else ('Human' if cards[1] else ''),
                note=('Played by ' + str(row.get('engine'))) if row.get('engine') else ''))
        except Exception:
            continue


try:
    _backfill_history()
except Exception:
    pass


ENGINES_DIR = Path(os.environ.get('FOULBROOD_DATA_DIR', str(Path.home() / 'Documents/Codex/FoulBroodData'))) / 'Engines'
# One built-in engine: FoulBrood Engine, with its opening book (10 Dec: the release has only this one). A copy without
# the book (Engines/ThoraxRex-NoBook) is a developer's tool: if it is there it is listed as an ordinary engine,
# "FoulBrood Engine No Book", and it is never shipped, installed or forced back.
BUILT_IN = [ENGINES_DIR / 'ThoraxRex' / ('thoraxrex' + EXE)]
NO_BOOK = ENGINES_DIR / 'ThoraxRex-NoBook' / ('thoraxrex' + EXE)
# The engine shipped inside the app (engines/<system>-<cpu>/ThoraxRex).
BUNDLED_ENGINES = Path(__file__).resolve().parent.parent / 'engines'
_built_in_checked = False


def _install_bundled_engines():
    """First run on a new computer: copy the engine that ships with the app into FoulBroodData/Engines."""
    import shutil
    source = BUNDLED_ENGINES / _platform_tag()
    for path in BUILT_IN:
        src = source / path.parent.name
        if path.is_file() or not (src / path.name).is_file():
            continue
        try:
            shutil.copytree(src, path.parent, dirs_exist_ok=True)
            if os.name != 'nt':
                path.chmod(0o755)
        except OSError:
            pass


def _built_in_name(name):
    """The built-in engine's name: "FoulBrood Engine" (a published version keeps its number), never "Book"."""
    import external_engines
    shown = external_engines.foulbrood_name(name) if isinstance(name, str) and name.startswith(('ThoraxRex', 'FoulBrood')) else 'FoulBrood Engine'
    return shown.replace(' Formi Book', '').replace(' Book', '').replace(' No', '')


def _no_book_name(name):
    return _built_in_name(name) + ' No Book'


def install_built_in(engines):
    """Called when the viewer starts, so the engine is ready in Local, Analysis and Online from the first run."""
    _install_bundled_engines()
    _ensure_built_in(engines)
    _check_built_in_update()


# ---- A new version of the app ships a different FoulBrood engine: ask before it becomes the built-in one ----
UPDATE_FILE = ENGINES_DIR.parent / 'engine-update.json'  # remembers a shipped engine the person chose to keep out
_built_in_update = None


def _folder_print(folder):
    """A fingerprint of an engine folder (program, net, opening book): same files, same fingerprint."""
    import hashlib
    digest = hashlib.sha256()
    for path in sorted(p for p in Path(folder).rglob('*') if p.is_file()):
        digest.update(str(path.relative_to(folder)).encode() + b'\0')
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _check_built_in_update():
    """Compare the engine inside the app with the installed built-in one (they differ after an app update)."""
    global _built_in_update
    _built_in_update = None
    try:
        source = BUNDLED_ENGINES / _platform_tag()
        changed = [p.parent.name for p in BUILT_IN
                   if p.is_file() and (source / p.parent.name / p.name).is_file()
                   and _folder_print(source / p.parent.name) != _folder_print(p.parent)]
        if not changed:
            return
        key = '|'.join(_folder_print(source / name) for name in changed)
        try:
            declined = json.loads(UPDATE_FILE.read_text(encoding='utf-8')).get('declined')
        except (OSError, ValueError, AttributeError):
            declined = None
        if declined != key:
            _built_in_update = dict(key=key, folders=changed)
    except OSError:
        _built_in_update = None


def built_in_update_pending():
    return bool(_built_in_update)


def decline_built_in_update():
    """Cancel: keep the installed engine; this shipped version does not ask again."""
    global _built_in_update
    if not _built_in_update:
        return
    UPDATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    UPDATE_FILE.write_text(json.dumps(dict(declined=_built_in_update['key'])), encoding='utf-8')
    _built_in_update = None


def accept_built_in_update(engines):
    """OK: the engine shipped with the app becomes the built-in one. The new folder is copied in full first, then
    swapped in by renaming, so a running engine is never overwritten; the previous engine is kept in a backup folder."""
    global _built_in_update
    if not _built_in_update:
        return None
    import shutil
    source = BUNDLED_ENGINES / _platform_tag()
    backup = ENGINES_DIR / ('previous-built-in-' + time.strftime('%Y%m%d-%H%M%S'))
    for name in _built_in_update['folders']:
        target, fresh = ENGINES_DIR / name, ENGINES_DIR / (name + '.new')
        shutil.rmtree(fresh, ignore_errors=True)
        shutil.copytree(source / name, fresh)
        if os.name != 'nt':
            (fresh / ('thoraxrex' + EXE)).chmod(0o755)
        backup.mkdir(parents=True, exist_ok=True)
        try:
            if target.exists():
                os.replace(target, backup / name)
            os.replace(fresh, target)
        except OSError:
            if not target.exists() and (backup / name).exists():
                os.replace(backup / name, target)  # put the previous engine back
            shutil.rmtree(fresh, ignore_errors=True)
            raise ValueError('The engine is busy. Stop any game or analysis using FoulBrood, then try again.')
    # The built-in entries keep their place and settings; their name (version) and abilities come from the new program.
    import external_engines
    for path in BUILT_IN:
        entry = next((e for e in engines.entries if e.get('path') == str(path)), None)
        if entry and path.is_file():
            try:
                checked = external_engines.inspect_engine(str(path))
            except (OSError, ValueError):
                continue
            for key in ('name', 'capabilities', 'setup_supported', 'finish_supported', 'score_adapter', 'review_supported'):
                if key in checked:
                    entry[key] = checked[key]
            entry['name'] = _built_in_name(entry.get('name'))
            entry['connected'] = True
    engines.save()
    _built_in_update = None
    try:
        UPDATE_FILE.unlink()
    except OSError:
        pass
    return str(backup)


def _ensure_built_in(engines):
    """The FoulBrood engine is part of the viewer: put it back if it is missing, reconnect it if it was disconnected."""
    global _built_in_checked
    if _built_in_checked or engines is None:
        return
    _built_in_checked = True
    try:
        import external_engines
        for path in BUILT_IN:
            if not path.is_file():
                continue
            entry = next((e for e in engines.entries if e.get('path') == str(path)), None)
            if entry is None:
                engines.add(external_engines.inspect_engine(str(path)))
                entry = next((e for e in engines.entries if e.get('path') == str(path)), None)
            if entry is not None and (not entry.get('connected') or entry.get('name') != _built_in_name(entry.get('name'))):
                entry['connected'] = True
                entry['name'] = _built_in_name(entry.get('name'))  # "FoulBrood Engine" (was "FoulBrood Engine Book")
                engines.save()
        # The developer's copy without the book keeps a name of its own.
        plain = next((e for e in engines.entries if e.get('path') == str(NO_BOOK)), None)
        if plain is not None and plain.get('name') != _no_book_name(plain.get('name')):
            plain['name'] = _no_book_name(plain.get('name'))
            engines.save()
        # A fresh install: FoulBrood Engine is the engine for insight, review and Local play.
        chosen = engines.get(engines.analysis_engine) or {}
        missing = chosen.get('path') and engines.analysis_engine != 'Computer' and not Path(chosen['path']).exists()  # its program was moved or deleted
        if engines.analysis_engine in (None, 'Computer') or missing or not engines.connected(engines.analysis_engine):
            book = next((e for e in engines.entries if e.get('path') == str(BUILT_IN[0]) and e.get('connected')), None)
            if book:
                engines.analysis_engine = book['id']
                engines.save()
    except Exception:
        pass


def hivebot_action(payload, engines):
    """Handle the bot panel's actions. `engines` is the viewer's EngineLibrary."""
    # Show the engine under the FoulBrood name, without net tag or build number (the viewer does the same when it starts).
    for entry in getattr(engines, 'entries', None) or []:
        name = entry.get('name') if isinstance(entry, dict) else None
        if isinstance(name, str):
            from external_engines import foulbrood_name
            if foulbrood_name(name) != name:
                entry['name'] = foulbrood_name(name)
    _ensure_built_in(engines)
    action = payload.get('action')
    if isinstance(action, str) and action.startswith('hivebot_library_'):
        # Bridge for the History tab until the viewer has been restarted with its own library route.
        import library
        return library.library_action(dict(payload, action=action[len('hivebot_'):]))
    if action == 'hivebot_status':
        if payload.get('lobby'):
            BOT.refresh_lobby()
        return BOT.view()
    if action == 'hivebot_open_all':
        return BOT.open_all(payload.get('on') is True, payload.get('rated') is not False, payload.get('color'),
                            payload.get('min_rating'), payload.get('max_rating'))
    if action == 'hivebot_repeat':
        return BOT.set_repeat(payload.get('on') is True)
    if action == 'hivebot_reopen':
        reopen_set(payload.get('on'))
        return BOT.view()
    if action == 'hivebot_resign_lost':
        resign_lost_set(payload.get('on'))
        return BOT.view()
    if action == 'hivebot_cleared':
        cleared_set(payload.get('id'))
        return BOT.view()
    if action == 'hivebot_withdraw':
        return BOT.withdraw(payload.get('id'))
    if action == 'hivebot_reject':
        return BOT.reject(payload.get('id'))
    if action == 'hivebot_take':
        return BOT.take(payload.get('id'))
    if action == 'hivebot_manual':
        return BOT.set_manual(payload.get('on'), payload.get('id'), payload.get('move'))
    if action == 'hivebot_move':
        return BOT.hand_move(payload.get('id'), payload.get('move'))
    if action == 'hivebot_control':
        return BOT.control(payload.get('id'), payload.get('what'))
    if action == 'hivebot_stop':
        return BOT.stop()
    if action == 'hivebot_challenge':
        return BOT.challenge(payload.get('opponent'), payload.get('base'), payload.get('increment'),
                             payload.get('rated') is not False, payload.get('color'),
                             payload.get('min_rating'), payload.get('max_rating'))
    if action in ('hivebot_accept', 'hivebot_start'):
        BOT.humans = payload.get('humans') is True
        BOT.direct = payload.get('direct') is True  # accept challenges sent to us by name (never during a game)
        if BOT.direct and BOT.repeat:
            with BOT.lock:
                BOT.repeat, BOT.repeat_target, BOT.repeat_restore_direct = False, None, False  # the two never together: one game at a time
        # The range of time controls taken automatically; challenges outside it wait in the list for Accept or Reject.
        for key in ('direct_who', 'direct_rated', 'direct_color'):
            if payload.get(key) is not None:
                _set_direct_choice(key, payload.get(key))
        for key in ('direct_min', 'direct_max'):
            clock = BOT._clock(payload.get(key)) if payload.get(key) is not None else None
            if clock:
                _set_direct_range(key, clock)
    if action == 'hivebot_accept':
        return BOT.set_accept(payload.get('accept'), payload.get('max_games'), payload.get('anyone') is True,
                              payload.get('clock'))
    if action == 'hivebot_open':
        # Open a game page in the Mac's default browser. Only hivegame.com game links are accepted.
        url = str(payload.get('url') or '')
        if not re.fullmatch(r'https://hivegame\.com/game/[A-Za-z0-9_-]{1,40}', url):
            raise ValueError('Not a hivegame.com game link.')
        subprocess.Popen(['/usr/bin/open', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return BOT.view()
    if action == 'hivebot_save_reference':
        # Saves opening-reference text gathered in the browser to one fixed file in the bot's data folder.
        text = payload.get('text')
        if not isinstance(text, str) or len(text) > 4_000_000:
            raise ValueError('Nothing to save.')
        target = BOT_DIR / 'opening-reference.json'
        BOT_DIR.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
        return dict(saved=len(text))
    if action == 'hivebot_forget':
        keychain_forget()
        return BOT.view()
    if action == 'hivebot_start':
        entry = engines.get(payload.get('engine'))
        if entry is None or not entry.get('connected') or not entry.get('path'):
            raise ValueError('Choose a connected engine for the bot.')
        return BOT.start(payload.get('login'), payload.get('password'), entry, payload.get('accept'),
                         payload.get('max_games'), payload.get('min_base'), payload.get('remember') is True,
                         payload.get('anyone') is True, payload.get('clock'))
    raise ValueError('Unknown bot action.')


def _awake_watch():
    """While the bot is playing a game, the computer must not go to sleep (it would lose on time)."""
    import awake
    playing = False
    while True:
        time.sleep(5)
        try:
            with BOT.lock:
                now = BOT.proc is not None and any(not g.get('finished') for g in BOT.games.values())
        except Exception:
            now = False
        if now != playing:
            playing = awake.keep_awake(now)


threading.Thread(target=_awake_watch, daemon=True).start()
atexit.register(lambda: __import__('awake').keep_awake(False))

