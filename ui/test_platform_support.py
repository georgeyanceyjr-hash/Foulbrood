import unittest,pathlib
from unittest.mock import patch
import platform_support

class Result:
    def __init__(self,code=0,out='',err=''):self.returncode,self.stdout,self.stderr=code,out,err

class ChooseEngineTests(unittest.TestCase):
    """The Engine page's Browse button: the Mac or Windows file chooser, cancel gives no path."""
    def test_mac_choice_and_cancel(self):
        with patch('platform_support.os.name','posix'),patch('platform_support.subprocess.run') as run:
            run.return_value=Result(0,'/Users/x/Engines/nokamute\n')
            self.assertEqual(platform_support.choose_engine(),'/Users/x/Engines/nokamute')
            self.assertEqual(run.call_args[0][0][0],'/usr/bin/osascript')
            run.return_value=Result(1,err='execution error: User canceled. (-128)')
            self.assertIsNone(platform_support.choose_engine())
            run.return_value=Result(1,err='something else')
            with self.assertRaises(ValueError):platform_support.choose_engine()
    def test_windows_uses_the_windows_dialog(self):
        with patch('platform_support.os.name','nt'),patch('platform_support.Path',pathlib.PurePosixPath),patch('platform_support.process_options',return_value={}),patch('platform_support.subprocess.run') as run:
            run.return_value=Result(0,'C:\\Engines\\nokamute.exe')
            self.assertEqual(platform_support.choose_engine(),'C:\\Engines\\nokamute.exe')
            command=run.call_args[0][0]
            self.assertTrue(command[0].lower().endswith('powershell.exe'));self.assertIn('-EncodedCommand',command)
            run.return_value=Result(0,'')
            self.assertIsNone(platform_support.choose_engine(),'closing the dialog gives no path')

if __name__=='__main__':unittest.main()
