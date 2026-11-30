"""Keep the computer from going to sleep while the bot is playing a game (a sleeping computer loses on time).
Mac: a `caffeinate` process (idle sleep, and system sleep on mains power). Windows: SetThreadExecutionState,
held by one thread. Anything that fails just does nothing."""
import os
import subprocess
import sys
import threading

_lock = threading.Lock()
_proc = None          # Mac: the caffeinate process while awake
_win = None           # Windows: the thread holding the request, and its stop flag


def _windows_hold(stop):
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    k = ctypes.windll.kernel32
    k.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    stop.wait()
    k.SetThreadExecutionState(ES_CONTINUOUS)


def keep_awake(on):
    """True while a game is being played; False when none is."""
    global _proc, _win
    with _lock:
        try:
            if sys.platform == 'darwin':
                if on and (_proc is None or _proc.poll() is not None):
                    _proc = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-s', '-w', str(os.getpid())], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                elif not on and _proc is not None:
                    _proc.terminate(); _proc = None
            elif sys.platform == 'win32':
                if on and _win is None:
                    stop = threading.Event()
                    _win = (threading.Thread(target=_windows_hold, args=(stop,), daemon=True), stop)
                    _win[0].start()
                elif not on and _win is not None:
                    _win[1].set(); _win = None
        except Exception:
            pass
    return on
