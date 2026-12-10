"""A fresh install opens well: FoulBrood Engine (with its book) is selected and Local is Human vs it, on Match timing."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class FreshInstallTests(unittest.TestCase):
    def test_book_engine_is_selected_and_plays_black(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(FOULBROOD_DATA_DIR=d, FOULBROOD_ENGINES_FILE=str(Path(d)/'engines.json'), FOULBROOD_ENGINE_CACHE=str(Path(d)/'cache'))
            with mock.patch.dict(os.environ, env):
                import importlib, external_engines, hivebot, server
                importlib.reload(hivebot)
                for path in hivebot.BUILT_IN:
                    path.parent.mkdir(parents=True, exist_ok=True); path.write_text('engine')
                def inspect(path):
                    name = 'FoulBrood Engine'
                    return dict(id='uhp:'+Path(path).parent.name, name=name, path=str(path), capabilities=['Mosquito', 'Ladybug', 'Pillbug'],
                                setup_supported=True, finish_supported=False, score_adapter=None)
                library = external_engines.EngineLibrary()
                with mock.patch.object(external_engines, 'inspect_engine', side_effect=inspect), mock.patch.object(hivebot, '_install_bundled_engines'):
                    hivebot._built_in_checked = False
                    hivebot.install_built_in(library)
                self.assertEqual(library.analysis_engine, 'uhp:ThoraxRex')
                self.assertEqual([e['name'] for e in library.entries if 'ThoraxRex' in e['path']], ['FoulBrood Engine'], 'one built-in engine')
                app = server.App(engines=library)
                self.assertEqual(app.play.players, ['Human', 'uhp:ThoraxRex'])
                self.assertEqual(app.play.time_control, '1+2')
                self.assertEqual(app.analysis_ms, -1)  # Match timing

                # Next launch: the choices from last time come back, if they still make sense.
                prefs = Path(d)/'viewer-prefs.json'
                prefs.write_text(__import__('json').dumps({
                    'foulbrood_local_setup': '{"players":["uhp:ThoraxRex","Human"],"time":"10+10","variant":"Base"}',
                    'foulbrood_thinking_times': '{"play":15000,"analysis":60000}'}))
                with mock.patch.object(server, 'PREFS_FILE', prefs):
                    app.restore_setup()
                    self.assertEqual(app.play.players, ['uhp:ThoraxRex', 'Human'])
                    self.assertEqual(app.play.time_control, '10+10')
                    self.assertEqual(app.play.data['game'].split(';')[0], 'Base')
                    self.assertEqual(app.analysis_times, {'play': 15000, 'analysis': 60000, 'live': -1})
                    prefs.write_text('{"foulbrood_local_setup":"{\\"players\\":[\\"Human\\",\\"uhp:gone\\"],\\"time\\":\\"9+9\\"}"}')
                    app.restore_setup()  # a removed engine and an unknown time are ignored
                    self.assertEqual(app.play.players, ['uhp:ThoraxRex', 'Human'])
                    self.assertEqual(app.play.time_control, '10+10')


if __name__ == '__main__':
    unittest.main()
