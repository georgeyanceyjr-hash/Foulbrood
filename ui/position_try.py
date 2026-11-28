"""Try a move and Engine line on the Analysis Position page, working the same way as in Game review.

From the position on the board: the engine's preferred move is found first (and the position after it is searched,
so its score is on the same footing as a tried move's), then each move tried on the board is graded against it, and
the engine line runs on from the preferred move. Every search uses the selected thinking time; Stop ends them all."""
import threading
import time

from game_review import Review, white_score, TERMINAL


class PositionTry(Review):
    def __init__(self, app, snapshot, root):  # Review.__init__ needs a game to review; this needs only the engine
        self.app = app; self.snapshot = snapshot; self.root = root
        self.engine = {}; self.generation = 0; self.process = None; self.phase_started = None
        self.remaining_units = 0; self.milliseconds = 2000; self.stage = ''; self.status = 'ready'
        self.extras = {}; self.best = {}; self.busy = False; self.seq = 0; self.single_queue = []

    def setting(self):
        """The engine and thinking time chosen now (the Position page's own)."""
        self.engine = dict(self.app.engines.get(self.app.engines.analysis_engine) or {})
        ms = self.app.analysis_ms
        self.milliseconds = ms if isinstance(ms, int) and ms > 0 and ms != 86400000 else 2000
        return (self.engine.get('id'), self.milliseconds)

    def side(self, kind, game, move=None, length=4):
        if self.busy: raise ValueError('Still working on the last request.')
        if not self.app.engines.get(self.app.engines.analysis_engine): raise ValueError('Choose an engine first.')
        setting = self.setting()
        data = self.snapshot('snapshot', game)
        if data['state'] in TERMINAL: raise ValueError('This game is over.')
        if kind == 'try' and move not in {m['move'] for m in data['legal']}: raise ValueError('That move is not available here.')
        count = max(2, min(int(length or 4), 16))
        key = (kind, game, move) if kind == 'try' else (kind, game)
        known = self.best.get((game,) + setting)
        each = self.milliseconds / 1000 + .4
        expected = (0 if known else 2 * each) + (each if kind == 'try' else (count - 1) * each)
        self.seq += 1
        self.extras[key] = dict(kind=kind, game=game, status='running', move=move, expected=round(expected), seq=self.seq, side=data['side'])
        self.busy = True; generation = self.generation

        def work():
            try:
                best = self.preferred(data, setting, generation)
                if kind == 'try':
                    position = self.snapshot('play', game, move)
                    with self.app.lock: self.extras[key].update(pieces=position['pieces'], last_move=position.get('last_move'))
                    if best and move == best['move']: score, depth = best['score'], best['depth']
                    else:
                        found = self.evaluate(position, generation); score, depth = white_score(found), found['depth']
                    result = dict(score=score, depth=depth, pieces=position['pieces'], last_move=position.get('last_move'))
                else:
                    if not best or not best['move']: raise ValueError('The engine found no move here.')
                    moves, steps, scores, position, following = [], [], [], data, best['move']
                    for k in range(count):
                        position = self.snapshot('play', position['game'], following)
                        moves.append(following); steps.append(dict(pieces=position['pieces'], last_move=position.get('last_move')))
                        if position['state'] in TERMINAL:
                            scores.append(0 if position['state'] == 'Draw' else 100000 if position['state'] == 'WhiteWins' else -100000); break
                        if k == 0 and best.get('reply'):
                            scores.append(best['score']); following = best['reply']; continue
                        found = self.evaluate(position, generation)
                        scores.append(white_score(found) if found.get('move') else (scores[-1] if scores else None))
                        if k == count - 1 or not found.get('move'): break
                        following = found['move']
                    result = dict(moves=moves, steps=steps, scores=scores)
                with self.app.lock: self.extras[key].update(result, status='ready', best_move=best and best['move'], best_score=best and best['score'], best_depth=best and best['depth'])
            except InterruptedError:
                with self.app.lock: self.extras.pop(key, None)
            except Exception as exc:
                with self.app.lock:
                    if generation != self.generation: self.extras.pop(key, None)  # stopped: not an error
                    else: self.extras[key].update(status='error', error=str(exc))
            finally:
                with self.app.lock:
                    self.busy = False; self.phase_started = None
                    try: self.app.revision += 1
                    except Exception: pass
        threading.Thread(target=work, daemon=True).start()

    def preferred(self, data, setting, generation):
        """The engine's preferred move here, and the score after it (searched once per position, engine and time)."""
        cache = (data['game'],) + setting
        if cache in self.best: return self.best[cache]
        before = self.evaluate(data, generation)
        if not before.get('move'): return None
        after = self.evaluate(self.snapshot('play', data['game'], before['move']), generation)
        best = dict(move=before['move'], score=white_score(after), depth=after['depth'], reply=after.get('move'), side=data['side'])
        with self.app.lock:
            self.check(generation); self.best[cache] = best
        return best

    def stop(self):
        self.generation += 1
        if self.process and self.process.poll() is None: self.process.terminate()
        self.process = None; self.phase_started = None

    def forget(self, game, move):
        self.extras.pop(('try', game, move), None)

    def view(self, game):
        here = [e for k, e in self.extras.items() if k[1] == game]
        return dict(extras=[{k: v for k, v in e.items() if k != 'game'} for e in sorted(here, key=lambda e: e['seq'])], busy=self.busy)
