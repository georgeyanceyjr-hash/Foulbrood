"""Try a move and Engine line on the Position page: graded like Game review, with the selected time; Stop ends them."""
import os
import tempfile
import time
import unittest
from unittest.mock import patch
from server import App
from position_try import PositionTry


def fake(self, data, generation):
    self.check(generation)
    fake.ms.append(self.milliseconds)
    return dict(score=10, side=data['side'], depth=4, move=data['legal'][0]['move'] if data['legal'] else None, terminal=False)


class PositionTryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.env = patch.dict(os.environ, {"FOULBROOD_ENGINES_FILE": self.temp.name+"/engines.json"}); self.env.start()
        self.app = App(); self.app.command(dict(action='load', text='Base\nwS1\nbS1 wS1-\nwQ /wS1'))
        if not self.app.engines.get(self.app.engines.analysis_engine): self.skipTest('no engine entry to select')
        fake.ms = []

    def tearDown(self):
        if self.app.position_try: self.app.position_try.stop()
        self.app.invalidate(); self.env.stop(); self.temp.cleanup()

    def wait(self):
        for _ in range(200):
            if not self.app.position_try.busy: return
            time.sleep(.01)

    def test_try_and_line_use_selected_time_and_match_review_fields(self):
        self.app.command(dict(action='insight_time', milliseconds=5000))
        v = self.app.view(); move = v['legal'][1]['move']
        with patch.object(PositionTry, 'evaluate', fake):
            self.app.command(dict(action='position_side', kind='try', move=move)); self.wait()
            tried = self.app.view()['position_try']['extras'][0]
            self.assertEqual((tried['kind'], tried['move'], tried['status']), ('try', move, 'ready'))
            for k in ('score', 'depth', 'pieces', 'best_move', 'best_score', 'best_depth', 'side'): self.assertIn(k, tried)
            calls = len(fake.ms)
            self.app.command(dict(action='position_side', kind='try', move=v['legal'][2]['move'])); self.wait()
            self.assertEqual(len(fake.ms) - calls, 1, 'the preferred move is searched once per position')
            self.app.command(dict(action='position_side', kind='line', length=4)); self.wait()
        self.assertEqual(set(fake.ms), {5000})
        line = [e for e in self.app.view()['position_try']['extras'] if e['kind'] == 'line'][0]
        self.assertEqual(line['status'], 'ready'); self.assertGreaterEqual(len(line['moves']), 2)
        self.app.command(dict(action='position_try_forget', move=move))
        self.assertNotIn(move, [e.get('move') for e in self.app.view()['position_try']['extras']])

    def test_stop_ends_the_search(self):
        def slow(self, data, generation):
            for _ in range(300):
                self.check(generation); time.sleep(.01)
            return fake(self, data, generation)
        with patch.object(PositionTry, 'evaluate', slow):
            self.app.command(dict(action='position_side', kind='line'))
            time.sleep(.1); self.app.command(dict(action='stop_analysis')); self.wait()
        self.assertFalse(self.app.position_try.busy)
        self.assertEqual(self.app.view()['position_try']['extras'], [])


if __name__ == '__main__':
    unittest.main()
