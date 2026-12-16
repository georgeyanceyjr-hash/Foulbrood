"""Small OS boundary for the local viewer and its subprocesses."""
import base64
import os
from pathlib import Path
import subprocess


def hide_console_windows():
    """Windows: no helper program FoulBrood starts (board_view, engines, the bot client, PowerShell) opens a console
    window. Without this every short-lived helper flashes a window (Watch updates the board constantly). Covers
    subprocess.run and Popen alike, here and in modules imported later. No effect elsewhere."""
    if os.name != 'nt' or getattr(subprocess.Popen, '_foulbrood_no_window', False):
        return
    base = subprocess.Popen

    class NoWindowPopen(base):
        _foulbrood_no_window = True

        def __init__(self, *args, **kwargs):
            kwargs['creationflags'] = (kwargs.get('creationflags') or 0) | subprocess.CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)

    subprocess.Popen = NoWindowPopen


hide_console_windows()


def trust_shipped_certificates():
    """Secure connections (GitHub, hivegame.com) also trust the CA list shipped in ui/vendor/certifi. Python's own
    defaults miss roots on a fresh Windows install (Windows fetches missing roots on demand, Python cannot) and
    read nothing on a Mac, where certificates live in the Keychain. With SSL_CERT_FILE set, every default SSL
    context loads this list, and on Windows the system store as well. A value already set is left alone."""
    bundle = Path(__file__).resolve().parent / 'vendor' / 'certifi' / 'cacert.pem'
    if bundle.is_file() and not os.environ.get('SSL_CERT_FILE'):
        os.environ['SSL_CERT_FILE'] = str(bundle)


trust_shipped_certificates()


def executable(root, name):
    return str(Path(root)/'target'/'release'/(name + ('.exe' if os.name == 'nt' else '')))


def process_options():
    return {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}


def choose_engine():
    if os.name == 'nt':
        script = """[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$picker = New-Object System.Windows.Forms.OpenFileDialog
$picker.Title = 'Choose a UHP engine program'
$picker.Filter = 'Engine programs (*.exe)|*.exe'
try { if ($picker.ShowDialog() -eq 'OK') { [Console]::Write($picker.FileName) } }
finally { $picker.Dispose() }
"""
        encoded = base64.b64encode(script.encode('utf-16le')).decode('ascii')
        powershell = Path(os.environ.get('SystemRoot', r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
        command = [str(powershell), '-NoProfile', '-STA', '-EncodedCommand', encoded]
    else:
        command = ['/usr/bin/osascript', '-e', 'POSIX path of (choose file with prompt "Choose a UHP engine program")']
    result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=120, **process_options())
    if result.returncode:
        if os.name != 'nt' and '(-128)' in result.stderr:
            return None
        raise ValueError('Could not open the file chooser. Paste the engine path instead.')
    return result.stdout.strip() or None
