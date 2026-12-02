import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import hivebot

class Library:
    def __init__(self,entries):self.entries=entries;self.saved=0
    def save(self):self.saved+=1

def engine_folder(root,name,text):
    folder=Path(root)/name;folder.mkdir(parents=True,exist_ok=True)
    (folder/('thoraxrex'+hivebot.EXE)).write_text('#!/bin/sh\n'+text);(folder/'thoraxrex-net.txt').write_text(text)
    return folder

class BuiltInUpdateTests(unittest.TestCase):
    """A new app version ships a different FoulBrood engine: asked once; OK swaps it in (old one kept), Cancel is remembered."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.engines=root/'data/Engines';self.shipped=root/'app/engines'/hivebot._platform_tag()
        self.patches=[patch.object(hivebot,'ENGINES_DIR',self.engines),patch.object(hivebot,'BUNDLED_ENGINES',root/'app/engines'),
                      patch.object(hivebot,'UPDATE_FILE',root/'data/engine-update.json'),
                      patch.object(hivebot,'BUILT_IN',[self.engines/'ThoraxRex'/('thoraxrex'+hivebot.EXE),self.engines/'ThoraxRex-NoBook'/('thoraxrex'+hivebot.EXE)])]
        for p in self.patches:p.start()
        for name in ('ThoraxRex','ThoraxRex-NoBook'):engine_folder(self.engines,name,'old')
        self.library=Library([dict(id='uhp:book',name='FoulBrood Engine Book',path=str(hivebot.BUILT_IN[0]),connected=True),
                              dict(id='uhp:plain',name='FoulBrood Engine',path=str(hivebot.BUILT_IN[1]),connected=True)])
    def tearDown(self):
        for p in self.patches:p.stop()
        hivebot._built_in_update=None;self.tmp.cleanup()
    def ship(self,text):
        for name in ('ThoraxRex','ThoraxRex-NoBook'):engine_folder(self.shipped,name,text)
    def test_same_engine_does_not_ask(self):
        self.ship('old');hivebot._check_built_in_update();self.assertFalse(hivebot.built_in_update_pending())
    def test_nothing_shipped_does_not_ask(self):
        hivebot._check_built_in_update();self.assertFalse(hivebot.built_in_update_pending())
    def test_ok_swaps_in_the_new_engine_and_keeps_the_old_one(self):
        self.ship('new');hivebot._check_built_in_update();self.assertTrue(hivebot.built_in_update_pending())
        with patch('external_engines.inspect_engine',return_value=dict(name='FoulBrood Engine v1.1',capabilities=['Mosquito','Ladybug','Pillbug'])):
            backup=Path(hivebot.accept_built_in_update(self.library))
        for name in ('ThoraxRex','ThoraxRex-NoBook'):
            self.assertEqual((self.engines/name/'thoraxrex-net.txt').read_text(),'new')
            self.assertEqual((backup/name/'thoraxrex-net.txt').read_text(),'old','the previous engine is kept')
            self.assertFalse((self.engines/(name+'.new')).exists())
        self.assertEqual([e['name'] for e in self.library.entries],['FoulBrood Engine v1.1 Book','FoulBrood Engine v1.1'])
        self.assertEqual([e['id'] for e in self.library.entries],['uhp:book','uhp:plain'],'same entries, same settings')
        self.assertFalse(hivebot.built_in_update_pending());hivebot._check_built_in_update();self.assertFalse(hivebot.built_in_update_pending())
    def test_cancel_is_remembered_until_a_newer_engine_ships(self):
        self.ship('new');hivebot._check_built_in_update();hivebot.decline_built_in_update()
        self.assertEqual((self.engines/'ThoraxRex'/'thoraxrex-net.txt').read_text(),'old','Cancel keeps the installed engine')
        hivebot._check_built_in_update();self.assertFalse(hivebot.built_in_update_pending(),'not asked again')
        self.ship('newer');hivebot._check_built_in_update();self.assertTrue(hivebot.built_in_update_pending(),'a newer engine asks again')
    def test_busy_engine_puts_the_old_one_back(self):
        self.ship('new');hivebot._check_built_in_update()
        real=os.replace;calls=[]
        def flaky(a,b):
            calls.append((a,b))
            if str(a).endswith('.new'):raise OSError('in use')
            return real(a,b)
        with patch('hivebot.os.replace',side_effect=flaky):
            with self.assertRaisesRegex(ValueError,'busy'):hivebot.accept_built_in_update(self.library)
        self.assertEqual((self.engines/'ThoraxRex'/'thoraxrex-net.txt').read_text(),'old','the old engine is back in place')

if __name__=='__main__':unittest.main()
