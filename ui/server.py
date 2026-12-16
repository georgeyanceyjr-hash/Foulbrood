import platform_support  # first: on Windows, no helper program opens a console window
from external_engines import EngineLibrary, UHP, inspect_engine, configure_reporting, parse_score, discover_engines, canonical_move
from opening_book import OpeningBook
from game_review import Review
from position_try import PositionTry
#!/usr/bin/env python3
"""Loopback-only local board. Python standard library; no accounts or services."""
from import_game import read_export, reported_result, player_names
from hivegame import fetch_game
import hivebot
import importlib
from export_game import export_game
from review_file import save_review, read_review, engine_matches, engine_identity, MAX_REVIEW_BYTES
from live_analysis import capture, visible_history, history_points
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
# Draw offers to an engine: declined before this many moves (plies), and unless the engine's own score is below
# -DRAW_MARGIN (engine points; 100 is about -15 on the board scale). No ratings here, so no contempt on top.
DRAW_MIN_MOVES = 20
DRAW_MARGIN = 100
TIMES = {'1+2': (60,2), '3+3': (180,3), '5+4': (300,4), '10+10': (600,10), '20+20': (1200,20), 'untimed': (None,0)}
TERMINAL = ('WhiteWins','BlackWins','Draw')


class Clock:
    def __init__(self, initial, increment, now=time.monotonic):
        self.untimed = initial is None
        self.remaining = [None,None] if self.untimed else [float(initial),float(initial)]
        self.increment = increment
        self.started = None
        self.side = 0
        self.now = now

    def values(self):
        out = self.remaining.copy()
        if not self.untimed and self.started is not None:
            out[self.side] = max(0, out[self.side] - (self.now()-self.started))
        return out

    def pause(self):
        self.remaining = self.values()
        self.started = None

    def start(self, side):
        self.side = side
        self.started = None if self.untimed else self.now()

    def commit(self):
        if self.untimed:return True
        values = self.values()
        if values[self.side] <= 0:
            self.remaining = values
            self.started = None
            return False
        values[self.side] += self.increment
        self.remaining = values
        self.started = None
        return True


def match_budget_ms(remaining, increment, ply):
    """The time the HotFrass bot gives its engine in a real hivegame.com match (hive-hydra's
    bestmove_time_args): the increment plus a share of the clock, less 0.4 s, never more than a quarter
    of the clock or 2 minutes, never less than 1 s. The share follows the game: 1/16 of the clock for the
    side's first ten moves, 1/7 for moves 11-28 (the middlegame, where games against strong bots are
    decided) and 1/11 after that."""
    if remaining is None:return 10000
    cap=120
    ours=(ply or 0)//2+1
    share=16 if ours<=10 else 7 if ours<=28 else 11
    budget=min((increment or 0)+remaining/share-.4,remaining/4)
    return int(min(max(1,int(budget)),cap))*1000


def finish_budget_ms(remaining, increment):
    """Same whole-second soft/hard allocator as the unchanged Finish screen."""
    if remaining is None:
        # No bank: keep the existing ten-second hard bound, with a 2.5s soft goal.
        return 2500, 10000
    margin = min(.25, max(.02, remaining*.05))
    available = max(0, remaining-margin)
    soft = int(min(available, remaining/25 + .8*increment))*1000
    hard = max(soft, int(min(4*soft/1000, available))*1000)
    return soft, hard


def snapshot(command, game, move=None):
    args = [str(ROOT/'target/release/board_view'),command,game]
    if move is not None: args.append(move)
    p = subprocess.run(args, capture_output=True, text=True, timeout=15)
    if p.returncode: raise ValueError(p.stderr.strip() or 'Engine could not read this position.')
    return json.loads(p.stdout)


@lru_cache(maxsize=32)
def notation(game):
    p=subprocess.run([sys.executable,'-E','-s','-B',str(ROOT/'ui/notation.py')],input=game,
                     capture_output=True,text=True,timeout=45)
    if p.returncode:raise ValueError('The analytic translator could not read this history.')
    return json.loads(p.stdout)


@lru_cache(maxsize=256)
def notation_move(game,move):
    p=subprocess.run([sys.executable,'-E','-s','-B',str(ROOT/'ui/notation.py'),'--move'],input=json.dumps(dict(game=game,move=move)),capture_output=True,text=True,timeout=15)
    if p.returncode:raise ValueError('This move needs more notation detail.')
    return json.loads(p.stdout)


class Session:
    def __init__(self, data, time_control='1+2', players=None):
        self.data = data
        self.time_control = time_control
        self.players = players or ['Human','Computer']
        self.clock = Clock(*TIMES[time_control])
        self.move_sources = {}
        self.setup_placed = None
        self.past_clocks = []
        self.thoughts = [None,None]
        self.analysis_history = {}
        self.import_info = ''
        self.reported_result = None
        self.player_names = [None, None]
        self.review_data = None
        self.review_game = data['game']
        self.review_cache = {data['ply']:data}
        self.running = False
        self.timeout_side = None
        self.resigned_side = None
        self.draw_agreed = False  # a draw offered and accepted

    def start_turn_clock(self):
        self.clock.side = self.data['side']
        if self.data['ply'] >= 2: self.clock.start(self.data['side'])
        else: self.clock.started = None

    @property
    def finished(self):
        return self.timeout_side is not None or self.resigned_side is not None or getattr(self,'draw_agreed',False) or self.review_game.split(';')[1] in TERMINAL


class App:
    def __init__(self, engines=None, position=None):
        self.engines = engines or EngineLibrary()
        if engines is None:
            try:hivebot.install_built_in(self.engines)
            except Exception:pass
        self.lock = threading.RLock()
        self.play = Session(position if position is not None else snapshot('snapshot','Base+MLP'))
        preferred = self.engines.get(self.engines.analysis_engine)
        if preferred and preferred.get('connected'):  # Local opens as Human vs the selected engine (FoulBrood Engine on a fresh install)
            self.play.players = ['Human', preferred['id']]
        elif not self.engines.builtin_connected:
            self.play.players = ['Human', 'Human']
        self.analysis = None
        self.review = None
        self.position_try = None  # Try a move and Engine line on the Position page
        self.saved_reviews = {}
        self.mode = 'play'
        self.revision = 0
        self.book = OpeningBook(ROOT)
        self.book_enabled = False
        self.book_bypass_game = None
        self.hints = False
        self.hint_paused = False
        self.continuous_hints = False
        self.analysis_times = {'play': -1, 'analysis': 2000, 'live': -1}  # Local and Online start on Match timing; Analysis on the first choice
        self.live_view = False  # the Online page is showing
        if engines is None:self.restore_setup()  # the choices from last time (a fresh install keeps the defaults above)
        self.hint = None
        self.job = None
        self.search_started = None
        self.search_finished = False
        self.process = None
        self.error = ''
        self.last_seen = time.monotonic()
        self.insight_worker = None
        self.play_worker = None

    @property
    def session(self): return self.play if self.mode=='play' else self.analysis

    def fallback_engine(self):
        """When the selected engine is gone or disconnected: FoulBrood Engine, else the first connected engine
        (one that supports game review while a review is open)."""
        usable=[e for e in self.engines.entries if e.get('connected') and (not self.review or e.get('review_supported')) and (e.get('id')=='Computer' or Path(e.get('path') or '').exists())]
        book=next((e for e in usable if Path(e.get('path') or '').parent.name=='ThoraxRex'),None)
        return (book or (usable[0] if usable else {})).get('id')

    def restore_setup(self):
        """Local's players, time control and pieces, and the thinking times, as they were last chosen.
        Each is used only if it still makes sense (a removed engine falls back to the default)."""
        prefs=load_prefs()
        try:setup=json.loads(prefs.get('foulbrood_local_setup') or '{}')
        except ValueError:setup={}
        try:times=json.loads(prefs.get('foulbrood_thinking_times') or '{}')
        except ValueError:times={}
        if not isinstance(setup,dict):setup={}
        players=setup.get('players')
        if not (isinstance(players,list) and len(players)==2 and all(p=='Human' or (isinstance(p,str) and self.engines.connected(p)) for p in players)):
            players=self.play.players
        control=setup.get('time') if setup.get('time') in TIMES else self.play.time_control
        variant=setup.get('variant') if setup.get('variant') in ('Base','Base+MLP') else 'Base+MLP'
        names=self.play.player_names
        self.play=Session(snapshot('snapshot',variant),control,list(players))
        self.play.player_names=names
        allowed=(-1,2000,5000,15000,30000,60000,300000,900000,3600000,86400000)
        if isinstance(times,dict):
            for mode in ('play','analysis','live'):
                if times.get(mode) in allowed and not (mode=='analysis' and times[mode]==-1):self.analysis_times[mode]=times[mode]

    @property
    def analysis_ms(self): return self.analysis_times[self.time_key()]

    @analysis_ms.setter
    def analysis_ms(self, value): self.analysis_times[self.time_key()] = value

    def time_key(self):
        # The Online page has its own thinking time (Match timing there follows the hivegame.com game's clocks).
        return 'live' if self.mode=='analysis' and getattr(self,'live_view',False) and not self.review else self.mode

    def live_clock(self):
        """The live hivegame.com game on the board, HotFrass's or a watched one (Watch): (seconds left for the side to
        move, increment, ply), else None. Match timing thinks by this clock, as a player in that game would."""
        s=self.session;side=s.data['side']
        try:
            game=hivebot.BOT.view().get('current')
            if game and not game.get('finished') and game.get('timed'):
                left=game.get('white_left' if side==0 else 'black_left')
                if left is not None and s.data['ply']==int(game.get('turn') or 0):
                    return float(left),int(game.get('increment') or 0),s.data['ply']
        except Exception:pass
        try:
            gid=getattr(self,'tv_game',None)
            if gid:
                import hivetv
                with hivetv.FEED.lock:raw=hivetv.FEED.games.get(gid) or hivetv.FEED.pinned.get(gid)
                if raw:
                    g=hivetv.summary(raw)
                    left=g.get('white_left' if side==0 else 'black_left')
                    if g.get('timed') and not g.get('finished') and left is not None and s.data['ply']==int(g.get('turn') or 0):
                        return float(left),int(raw.get('time_increment') or 0),s.data['ply']
        except Exception:pass
        return None

    def analysis_budget_ms(self):
        if self.analysis_ms != -1:return self.analysis_ms
        if self.mode=='analysis':  # Online: the live game's clock for the side to move
            clock=self.live_clock()
            return match_budget_ms(*clock) if clock else 2000
        s=self.play
        if s.clock.untimed:return 15000  # no clock, no time strategy: the same 10 s a computer turn gets
        # Use the same clock allocation as a player, with UHP's one-second floor.
        return match_budget_ms(s.clock.values()[s.data['side']],s.clock.increment,s.data['ply'])

    def leave_review(self,stop=False):
        # Leaving the review page does not stop a running review: it carries on in the background
        # (it has its own engine process) and is picked up again, with its progress, on coming back.
        if self.review:
            if stop or self.review.status!='running':self.review.stop()
            self.hints=self.review.saved_hints
            key=(self.review.game,self.review.engine.get('id'),self.review.engine.get('path'))
            self.saved_reviews[key]=self.review
            self.review=None

    def reviews_with_work(self):
        reviews=list(self.saved_reviews.values())+([self.review] if self.review else [])
        return [r for r in reviews if r.has_work()]

    def analysis_review_available(self):
        return bool(self.analysis and (self.analysis.analysis_history or any(r.game==self.analysis.review_game for r in self.reviews_with_work())))

    def discard_analysis_reviews(self,keep=False):
        game=self.analysis.review_game if self.analysis else None
        if keep:
            # Another game is taking the Analysis board (opened from a file, History or the Online tab):
            # the review of the game that was there is kept, still running if it was.
            self.leave_review()
            return
        self.leave_review(stop=True)
        for r in self.saved_reviews.values():
            if r.game==game:r.stop()
        self.saved_reviews={k:r for k,r in self.saved_reviews.items() if r.game!=game}

    def review_clear_warning(self,payload):
        action=payload['action']
        if action=='review_start' and self.review and (self.review.rows or self.review.points) and not self.review.can_resume():
            return 'Starting this review again will clear its existing results and repeat the analysis.'
        replacing=action in ('load','review_load','setup_position','open_analysis') or self.mode=='analysis' and action in ('move','undo')
        if replacing and self.analysis_review_available():
            return 'This will replace the game or position associated with your review. The existing review results will no longer be shown. Continue?'
        if action in ('load','review_load','open_analysis') and self.analysis and (self.analysis.data['pieces'] or len(self.analysis.review_game.split(';'))>3):
            return 'This will replace the current Analysis position and game history. Continue?'
        if action=='engine_remove' and any(r.engine.get('id')==payload.get('id') for r in self.reviews_with_work()):
            return 'Removing this engine will clear its retained game review results. Continue?'
        return None

    def parallel_insight_allowed(self):
        s=self.session
        if self.mode!='play' or not s.running or s.finished or s.review_data is not None or 'Human' not in s.players:return False
        playing=s.players[s.data['side']];chosen=self.engines.analysis_engine
        if playing=='Human' or chosen==playing or not self.engines.connected(chosen):return False
        a=self.engines.get(playing);b=self.engines.get(chosen)
        return bool(a and b and Path(a['path']).resolve()!=Path(b['path']).resolve())

    def shutdown_engines(self):
        """Before quitting: stop searches and reviews (engines also exit when their pipes close)."""
        for step in (self.stop_insight_worker, lambda: self.invalidate(False), lambda: self.review and self.review.stop()):
            try:step()
            except Exception:pass

    def stop_insight_worker(self):
        worker=self.insight_worker
        if worker:
            with worker.lock:
                self.hint=worker.hint
                worker.invalidate()
            self.insight_worker=None

    def launch_parallel_insight(self, milliseconds):
        if milliseconds==-1:milliseconds=self.analysis_budget_ms()
        if not self.parallel_insight_allowed() or self.insight_worker:return
        # A separate analysis session reuses the adapters without sharing the
        # player's process, revision, clock, or move-completion callbacks.
        worker=App(engines=self.engines,position=self.session.data)
        worker.mode='analysis';worker.analysis=worker.play
        worker.book_enabled=False;worker.analysis_ms=milliseconds
        self.insight_worker=worker
        worker.launch_search('hint',milliseconds)

    def capture_live_insights(self):
        if self.mode!='play':return
        s=self.session;side=s.data['side'];thought=s.thoughts[side]
        player=s.players[side];chosen=self.engines.analysis_engine
        playing=self.engines.get(player);selected=self.engines.get(chosen)
        worker=self.insight_worker or self
        same=playing and selected and (player==chosen or playing.get('path')==selected.get('path'))
        duel=all(p!='Human' for p in s.players)
        if thought and thought['ply']==s.data['ply']+1 and (duel or same or not worker.hint):
            if playing:capture(s,engine_identity(playing),thought.get('evaluation'),thought.get('milliseconds',0))
        elif worker.hint and selected:
            capture(s,engine_identity(selected),worker.hint,getattr(worker,'search_milliseconds',self.analysis_budget_ms()))

    def invalidate(self, capture_analysis=True):
        if self.mode=='play' and self.play_worker and self.play_worker is not self:self.play_worker.invalidate(False)
        if capture_analysis:self.capture_live_insights()
        self.stop_insight_worker()
        for thought in self.session.thoughts:
            if thought and thought['status']=='thinking':thought['status']='stopped'
        self.revision += 1
        self.search_started = None
        self.search_finished = False
        self.hint = None
        self.job = None
        if self.process and self.process.poll() is None: self.process.terminate()
        self.process = None

    @staticmethod
    def position_key(game,ply=None):
        parts=game.split(';');moves=parts[3:] if ply is None else parts[3:3+ply]
        return parts[0]+'|'+';'.join(moves)

    def note_insight(self):
        # Analysis: every position the engine insight has rated is remembered (by its moves), so the move list can show
        # the rating on the move that led to it, also after stepping around in the game.
        if self.mode!='analysis' or self.review:return
        insight=self.insight_worker or self;hint=insight.hint;s=self.session
        if not hint or not hint.get('move') or s is None:return
        engine=self.engines.get(self.engines.analysis_engine)
        if not engine:return
        try:
            entry={0:dict(ply=0,game=s.data['game'],side=s.data['side'],engine=engine_identity(engine),milliseconds=0,evaluation=hint)}
            point=history_points(entry)[0]
        except Exception:return
        if point['score'] is None:return
        if not hasattr(self,'position_evals'):self.position_evals={}
        key=self.position_key(s.data['game'])
        old=self.position_evals.get(key)
        if old is None or (point.get('depth') or 0)>=(old[1] or 0):self.position_evals[key]=(point['score'],point.get('depth'),hint.get('move'))
        if len(self.position_evals)>5000:self.position_evals.pop(next(iter(self.position_evals)))

    def saved_review_rows(self,s):
        # Outside Game review (Analysis, Position): the colours and ratings of a review already done on this game.
        if self.mode!='analysis' or self.review is not None:return None
        try:
            found=[r for r in self.saved_reviews.values() if r.game==s.review_game and r.source!='in_game' and (r.rows or getattr(r,'single',None))]
            if not found:return None
            best=max(found,key=lambda r:len(r.rows)+len(getattr(r,'single',{})))
            return best.view()['rows']
        except Exception:return None

    def suggested_move(self,s,game,ply):
        """The engine's choice for move `ply` of `game` (from the position before it), wherever one is known:
        a Game review (live or saved), the Analysis insight, or what was recorded while the game was played on Local."""
        rows=[]
        if self.review is not None and self.review.game==s.review_game:
            rows=list(self.review.rows)+list(getattr(self.review,'single',{}).values())
        elif self.mode=='analysis':rows=self.saved_review_rows(s) or []
        row=next((r for r in rows if r.get('ply')==ply),None)
        if row:return None if row.get('label')=='Book' else row.get('alternative')
        found=getattr(self,'position_evals',{}).get(self.position_key(game,ply-1)) if self.mode=='analysis' else None
        if found and len(found)>2 and found[2]:return found[2]
        entry=s.analysis_history.get(ply-1)
        if entry and isinstance(entry.get('evaluation'),dict):return entry['evaluation'].get('move')
        return None

    def move_ratings(self,s):
        # The engine's rating of each move made in this game (White's view), for the move list:
        # Local, what was recorded at each move; Analysis, the rating of the position each move led to.
        try:
            total=len(s.review_game.split(';')[3:])
            out={p['ply']+1:[p['ply']+1,p['score'],p.get('depth')] for p in history_points(s.analysis_history) if p['score'] is not None and p['ply']<total}
            if self.mode=='analysis':
                evals=getattr(self,'position_evals',{})
                for k in range(1,total+1):
                    found=evals.get(self.position_key(s.review_game,k))
                    if found:out[k]=[k,found[0],found[1]]
            return [out[k] for k in sorted(out)]
        except Exception:return []

    def step_aside(self):
        # Leaving Local for another page: a game in progress carries on (its clocks and engines keep going).
        if self.mode=='play':self.invalidate()
        else:self.pause()

    def background_play(self):
        # While another page is open, a Local game that is running keeps playing: a second App
        # sharing the same Session (and lock) makes the engine moves and watches the clocks.
        s=self.play
        if self.mode=='play' or not s.running or s.finished or s.data['state'] in TERMINAL:return
        w=self.play_worker
        if w is None or w.play is not s:
            w=App(engines=self.engines,position=s.data);w.play=s;w.mode='play';w.lock=self.lock
            w.book=self.book;w.book_enabled=self.book_enabled;w.hints=False;self.play_worker=w
        w.last_seen=time.monotonic()
        if w.expired() or not s.running:return
        if w.job is None and s.players[s.data['side']]!='Human':
            w.launch_search('computer',match_budget_ms(s.clock.values()[s.data['side']],s.clock.increment,s.data['ply']))

    def pause(self):
        self.session.clock.pause()
        self.session.running = False
        self.invalidate()

    def expired(self):
        s = self.session
        if self.mode=='play' and s.running and not s.clock.untimed and s.data['ply'] >= 2 and s.clock.values()[s.data['side']] <= 0:
            s.timeout_side = s.data['side']
            self.pause()
            return True
        return False

    def move(self, text, source=None):
        s = self.session
        following = snapshot('play',s.data['game'],text)
        if self.mode=='play':
            if self.expired(): return
            before = s.clock.remaining.copy()
            if s.data['ply'] >= 2 and not s.clock.commit():
                s.timeout_side = s.data['side']; self.pause(); return
            s.past_clocks.append(before)
            self.capture_live_insights()
        s.data = following
        if source:s.move_sources[following['game']]=source
        if self.mode=='analysis':
            self.discard_analysis_reviews()
            s.analysis_history={}
            s.reported_result=None
        s.review_game=following['game'];s.review_cache={following['ply']:following}
        self.invalidate(capture_analysis=False)
        if self.mode=='play':
            s.running = following['state'] not in TERMINAL
            if s.running: s.start_turn_clock()

    def launch_search(self, kind, milliseconds):
        if kind=='hint' and milliseconds==-1:milliseconds=self.analysis_budget_ms()
        if kind=='hint' and self.parallel_insight_allowed():return self.launch_parallel_insight(milliseconds)
        if self.job is not None: return
        key=self.engines.analysis_engine if kind=='hint' else self.session.players[self.session.data['side']]
        if not self.engines.connected(key):return
        self.search_milliseconds=milliseconds
        if kind=='hint' and not self.engines.supports_setup(key) and '~' in self.session.data.get('game','').split(';',1)[0]:
            self.hint_paused=True
            self.error="Arbitrary board positions can't be analyzed with this engine."
            return
        if kind=='computer':
            self.session.thoughts[self.session.data['side']]=dict(engine=self.engines.get(key)['name'],milliseconds=milliseconds,ply=self.session.data['ply']+1,status='thinking',started=time.monotonic(),evaluation=None)
        if key!='Computer':return self.launch_external(milliseconds,kind,key)
        revision = self.revision
        game = self.session.data['game']
        side = self.session.data['side']
        if self.book_enabled and game!=self.book_bypass_game:
            entry=self.book.lookup(game,[m['move'] for m in self.session.data['legal']])
            if entry:
                result=dict(move=entry['move'],depth=entry['depth'],nodes=0,score=entry['score'],seconds=0,side=side,source='book')
                if kind=='computer':
                    self.session.thoughts[side].update(status='played',evaluation=result)
                    self.move(entry['move'],source='book')
                else:self.hint=result
                return
        self.job = kind
        self.search_started = time.monotonic()
        self.search_finished = False
        proc = subprocess.Popen([str(ROOT/'target/release/bench_search'),game,'infinite' if milliseconds==0 else str(milliseconds),'--progress'],
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.process = proc
        def work():
            result = None; error = None
            try:
                def parse(line):
                    depth,nodes,score,seconds,move=line.rstrip('\n').split('\t')
                    return dict(move=move,depth=int(depth),nodes=int(nodes),score=int(score) if score else None,
                                seconds=float(seconds),side=side,source='search')
                watchdog=None
                if milliseconds:
                    def timeout():
                        if proc.poll() is None:proc.kill()
                    watchdog=threading.Timer(milliseconds/1000+5,timeout);watchdog.daemon=True;watchdog.start()
                try:
                    for line in proc.stdout:
                        result=parse(line)
                        with self.lock:
                            if revision!=self.revision or self.process is not proc:return
                            if kind=='computer':self.session.thoughts[side]['evaluation']=result
                            else:self.hint=result
                    proc.wait()
                    stderr=proc.stderr.read()
                finally:
                    if watchdog:watchdog.cancel()
                if proc.returncode:raise ValueError(stderr.strip() or 'Analysis was interrupted.')
            except Exception as exc:
                proc.kill(); proc.wait(); error=str(exc)
            finally:
                proc.stdout.close();proc.stderr.close();proc.wait()
            with self.lock:
                if revision != self.revision: return
                self.job = None; self.process = None
                if error:
                    self.error=error
                    if kind=='computer': self.pause()
                    return
                if self.expired(): return
                if kind=='computer':
                    self.session.thoughts[side].update(status='played',evaluation=result)
                    try: self.move(result['move'],source='search')
                    except Exception as exc: self.error=str(exc); self.pause()
                else: self.hint=result; self.search_finished=True
        threading.Thread(target=work,daemon=True).start()

    def launch_external(self,milliseconds,kind,key):
        session=self.session;entry=self.engines.get(key)
        if not entry:self.error='Selected engine is unavailable.';self.pause();return
        revision=self.revision;game=session.data['game'];side=session.data['side'];self.job=kind;self.search_started=time.monotonic();started=time.monotonic()
        def work():
            engine=None;error=None;move=None;reported_move=None;lines=[];adapter=None
            try:
                engine=UHP(entry['path'])
                with self.lock:
                    if revision!=self.revision:return
                    self.process=engine.proc
                engine.reply();adapter=configure_reporting(engine,entry,True,preserve_opening=kind=='computer')
                if kind=='hint' and adapter=='foulbrood':
                    try:engine.command('options set AnalysisMode True')  # analysis uses its whole time (engines without it: ignored)
                    except ValueError:pass
                engine.command('newgame '+game)
                def progress(line,diagnostic=False):
                    candidate=None
                    if adapter=='mzinga' and not diagnostic and len(line.split(';'))>=3:candidate=line.split(';')[0]
                    elif adapter=='foulbrood' and diagnostic:
                        from external_engines import foulbrood_v2_record
                        record=foulbrood_v2_record(line)
                        if record:candidate=record['move']
                    elif adapter=='nokamute' and diagnostic:
                        match=re.search(r'bestmove[= ]+([^;]+)',line)
                        if match:candidate=match[1].strip()
                    if not candidate:return
                    report=parse_score(adapter,[] if diagnostic else [line],[line] if diagnostic else [],side,candidate)
                    if not report:return
                    # UHP engines may report an equivalent move with a
                    # different reference string while they are thinking.
                    # Convert it to our legal move spelling before publishing
                    # it so the live board can always draw the preview.
                    canonical=candidate
                    with self.lock:
                        if revision!=self.revision:return
                        try:canonical=canonical_move(snapshot,session.data,candidate)
                        except (KeyError,ValueError,IndexError):pass
                        result=dict(move=canonical,nodes=0,score=None,seconds=time.monotonic()-started,side=side,source='external',engine=entry['name']);result.update(report)
                        if kind=='computer':session.thoughts[side]['evaluation']=result
                        else:self.hint=result
                engine.on_line=progress;engine.on_diagnostic=lambda line:progress(line,True)
                if kind=='computer' and entry.get('finish_supported') is True:
                    # Re-read the live bank after startup/book setup, so those costs
                    # reduce the same running clock. Analysis/review keep their
                    # selected fixed limit and do not inherit a 4x allowance.
                    with self.lock:
                        if revision!=self.revision:return
                        soft,hard=finish_budget_ms(session.clock.values()[side],session.clock.increment)
                    lines=engine.command(f'bestmove finish_ms {soft} {hard}',hard/1000+3)
                else:
                    seconds=max(1,int(milliseconds/1000));limit=f'{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}'
                    lines=engine.command('bestmove time '+limit,seconds+3)
                if not lines:raise ValueError('Engine returned no move.')
                reported_move=lines[-1].split(';')[0];move=reported_move
                # Validate with our rules engine; UHP permits equivalent reference strings.
                following=snapshot('play',game,move)
                mark=following.get('last_move')
                if mark:move=next((m['move'] for m in session.data['legal'] if m['piece']==mark['piece'] and m.get('to')==mark['to']),move)
            except Exception as exc:error=str(exc)
            finally:
                if engine:engine.close()
            with self.lock:
                if revision!=self.revision:return
                self.process=None;self.job=None
                if error:
                    self.error=entry['name']+': '+error
                    if kind=='computer':self.pause()
                    return
                if self.expired():return
                result=dict(move=move,depth=None,nodes=0,score=None,seconds=time.monotonic()-started,side=side,source='external',engine=entry['name']);result.update(parse_score(adapter,lines,engine.diagnostics,side,reported_move,final=True))
                if kind=='hint':
                    self.hint=result;self.search_finished=True;return
                session.thoughts[side].update(status='played',evaluation=result)
                try:self.move(move,source=entry['name'])
                except Exception as exc:self.error=str(exc);self.pause()
        threading.Thread(target=work,daemon=True).start()

    def tick(self):
        with self.lock:
            s = self.session
            self.background_play()
            if self.review is not None:return
            if self.mode=='play' and self.play_worker and self.play_worker.job:return # its search finishes the move
            if time.monotonic()-self.last_seen>1800:
                if s.running:self.pause()
                elif self.job and not (self.job=='hint' and self.analysis_ms==0):self.invalidate()
                return
            if self.expired() or (self.mode=='play' and s.finished) or s.data['state'] in TERMINAL or s.timeout_side is not None or s.resigned_side is not None or getattr(s,'draw_agreed',False): return
            if self.mode=='play' and s.running and s.players[s.data['side']]!='Human':
                self.launch_search('computer',match_budget_ms(s.clock.values()[s.data['side']],s.clock.increment,s.data['ply']))
                if self.job=='computer' and self.hints and not self.hint_paused and not self.error:
                    self.launch_parallel_insight(self.analysis_ms)
            elif self.hints and not self.hint_paused and self.hint is None and not self.error and not (self.mode=='analysis' and self.position_try and self.position_try.busy):  # one engine search at a time
                self.launch_search('hint',self.analysis_ms)

    def view(self):
        if self.analysis_ms==-1 and self.time_key()=='play' and self.play.clock.untimed:self.analysis_ms=15000  # Local without a clock offers no Match timing (Online follows hivegame.com's clocks)
        if self.analysis_ms in (10000,600000):self.analysis_ms={10000:15000,600000:900000}[self.analysis_ms]  # times no longer offered
        with self.lock:
            self.last_seen=time.monotonic()
            self.note_insight()
            self.expired()
            self.capture_live_insights()
            s=self.session
            shown=s.review_data if self.mode=='play' and s.review_data is not None else s.data
            reviewing=self.mode=='play' and shown['ply']<len(s.review_game.split(';')[3:])
            if s.setup_placed and shown['ply']==0:
                shown=dict(shown);piece=next(p for p in shown['pieces'] if p['id']==s.setup_placed)
                shown['last_move']=dict(piece=piece['id'],from_=None,to=[piece['q'],piece['r']]);shown['last_move']['from']=shown['last_move'].pop('from_')
            insight=self.insight_worker or self
            recorded=reviewing or self.mode=='play' and s.finished or self.review and self.review.source=='in_game'
            finished=shown['ply']==len(s.review_game.split(';')[3:]) and (s.finished or s.reported_result in (*TERMINAL,'1-0','0-1','1/2-1/2'))
            return dict(**shown,move_ratings=self.move_ratings(s),saved_review_rows=self.saved_review_rows(s),recorded_analysis=visible_history(s.analysis_history,shown['ply'],finished=finished) if recorded else None,use_recorded_analysis=bool(recorded),review_work_available=bool(self.reviews_with_work()),analysis_review_available=self.analysis_review_available(),parallel_insight_allowed=self.parallel_insight_allowed(),insight_job=insight.job if insight.job=='hint' else None,engine_thoughts=[dict(t,elapsed=max(0,time.monotonic()-t['started']) if t['status']=='thinking' else (t.get('evaluation') or {}).get('seconds',0)) if t else None for t in s.thoughts],engines=[dict(e,connected=bool(e.get('connected')) and (e['id']=='Computer' or not e.get('path') or Path(e['path']).exists())) for e in self.engines.entries],builtin_connected=self.engines.builtin_connected,builtin_present=self.engines.builtin_present,analysis_engine=self.engines.analysis_engine,game_review=self.review.view() if self.review else None,position_try=self.position_try.view(s.data['game']) if self.position_try and self.mode=='analysis' and not self.review else None,setup_placed=s.setup_placed,reviewing=reviewing,review_game=s.review_game,live_game=s.data['game'],live_side=s.data['side'],mode=self.mode,players=s.players,time_control=s.time_control,
                        clocks=s.clock.values(),running=s.running,timeout_side=s.timeout_side,resigned_side=s.resigned_side,
                        import_info=s.import_info,player_names=s.player_names,reported_result=s.reported_result,play_finished=self.mode=='play' and s.finished,
                        completed_state='Draw' if getattr(s,'draw_agreed',False) else s.review_game.split(';')[1],draw_agreed=bool(getattr(s,'draw_agreed',False)),draw_offer_side=getattr(s,'draw_offer_side',None) if getattr(s,'draw_agreed',False) else None,review_total=len(s.review_game.split(';')[3:]),
                        engine_update=hivebot.built_in_update_pending(),book_available=self.book.data is not None,book_enabled=self.book_enabled,last_move_source=s.move_sources.get(shown['game']),search_elapsed=max(0,time.monotonic()-insight.search_started) if insight.job and insight.search_started is not None else None,search_finished=insight.search_finished,analysis_ms=self.analysis_ms,hints=self.hints,continuous_hints=self.continuous_hints,hint=None if reviewing else insight.hint,job=self.job,error=self.error or insight.error,revision=self.revision)

    def command(self, payload):
        # What if searches belong to the position they started on: a new position (load, clear, a move, another move
        # in the history, an arranged position, another page) ends them.
        before=self.session.data.get('game') if self.session else None
        try:return self._command(payload)
        finally:
            try:
                if self.position_try and self.position_try.busy and (self.session is None or self.session.data.get('game')!=before or self.mode!='analysis' or self.review):self.position_try.stop()
            except Exception:pass

    def _command(self, payload):
        with self.lock:
            action=payload['action'];s=self.session
            self.last_seen=time.monotonic();self.error=''
            if self.review and action in ('move','undo','analyze','hints','continuous_hints','calculate_instead','book_enabled'):
                raise ValueError('Return to Analysis to change or analyze this position.')
            if action=='review_start':
                selected=self.engines.get(self.engines.analysis_engine)
                if not selected or not selected.get('connected') or not selected.get('review_supported'):raise ValueError('Select an engine that supports game review.')
                if '~' in s.review_game.split(';')[0] and not self.engines.supports_setup(selected['id']):raise ValueError("This engine can't review an arranged position.")
                self.engines.check_variant(selected['id'],s.data['game'].split(';')[0])
            if action in ('analyze','hints','continuous_hints','calculate_instead') and not self.engines.connected(self.engines.analysis_engine):
                raise ValueError('Connect an engine in Engine to use analysis.')
            if (action in ('analyze','calculate_instead') or action in ('hints','continuous_hints') and bool(payload.get('enabled'))):
                if not self.engines.supports_setup(self.engines.analysis_engine) and '~' in s.data.get('game','').split(';',1)[0]:
                    raise ValueError("Arbitrary board positions can't be analyzed with this engine.")
            warning=self.review_clear_warning(payload)
            if warning and payload.get('confirm_review_clear') is not True:
                return dict(review_confirmation=warning)
            if action in ('engine_update_accept','engine_update_decline'):
                # A new app version ships a different FoulBrood engine (see hivebot.accept_built_in_update).
                if action=='engine_update_decline':hivebot.decline_built_in_update()
                else:
                    if self.position_try:self.position_try.stop()
                    self.stop_insight_worker();self.hint=None
                    if self.review:self.review.stop()
                    hivebot.accept_built_in_update(self.engines)
                    self.invalidate()
                return self.view()
            if action=='engine_select':
                if self.position_try:self.position_try.stop()  # a different engine: what it was working on stops
                self.capture_live_insights()
                key=payload.get('id')
                if not self.engines.connected(key):raise ValueError('Connect this engine first.')
                if self.review and not self.engines.get(key).get('review_supported'):raise ValueError('Choose an engine that supports game review.')
                self.stop_insight_worker();self.hint=None
                if self.job!='computer':self.invalidate()
                was_review=self.review is not None
                if was_review:self.leave_review()
                self.engines.analysis_engine=key
                self.hint_paused=False
                if key!='Computer' and self.analysis_ms in (0,500):self.analysis_ms=60000 if self.analysis_ms==0 else 2000
                self.engines.save()
                if was_review:self.command(dict(action='review_enter'))
            elif action=='engine_toggle':
                key=payload.get('id');connected=bool(payload.get('connected'))
                entry=self.engines.get(key)
                if not entry:raise ValueError('Engine not found.')
                if connected and 'checked_entry' in payload:
                    checked=payload['checked_entry']
                    if checked['path']!=entry['path']:raise ValueError('Engine program changed. Connect it again.')
                    for field in ('name','capabilities','score_adapter','score_format_check','setup_supported','finish_supported'):entry[field]=checked.get(field)
                    entry['review_supported']=entry.get('score_adapter') in ('foulbrood','mzinga','nokamute')
                entry['connected']=connected
                if not connected:
                    if key in self.play.players:
                        self.play.clock.pause();self.play.running=False;self.invalidate()
                        self.play.players=['Human' if p==key else p for p in self.play.players]
                    if key=='Computer':
                        self.hints=False;self.continuous_hints=False;self.invalidate()
                        if self.review:self.review.stop()
                if not self.engines.connected(self.engines.analysis_engine):
                    self.engines.analysis_engine=self.fallback_engine()
                    self.invalidate()
                    if self.review:self.review.stop()
                if self.engines.analysis_engine is None:self.hints=False
                if self.engines.analysis_engine!='Computer' and self.analysis_ms in (0,500):self.analysis_ms=60000 if self.analysis_ms==0 else 2000
                self.engines.save()
                if self.review and self.review.engine.get('id')!=self.engines.analysis_engine:
                    self.leave_review();self.command(dict(action='review_enter'))
            elif action=='engine_add':
                entry=self.engines.add(payload['entry'])
                if not self.engines.connected(self.engines.analysis_engine):self.engines.analysis_engine=self.fallback_engine() or entry['id'];self.engines.save()
            elif action=='engine_remove':
                key=payload.get('id')
                if key in self.play.players:raise ValueError('Choose different players and reset the board before removing this engine.')
                if self.engines.analysis_engine==key:raise ValueError('Disconnect this engine before removing it.')
                self.engines.remove(key)
                self.saved_reviews={k:r for k,r in self.saved_reviews.items() if r.engine.get('id')!=key}
            elif action=='server_restart':
                # Load new server code: the helper stops this server, then reopens the app, which starts a fresh one.
                script=Path.home()/'Documents'/'Codex'/'FoulBroodData'/'hivegame-bot'/'restart-viewer.sh'
                if not script.exists():raise ValueError('The restart helper is missing.')
                subprocess.Popen(['/bin/bash',str(script)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            elif action=='live_view':
                self.live_view=payload.get('on') is True  # the Online page opened or closed (its thinking time is its own)
                self.invalidate()
            elif action=='position_side':
                # Position page: grade a move tried on the board, or find the engine line, from the position shown.
                if self.mode!='analysis' or self.review:raise ValueError('Open the Position page first.')
                kind=payload.get('kind');move=payload.get('move')
                if kind not in ('line','try') or (kind=='try' and not isinstance(move,str)):raise ValueError('Invalid request.')
                if '~' in s.data['game'].split(';')[0] and not self.engines.supports_setup(self.engines.analysis_engine):raise ValueError("This engine can't start from an arranged position.")
                if self.position_try is None:self.position_try=PositionTry(self,snapshot,ROOT)
                self.stop_insight_worker()  # one engine search at a time
                length=payload.get('length') if type(payload.get('length')) is int else 4
                self.position_try.side(kind,s.data['game'],move,length);self.revision+=1
            elif action=='position_stop':
                if self.position_try:self.position_try.stop()
            elif action=='position_try_forget':
                if self.position_try and isinstance(payload.get('move'),str):self.position_try.forget(s.data['game'],payload['move'])
            elif action=='review_side':
                if not self.review or self.mode!='analysis':raise ValueError('Open Game review first.')
                kind=payload.get('kind');ply=payload.get('ply');move=payload.get('move')
                if kind not in ('line','try') or type(ply) is not int or (kind=='try' and not isinstance(move,str)):raise ValueError('Invalid review request.')
                length=payload.get('length') if type(payload.get('length')) is int else 4
                self.review.side(kind,ply,move,length);self.revision+=1
            elif action=='review_one':
                # A move the review has not reached: review just that one (when the review is not running).
                if not self.review or self.mode!='analysis':raise ValueError('Open Game review first.')
                ply=payload.get('ply')
                if type(ply) is not int:raise ValueError('Invalid review request.')
                self.review.review_single(ply);self.revision+=1
            elif action=='review_try_forget':
                if not self.review or self.mode!='analysis':raise ValueError('Open Game review first.')
                self.review.forget_try(payload.get('ply'),payload.get('move'));self.revision+=1
            elif action=='suggest_mark':
                # The board's "engine's choice" mark for the move that led to the position shown.
                game=payload.get('game');ply=payload.get('ply')
                if not isinstance(game,str) or type(ply) is not int or ply<1:return dict(mark=None)
                full=s.review_game if s.review_game else s.data['game']
                parts=game.split(';');moves=parts[3:]
                if len(moves)!=ply or parts[0]!=full.split(';')[0] or full.split(';')[3:3+ply]!=moves:return dict(mark=None)
                choice=self.suggested_move(s,game,ply)
                if not choice:return dict(mark=None)
                before=snapshot('undo',game)
                move=next((m for m in before['legal'] if m['move']==choice),None)
                played=next((m for m in before['legal'] if m['move']==moves[-1]),None)
                if not move or not move.get('to'):return dict(mark=None)
                if played and played.get('piece')==move['piece'] and played.get('to')==move['to']:return dict(mark=None)  # the engine's choice was played
                piece=next((p for p in before['pieces'] if p['id']==move['piece']),None)
                level=sum(1 for p in before['pieces'] if p['q']==move['to'][0] and p['r']==move['to'][1] and p['id']!=move['piece'])
                return dict(mark=dict(piece=move['piece'],to=move['to'],level=level,side=before['side'],origin=[piece['q'],piece['r']] if piece else None,origin_level=piece.get('level',0) if piece else 0))
            elif action=='review_marks':
                if not self.review or self.mode!='analysis':raise ValueError('Open Game review first.')
                ply=payload.get('ply')
                if ply!=s.data['ply']:raise ValueError('The review position changed.')
                row=next((r for r in self.review.rows if r['ply']==ply),None)
                if not row or not row['alternative'] or row['alternative']==row['move']:return dict(mark=None)
                before=snapshot('undo',s.data['game'])
                move=next((m for m in before['legal'] if m['move']==row['alternative']),None)
                if not move or not move.get('to'):return dict(mark=None)
                piece=next((p for p in before['pieces'] if p['id']==move['piece']),None)
                level=sum(1 for p in before['pieces'] if p['q']==move['to'][0] and p['r']==move['to'][1] and p['id']!=move['piece'])
                return dict(mark=dict(piece=move['piece'],to=move['to'],level=level,origin=[piece['q'],piece['r']] if piece else None,origin_level=piece.get('level',0) if piece else 0))
            elif action=='setup_source':
                source=payload.get('source')
                if source not in ('analysis','play'):raise ValueError('Choose Analysis or Play.')
                session=self.analysis if source=='analysis' else self.play
                data=session.data
                return dict(position=data,setup_placed=session.setup_placed)
            elif action=='review_enter':
                if self.mode!='analysis':raise ValueError('Open Analysis to review a game.')
                if self.review is None:
                    self.pause()
                    if self.analysis_ms in (0,86400000):self.analysis_ms=60000  # a review needs a time per move
                    self.continuous_hints=False
                    selected=self.engines.get(self.engines.analysis_engine) or {}
                    key=(s.review_game,selected.get('id'),selected.get('path'))
                    saved=self.saved_reviews.pop(key,None)
                    if saved is None:
                        portable=next((k for k,r in self.saved_reviews.items() if r.game==s.review_game and r.portable_engine and r.matches_engine(selected)),None)
                        if portable is not None:saved=self.saved_reviews.pop(portable)
                    if saved:
                        self.review=saved
                        self.review.saved_hints=self.hints
                    else:self.review=Review(self,snapshot,ROOT)
                    self.hints=False
            elif action=='review_start':
                if not self.review:raise ValueError('Open Game review first.')
                if not self.review.total:raise ValueError('Load a game with moves to review.')
                self.review.start()
            elif action=='review_source':
                if not self.review:raise ValueError('Open Game review first.')
                source=payload.get('source')
                if source not in ('in_game','review'):raise ValueError('Choose an analysis source.')
                if source=='in_game' and not s.analysis_history:raise ValueError('No in-game analysis was recorded.')
                if self.review.status=='running':raise ValueError('Stop review before changing its source.')
                self.review.source=source;self.revision+=1
            elif action=='review_stop':
                if self.review:self.review.stop()
            elif action=='review_exit':
                if self.review:
                    self.leave_review()
                    self.hint_paused=True
            elif action=='review_save':
                if self.mode!='analysis':raise ValueError('Open Analysis first.')
                selected=self.engines.get(self.engines.analysis_engine) or {}
                saved=[r for r in reversed(list(self.saved_reviews.values())) if r.game==s.review_game]
                review=self.review or next((r for r in saved if r.matches_engine(selected)),None) or next(iter(saved),None)
                if review is None:review=Review(self,snapshot,ROOT)
                return save_review(review,s)
            elif action=='export':
                game=s.review_game
                result=s.reported_result if self.mode=='analysis' else None
                if self.mode=='play':
                    loser=s.resigned_side if s.resigned_side is not None else s.timeout_side
                    if loser is not None:result='BlackWins' if loser==0 else 'WhiteWins'
                    elif getattr(s,'draw_agreed',False):result='Draw'
                exported=export_game(game,payload.get('format'),result)
                if s.setup_placed:
                    if payload.get('format')=='pgn':exported['text']='[FoulBroodPlaced "'+s.setup_placed+'"]\n'+exported['text']
                    else:
                        value=json.loads(exported['text']);value['setup_placed']=s.setup_placed;exported['text']=json.dumps(value,indent=2)
                return exported
            elif action=='new':
                control=payload['time'];players=payload['players']
                if control not in TIMES or len(players)!=2 or any(x!='Human' and not self.engines.connected(x) for x in players):
                    raise ValueError('Choose a valid time control and players.')
                for player in players:
                    if player not in ('Human','Computer'):self.engines.check_variant(player,payload['variant'])
                data=snapshot('snapshot',payload['variant'])
                self.leave_review()
                names=self.play.player_names if self.play else [None,None]
                self.pause();self.mode='play';self.play=Session(data,control,players)
                self.play.player_names=[names[i] if players[i]=='Human' else None for i in (0,1)]  # typed names stay with their seats
                self.play.running=True;self.play.start_turn_clock();self.hint_paused=False
            elif action=='reset_play':
                if self.mode!='play':raise ValueError('Open Play first.')
                data=snapshot('snapshot',s.data['game'].split(';')[0])
                self.leave_review()
                names=s.player_names.copy()
                self.pause();self.play=Session(data,s.time_control,s.players.copy());self.play.player_names=names
                self.hint_paused=False  # Show suggestions stays as the user left it
            elif action=='set_player_name':
                # Local: a human player's name, typed on the player bar (before, during or after the game).
                side=payload.get('side');name=' '.join(str(payload.get('name') or '').split())[:40]
                if self.mode!='play' or side not in (0,1):raise ValueError('Open Local first.')
                self.play.player_names[side]=name or None
                if self.play.players[side]!='Human':return self.view()  # the seat becomes Human at New game; the name waits for it
                try:
                    import library
                    library.set_name(self.play.review_game,side,name or 'Human')  # a game already in the Archive is updated too
                except Exception:pass
            elif action=='mode':
                mode=payload['mode']
                if mode not in ('play','analysis'): raise ValueError('Unknown mode.')
                self.leave_review()
                self.step_aside()
                if mode=='analysis' and self.analysis is None:
                    self.analysis=Session(snapshot('snapshot',self.play.data['game']),players=['Human','Human'])
                self.mode=mode
            elif action=='toggle':
                if self.mode!='play': raise ValueError('Analysis has no clock.')
                if s.running: self.pause()
                elif not s.finished:
                    self.invalidate();s.running=True;s.start_turn_clock()
            elif action=='move':
                if self.mode=='play' and (s.review_data is not None or not s.running or s.players[s.data['side']]!='Human'):
                    raise ValueError('Resume play on a human turn to make a move.')
                self.move(payload['move'])
            elif action=='book_enabled':
                self.book_enabled=bool(payload['enabled'])
                if self.job!='computer':self.invalidate()
                self.book_bypass_game=None
            elif action=='calculate_instead':
                if self.job=='computer':raise ValueError('FoulBrood is already calculating its turn.')
                self.invalidate();self.book_bypass_game=s.data['game']
                self.hints=True;self.hint_paused=False
                self.launch_search('hint',self.analysis_ms)
            elif action=='open_analysis':
                if self.mode!='play':raise ValueError('Open a Play position in Analysis.')
                target=payload.get('ply',s.review_data['ply'] if s.review_data is not None else s.data['ply'])
                if type(target) is not int or not 0<=target<=len(s.review_game.split(';')[3:]):raise ValueError('Invalid history move.')
                import copy
                self.discard_analysis_reviews()
                self.step_aside()
                analysis=Session(copy.deepcopy(s.data),players=['Human','Human'])
                analysis.review_game=s.review_game
                analysis.review_cache=copy.deepcopy(s.review_cache)
                analysis.player_names=s.player_names.copy()
                analysis.import_info=s.import_info
                analysis.analysis_history=copy.deepcopy(s.analysis_history)
                loser=s.resigned_side if s.resigned_side is not None else s.timeout_side
                analysis.reported_result=('BlackWins' if loser==0 else 'WhiteWins') if loser is not None else 'Draw' if getattr(s,'draw_agreed',False) else s.reported_result
                self.analysis=analysis;self.mode='analysis'
                self.command(dict(action='navigate',ply=target))
                if s.finished:return self.command(dict(action='review_enter'))
                return self.view()
            elif action=='navigate':
                moves=s.review_game.split(';')[3:];total=len(moves)
                cursor=s.review_data['ply'] if self.mode=='play' and s.review_data is not None else s.data['ply']
                targets={'first':0,'previous':max(0,cursor-1),'next':min(total,cursor+1),'last':total}
                if 'ply' in payload:
                    target=payload['ply']
                    if type(target) is not int or not 0<=target<=total:raise ValueError('Invalid history move.')
                else:
                    if payload.get('direction') not in targets:raise ValueError('Unknown history direction.')
                    target=targets[payload['direction']]
                nearest=min(s.review_cache,key=lambda n:abs(n-target));data=s.review_cache[nearest]
                while data['ply']!=target:
                    data=snapshot('undo',data['game']) if data['ply']>target else snapshot('play',data['game'],moves[data['ply']])
                    s.review_cache[data['ply']]=data
                if self.mode=='play':
                    # The live board, clock and in-flight search remain authoritative.
                    s.review_data=data if target<total else None
                else:
                    self.pause();s.data=data
            elif action=='undo':
                was_running=self.mode=='play' and s.running
                s.review_data=None
                if self.mode=='play' and s.finished:
                    s.data=snapshot('snapshot',s.review_game)
                if s.resigned_side is not None or getattr(s,'draw_agreed',False):
                    self.pause();s.resigned_side=None;s.draw_agreed=False
                    return self.view()
                # Against an engine, a takeback is only granted while the engine has not replied yet
                # (the same rule the bot uses on hivegame.com).
                if self.mode=='play' and s.data['ply'] and not s.finished:
                    mover=1-s.data['side'];humans=[i for i in (0,1) if s.players[i]=='Human']
                    if len(humans)==1 and s.players[mover]!='Human':
                        name=(self.engines.get(s.players[mover]) or {}).get('name') or 'The engine'
                        raise ValueError(f'{name} declined the takeback: it has already replied.')
                if not s.data['ply']: raise ValueError('There are no moves to take back.')
                data=snapshot('undo',s.data['game'])
                if self.mode=='analysis':self.discard_analysis_reviews()
                self.pause();s.data=data;s.timeout_side=None;s.thoughts=[None,None]
                s.analysis_history={ply:r for ply,r in s.analysis_history.items() if ply<data['ply']}
                s.review_game=data['game'];s.review_cache={data['ply']:data}
                if s.past_clocks: s.clock.remaining=s.past_clocks.pop()
                if was_running and not s.finished:
                    s.running=True;s.start_turn_clock()
            elif action=='draw_offer':
                # Offer a draw. Two people at the board: agreed. Against an engine: it accepts when its own latest
                # score is below what a draw is worth to it. Online that is minus the contempt from the rating gap;
                # here there are no ratings, so no contempt: a draw is worth 0 (it accepts when it is worse off).
                side=payload.get('side')
                if self.mode!='play' or side not in (0,1) or s.players[side]!='Human':
                    raise ValueError('Only a human player can offer a draw.')
                if self.expired() or s.finished or s.data['state'] in TERMINAL:
                    raise ValueError('This game has already ended.')
                other=1-side
                if s.players[other]!='Human':
                    name=(self.engines.get(s.players[other]) or {}).get('name') or 'The engine'
                    if s.data['ply']<DRAW_MIN_MOVES:
                        raise ValueError(f'{name} declined the draw: too early (move {s.data["ply"]}, at least {DRAW_MIN_MOVES}).')
                    ev=(s.thoughts[other] or {}).get('evaluation') or {}
                    score=ev.get('score') if ev.get('source')=='foulbrood' else None
                    if score is None:raise ValueError(f'{name} declined the draw: it has no score for this position yet.')
                    if score>=-DRAW_MARGIN:raise ValueError(f'{name} declined the draw: it is not clearly worse.')
                self.pause();s.draw_agreed=True;s.draw_offer_side=side  # who offered: the splash names who accepted
            elif action=='resign':
                side=payload.get('side')
                if self.mode!='play' or side not in (0,1) or s.players[side]!='Human':
                    raise ValueError('Only a human player can resign a game.')
                if self.expired() or s.timeout_side is not None or s.resigned_side is not None or s.data['state'] in TERMINAL:
                    raise ValueError('This game has already ended.')
                self.pause();s.resigned_side=side
            elif action in ('hints','insight_time','continuous_hints','analyze','stop_analysis'):
                if self.position_try and (action in ('stop_analysis','insight_time','analyze') or action in ('hints','continuous_hints') and payload.get('enabled')):self.position_try.stop()  # Stop, a new thinking time or new analysis: Try a move and the engine line stop
                if action=='insight_time' and (self.job=='hint' or (self.insight_worker and self.insight_worker.job=='hint') or (self.review and self.review.status=='running')):
                    raise ValueError('Stop analysis before changing the thinking time.')
                milliseconds=int(payload.get('milliseconds',self.analysis_ms))
                if (self.review or self.engines.analysis_engine!='Computer') and milliseconds==0:milliseconds=60000
                if milliseconds==500:milliseconds=2000
                if milliseconds==-1 and (self.review or (self.mode!='play' and self.time_key()!='live')):raise ValueError('Match timing is available on Local and Online.')
                if milliseconds==86400000 and self.review:raise ValueError('Game review needs a time per move.')
                if milliseconds==-1 and self.mode=='play' and self.play.clock.untimed:raise ValueError('Match timing needs a clock: choose a timed game.')
                if milliseconds not in (-1,0,2000,5000,10000,15000,30000,60000,300000,600000,900000,3600000,86400000):raise ValueError('Invalid analysis duration.')
                if self.review and action=='insight_time':self.review.stop();self.review.status='ready'
                if action=='analyze' and self.job=='computer' and not self.parallel_insight_allowed():raise ValueError('The selected engine is choosing its move.')
                self.stop_insight_worker()
                hint=self.hint
                # Insight controls must never cancel a computer's actual turn.
                if self.job!='computer':self.invalidate()
                self.analysis_ms=milliseconds
                if action=='continuous_hints':
                    self.continuous_hints=bool(payload['enabled'])
                    self.analysis_ms=(0 if self.engines.analysis_engine=='Computer' else 60000) if self.continuous_hints else 2000
                    if self.continuous_hints:self.hints=True
                    self.hint_paused=False
                elif action=='hints':
                    self.hints=bool(payload['enabled']);self.hint_paused=False
                    if not self.hints:self.hint=None
                elif action in ('stop_analysis','insight_time'):
                    self.hint=hint;self.hint_paused=True
                elif action=='analyze':
                    self.book_bypass_game=s.data['game']
                    self.hints=True;self.hint_paused=False
                    if s.data['state'] not in TERMINAL:self.launch_search('hint',self.analysis_ms)
                else:self.hint_paused=False
            elif action=='setup_position':
                if self.mode!='analysis':raise ValueError('Open Analysis to set up a position.')
                root=setup_root(payload)
                data=snapshot('snapshot',root)
                placed=payload.get('last',{}).get('piece') if isinstance(payload.get('last'),dict) and payload['last'].get('kind')=='placed' else None
                validate_setup_placed(data,placed)
                self.discard_analysis_reviews()
                self.step_aside();self.analysis=Session(data,players=['Human','Human']);self.analysis.setup_placed=placed
                self.analysis.import_info='Set-up position. Earlier repetitions are unknown.'
                self.hint_paused=True
            elif action in ('load','review_load'):
                text=payload['text'].strip()
                if not text: raise ValueError('Paste a saved game or enter one move per line.')
                export=read_export(text,payload.get('filename',''))
                info=''
                if export:
                    variant,moves,info=export;data=snapshot('snapshot',variant)
                    for number,move in enumerate(moves,1):
                        try:data=snapshot('play',data['game'],move)
                        except ValueError as exc:raise ValueError(f'Import stopped at move {number} ({move}): {exc}') from exc
                elif ';' in text:
                    try:data=snapshot('snapshot',text)
                    except ValueError as exc:raise ValueError("That isn't a Hive game or move list.") from exc
                else:
                    lines=[x.strip() for x in text.splitlines() if x.strip()]
                    variant=payload.get('variant','Base+MLP')
                    if lines[0].startswith('Base'):variant=lines.pop(0)
                    data=snapshot('snapshot',variant)
                    for number,move in enumerate(lines,1):
                        try:data=snapshot('play',data['game'],move)
                        except ValueError as exc:
                            # Plain words: what could not be read, and where.
                            if number==1:raise ValueError("That isn't a Hive game or move list.") from exc
                            raise ValueError(f'Import stopped at move {number} ({move[:30]}): that move is not possible here.') from exc
                placed=None
                if text.startswith('{'):placed=json.loads(text).get('setup_placed')
                else:
                    marker=re.search(r'^\[FoulBroodPlaced "([^"]+)"\]$',text,re.M);placed=marker[1] if marker else None
                if placed:validate_setup_placed(snapshot('snapshot',';'.join(data['game'].split(';')[:1])),placed)
                saved=read_review(text,data['game']) if action=='review_load' else None
                if saved:
                    if saved['setup_placed']!=placed:raise ValueError('Saved setup information does not match the game.')
                    for entry in saved['in_game_history'].values():
                        board=snapshot('snapshot',entry['game'])
                        if board['game']!=entry['game'] or entry['evaluation']['move'] not in {m['move'] for m in board['legal']}:raise ValueError('Saved in-game analysis contains an unavailable move.')
                    # Resolve and validate the saved cursor/checkpoints before discarding work.
                    cursor=data
                    while cursor['ply']>saved['cursor']:cursor=snapshot('undo',cursor['game'])
                    checkpoint=data
                    while checkpoint['ply']>len(saved['rows']):checkpoint=snapshot('undo',checkpoint['game'])
                    for evaluation,board in [(saved['before'],checkpoint)]:
                        if evaluation and evaluation['move'] and evaluation['move'] not in {m['move'] for m in board['legal']}:raise ValueError('Saved review contains an unavailable move.')
                    if saved['pending_played']:
                        after=snapshot('play',checkpoint['game'],data['game'].split(';')[3+len(saved['rows'])])
                        move=saved['pending_played']['move']
                        if move and move not in {m['move'] for m in after['legal']}:raise ValueError('Saved review contains an unavailable reply.')
                stay_in_review=self.review is not None
                self.discard_analysis_reviews(keep=data['game']!=(self.analysis.review_game if self.analysis else None))
                self.step_aside();self.mode='analysis';self.analysis=Session(data,players=['Human','Human']);self.analysis.import_info=info;self.analysis.reported_result=reported_result(text);self.analysis.player_names=player_names(text);self.analysis.setup_placed=placed
                names=payload.get('names')  # a game set aside and put back (Online borrowing the Analysis board) keeps its players
                if isinstance(names,list) and len(names)==2 and all(n is None or isinstance(n,str) for n in names) and not any(self.analysis.player_names or []):
                    self.analysis.player_names=[(' '.join(n.split())[:40] or None) if isinstance(n,str) else None for n in names]
                if saved:
                    self.analysis.analysis_history=saved['in_game_history']
                    engine=next((e for e in self.engines.entries if e.get('connected') and e.get('review_supported') and engine_matches(saved['engine'],e)),None)
                    self.engines.analysis_engine=engine['id'] if engine else None
                    self.analysis_ms=saved['milliseconds'];self.continuous_hints=False;self.hint_paused=True
                    self.analysis.player_names=saved['players'];self.analysis.reported_result=saved['result']
                    self.analysis.data=cursor;self.analysis.review_cache[cursor['ply']]=cursor
                    # The same game may still be under review in the background (left for another page): keep that
                    # review, with its progress, rather than the shorter copy that was saved earlier.
                    prior=max((r for r in self.saved_reviews.values() if r.game==self.analysis.review_game and len(r.rows)>len(saved['rows'])),key=lambda r:len(r.rows),default=None)
                    if prior:
                        self.saved_reviews={k:r for k,r in self.saved_reviews.items() if r is not prior}
                        if prior.engine.get('id') and self.engines.get(prior.engine['id']):self.engines.analysis_engine=prior.engine['id']
                        self.analysis_ms=prior.milliseconds;self.review=prior;self.hints=False
                    else:
                        self.review=Review(self,snapshot,ROOT);self.review.restore(saved,engine);self.hints=False
                elif stay_in_review:self.command(dict(action='review_enter'))
            else: raise ValueError('Unknown action.')
            return self.view()


def validate_setup_placed(data,piece):
    if piece is None:return
    if not isinstance(piece,str) or '~' not in data['game'].split(';')[0]:raise ValueError('Invalid placed bug.')
    p=next((p for p in data['pieces'] if p['id']==piece),None)
    if not p or p['level']!=0 or any(x['q']==p['q'] and x['r']==p['r'] and x['level']>0 for x in data['pieces']):raise ValueError('A placed bug must be alone on its hex.')


def setup_root(payload):
    import re
    variant=payload.get('variant','Base+MLP')
    if not isinstance(variant,str) or not re.fullmatch(r'Base(?:\+[MLP]{1,3})?',variant):raise ValueError('Choose a supported piece set.')
    side=payload.get('side');turn=payload.get('turn')
    if type(side) is not int or side not in (0,1) or type(turn) is not int or not 1<=turn<=200:raise ValueError('Choose a side and a turn number from 1 to 200.')
    pieces=payload.get('pieces')
    if not isinstance(pieces,list) or len(pieces)>28:raise ValueError('Invalid piece arrangement.')
    def piece_id(value):
        if not isinstance(value,str) or not re.fullmatch(r'[wb][QABGSLMP][123]?',value):raise ValueError('Invalid piece.')
        return value
    def coord(value):
        if type(value) is not int or not -100<=value<=100:raise ValueError('Keep the position within 100 hexes of the center.')
        return value
    encoded=[]
    for p in pieces:
        if not isinstance(p,dict) or type(p.get('level')) is not int or not 0<=p['level']<=6:raise ValueError('Invalid stack.')
        encoded.append(f"{piece_id(p.get('id'))}:{coord(p.get('q'))}:{coord(p.get('r'))}:{p['level']}")
    last=payload.get('last');tail=''
    if last and not (isinstance(last,dict) and last.get('kind')=='placed'):
        if not isinstance(last,dict) or not isinstance(last.get('from'),list) or len(last['from'])!=2:raise ValueError('Choose the previous hex of the last moved piece.')
        tail=f"{piece_id(last.get('piece'))}:{coord(last['from'][0])}:{coord(last['from'][1])}"
    return f"{variant}~{side}~{turn}~{','.join(encoded)}~{tail}"


PREFS_FILE=Path(os.environ.get('FOULBROOD_DATA_DIR',str(Path.home()/'Documents/Codex/FoulBroodData')))/'viewer-prefs.json'
def load_prefs():
    """Viewer settings kept across restarts (the board's address changes each launch, so the browser alone forgets them)."""
    try:
        data=json.loads(PREFS_FILE.read_text(encoding='utf-8'))
        return {k:v for k,v in data.items() if isinstance(k,str) and k.startswith('foulbrood_') and isinstance(v,str)} if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}
def save_prefs(prefs):
    if not isinstance(prefs,dict) or len(prefs)>500:raise ValueError('Settings are not valid.')
    clean={k:v for k,v in prefs.items() if isinstance(k,str) and k.startswith('foulbrood_') and len(k)<=100 and isinstance(v,str)}
    body=json.dumps(clean,sort_keys=True)
    if len(body)>300000:raise ValueError('Settings are too large.')
    PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
    tmp=PREFS_FILE.with_suffix('.tmp');tmp.write_text(body, encoding='utf-8');os.replace(tmp,PREFS_FILE)
    return dict(ok=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--port',type=int,default=0);ap.add_argument('--state-file',required=True)
    args=ap.parse_args();app=App();token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send(self,code,body,content='application/json'):
            self.send_response(code);self.send_header('Content-Type',content);self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':
                self.send(403,b'{}');return
            path=urlparse(self.path).path
            if path=='/':
                html=(ROOT/'ui/index.html').read_text(encoding='utf-8').replace('__TOKEN__',token).replace('__PREFS__',json.dumps(load_prefs()).replace('<','\\u003c'))
                self.send(200,html.encode(),'text/html; charset=utf-8')
            elif path=='/api/state':self.send(200,json.dumps(app.view()).encode())
            elif path=='/health':self.send(200,json.dumps(dict(app='foulbrood-local-board',bundle_path=str(ROOT),build_id=os.environ.get('FOULBROOD_BUILD_ID','development'))).encode())
            elif path in ('/ArchivoBlack-Regular.ttf','/Archivo.ttf'):self.send(200,(ROOT/'ui'/path[1:]).read_bytes(),'font/ttf')  # bundled fonts (SIL OFL)
            elif path=='/foulbrood-hive.png':self.send(200,(ROOT/'ui/foulbrood-hive.png').read_bytes(),'image/png')
            elif path in ('/app.js','/pieces.js','/review.js','/engines.js','/hivebot.js','/position_try.js','/style.css'):
                self.send(200,(ROOT/'ui'/path[1:]).read_bytes(),'text/javascript' if path.endswith('js') else 'text/css')
            else:self.send(404,b'{}')
        def do_POST(self):
            origin=f'http://127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host')!=origin[7:] or self.headers.get('Origin')!=origin or self.headers.get('X-Board-Token')!=token:
                self.send(403,b'{"error":"Open this board locally to use it."}');return
            try:
                if self.path!='/api/action':raise ValueError('Unknown endpoint.')
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=MAX_REVIEW_BYTES+200000:raise ValueError('Position text is too large.')
                payload=json.loads(self.rfile.read(size))
                if payload.get('action') in ('load','load_link','review_load','open_analysis','setup_position'):app.tv_game=None  # another game on the board: no longer the watched one's clock
                if str(payload.get('action','')).startswith('hivebot_'):
                    with app.lock:library=app.engines
                    if payload.get('action')=='hivebot_reload':
                        # Pick up an updated hivebot.py without restarting the board.
                        hivebot.BOT.stop();importlib.reload(hivebot);payload={'action':'hivebot_status'}
                    self.send(200,json.dumps(hivebot.hivebot_action(payload,library)).encode());return
                if str(payload.get('action','')).startswith('library_'):
                    # Game history (History tab): its own small store, no board state involved.
                    import library
                    self.send(200,json.dumps(library.library_action(payload)).encode());return
                if payload.get('action')=='prefs_save':
                    self.send(200,json.dumps(save_prefs(payload.get('prefs'))).encode());return
                if payload.get('action')=='update_check':
                    import updates  # the About box's Check for updates: asks GitHub for the latest release
                    self.send(200,json.dumps(updates.check(ROOT)).encode());return
                if payload.get('action')=='diagnostics':
                    # For bug reports: version, system and the end of the board's log. No passwords or games.
                    import platform
                    log=PREFS_FILE.parent/'server.log'
                    try:tail=log.read_text(errors='replace').splitlines()[-60:]
                    except OSError:tail=[]
                    text='\n'.join(['FoulBrood '+os.environ.get('FOULBROOD_BUILD_ID','development'),
                                    platform.platform()+' · Python '+platform.python_version(),
                                    'Engines: '+', '.join(str(e.get('name','?'))+('' if e.get('connected') else ' (off)') for e in getattr(app.engines,'entries',[]) if isinstance(e,dict)),
                                    '--- log (last lines) ---',*tail])
                    self.send(200,json.dumps(dict(text=re.sub(r'(?i)(password[^\n]{0,3}[=:]\s*)\S+',r'\1***',text))).encode());return
                if payload.get('action')=='engine_resources':
                    # What an engine may use and is using now (Engine page): read-only, no board state.
                    import engine_resources
                    with app.lock:entry=app.engines.get(payload.get('id'))
                    self.send(200,json.dumps(engine_resources.view(entry)).encode());return
                if payload.get('action')=='engine_discover':
                    self.send(200,json.dumps(discover_engines()).encode());return
                if payload.get('action')=='engine_browse':
                    from platform_support import choose_engine  # the Mac or Windows file chooser; None when cancelled
                    self.send(200,json.dumps(dict(path=choose_engine())).encode());return
                if payload.get('action')=='engine_toggle' and payload.get('connected') and payload.get('id')!='Computer':
                    with app.lock:entry=app.engines.get(payload.get('id'))
                    if not entry:raise ValueError('Engine not found.')
                    payload['checked_entry']=inspect_engine(entry['path'])
                if payload.get('action')=='engine_add':
                    payload={'action':'engine_add','entry':inspect_engine(payload.get('path',''))}
                if payload.get('action')=='tv_list':
                    import hivetv  # the Online page's Live games panel: hivegame.com's public feed, read-only
                    hivetv.FEED.touch();self.send(200,json.dumps(hivetv.FEED.view()).encode());return
                if payload.get('action')=='tv_load':
                    import hivetv
                    from hivegame import pgn_from_data
                    with app.lock:warning=app.review_clear_warning(dict(payload,action='load'))
                    if warning and payload.get('confirm_review_clear') is not True:
                        self.send(200,json.dumps(dict(review_confirmation=warning)).encode());return
                    gid=str(payload.get('id',''))
                    app.tv_game=gid  # the watched game: Match timing follows its clock
                    payload={'action':'load','text':pgn_from_data(hivetv.FEED.game(gid),gid),'filename':'hivegame.pgn','confirm_review_clear':payload.get('confirm_review_clear')}
                if payload.get('action')=='load_link':
                    with app.lock:warning=app.review_clear_warning(dict(payload,action='load'))
                    if warning and payload.get('confirm_review_clear') is not True:
                        self.send(200,json.dumps(dict(review_confirmation=warning)).encode());return
                    # A game the bot is playing: from the bot's own move list, at once; otherwise from hivegame.com.
                    text=hivebot.BOT.board_pgn(payload.get('url')) or fetch_game(payload.get('url'))
                    payload={'action':'load','text':text,'filename':'hivegame.pgn','confirm_review_clear':payload.get('confirm_review_clear')}
                if payload.get('action')=='notation':
                    with app.lock:game=app.session.review_game
                    result=dict(game=game,rows=notation(game))
                elif payload.get('action')=='notation_move':
                    result=notation_move(payload['game'],payload['move'])
                elif payload.get('action') in ('app_quit','app_restart'):
                    # Quit or restart FoulBrood itself. Asks first while HotFrass is online or a game is being played.
                    busy=[]
                    bot=hivebot.BOT.view()
                    if bot.get('running'):busy.append('HotFrass is online'+(' and playing a game' if bot.get('current') else '')+'; it will go offline')
                    with app.lock:
                        if app.mode=='play' and app.play.running and not getattr(app.play,'finished',False):busy.append('the game on the Local page is running')
                    if busy and payload.get('confirm') is not True:
                        result=dict(confirm=' and '.join(busy).capitalize()+'.')
                    else:
                        result=dict(ok=True,kind=payload['action'])
                        threading.Thread(target=power,args=(payload['action'],),daemon=True).start()
                else:result=app.command(payload)
                self.send(200,json.dumps(result).encode())
            except Exception as exc:self.send(400,json.dumps(dict(error=str(exc))).encode())
    try:server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError:
        if not args.port:raise
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)  # a restart whose old address is still taken comes back on a new one
    def power(kind):
        """Stop the bot, the engines and this server; for a restart, start it again on the same address."""
        time.sleep(.3)  # let the answer reach the page first
        try:
            hivebot.BOT.stop()
        except Exception:pass
        try:
            with app.lock:app.shutdown_engines()
        except Exception:pass
        if kind=='app_restart':
            # Start again the way the launcher does (UTF-8 mode included: without it Windows reads files as cp1252).
            argv=[sys.executable,'-X','utf8','-E','-s','-B',str(Path(__file__).resolve()),'--state-file',str(args.state_file),'--port',str(server.server_port)]
            try:server.socket.close()
            except Exception:pass
            if os.name=='nt':
                # os.execv on Windows does not quote arguments: a path with a space ("C:\Users\Jo Smith\...") breaks it.
                # Start the new board as its own process (keeping this one's log) and leave.
                out=sys.stdout if getattr(sys.stdout,'fileno',None) else subprocess.DEVNULL
                try:out.fileno()
                except Exception:out=subprocess.DEVNULL
                subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
                os._exit(0)
            os.execv(sys.executable,argv)
        try:Path(args.state_file).unlink()
        except OSError:pass
        os._exit(0)
    Path(args.state_file).write_text(json.dumps(dict(url=f'http://127.0.0.1:{server.server_port}',pid=os.getpid())), encoding='utf-8')
    def tick():
        while True:
            time.sleep(.1)
            try:app.tick()
            except Exception as exc:
                with app.lock: app.error=str(exc);app.pause()
    threading.Thread(target=tick,daemon=True).start()
    import signal
    # Quit from the Dock (the launcher sends SIGTERM): the same clean stop as the Quit button.
    signal.signal(signal.SIGTERM,lambda *_:threading.Thread(target=power,args=('app_quit',),daemon=True).start())
    server.serve_forever()


if __name__=='__main__':main()
