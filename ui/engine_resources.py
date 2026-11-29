"""What an engine may use (its thread and memory options) and what it is using right now on this computer.
Shown on the Engine page so a slow engine can be explained: few cores, a capped thread setting, low memory."""
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

_OPTIONS = {}  # (path, mtime) -> list of resource options, read once per engine build
_LOCK = threading.Lock()
RESOURCE = re.compile(r'thread|hash|memory|cache|table|ttsize|mb$', re.I)


def machine():
    """Cores and memory of this computer."""
    out = dict(cores=os.cpu_count() or 1, performance_cores=None, memory_gb=None, system=sys.platform)
    try:
        if sys.platform == 'darwin':
            def sysctl(name):
                r = subprocess.run(['/usr/sbin/sysctl', '-n', name], capture_output=True, text=True, timeout=2)
                return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None
            out['performance_cores'] = sysctl('hw.perflevel0.physicalcpu')
            mem = sysctl('hw.memsize')
            out['memory_gb'] = round(mem / 2**30) if mem else None
        elif sys.platform.startswith('win'):
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [('l', ctypes.c_ulong), ('load', ctypes.c_ulong), ('total', ctypes.c_ulonglong),
                            ('avail', ctypes.c_ulonglong), ('tp', ctypes.c_ulonglong), ('ap', ctypes.c_ulonglong),
                            ('tv', ctypes.c_ulonglong), ('av', ctypes.c_ulonglong), ('ae', ctypes.c_ulonglong)]
            m = MS(); m.l = ctypes.sizeof(MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                out['memory_gb'] = round(m.total / 2**30)
        else:
            pages, size = os.sysconf('SC_PHYS_PAGES'), os.sysconf('SC_PAGE_SIZE')
            out['memory_gb'] = round(pages * size / 2**30)
    except Exception:
        pass
    return out


def options(path):
    """The engine's own thread and memory options (UHP `options`): name, value, default, min, max."""
    try:
        key = (path, Path(path).stat().st_mtime)
    except OSError:
        return []
    with _LOCK:
        if key in _OPTIONS:
            return _OPTIONS[key]
    found = []
    try:
        from external_engines import UHP
        engine = UHP(path)
        try:
            engine.reply()
            for line in engine.command('options', 6):
                parts = line.split(';')
                if len(parts) < 3 or not RESOURCE.search(parts[0]):
                    continue
                item = dict(name=parts[0][:40], type=parts[1][:10], value=parts[2][:20])
                for k, i in (('default', 3), ('min', 4), ('max', 5)):
                    if len(parts) > i:
                        item[k] = parts[i][:20]
                found.append(item)
        finally:
            engine.close()
    except Exception:
        found = []
    with _LOCK:
        _OPTIONS[key] = found
    return found


def viewer_settings(entry):
    """Options the viewer itself sets when it runs this engine (see external_engines.configure_reporting)."""
    from external_engines import score_adapter
    adapter = entry.get('score_adapter') if 'score_adapter' in entry else score_adapter(entry.get('name') or '')
    if adapter == 'nokamute':
        return [dict(name='NumThreads', value='1')]
    if adapter == 'mzinga':
        return [dict(name='MaxHelperThreads', value='None')]
    return []


def running(path):
    """Copies of this engine running now: CPU (100% = one core), memory, threads."""
    rows = []
    try:
        if sys.platform.startswith('win'):
            script = ("Get-Process | Where-Object { $_.Path -eq '%s' } | ForEach-Object { "
                      "'{0};{1};{2}' -f $_.Id, [math]::Round($_.WorkingSet64/1MB), $_.Threads.Count }") % path.replace("'", "''")
            r = subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True, text=True, timeout=6)
            for line in r.stdout.split():
                pid, mem, th = (line.split(';') + ['', '', ''])[:3]
                if pid.isdigit():
                    rows.append(dict(pid=int(pid), cpu=None, memory_mb=int(mem) if mem.isdigit() else None,
                                     threads=int(th) if th.isdigit() else None))
            return rows
        r = subprocess.run(['ps', '-axo', 'pid=,%cpu=,rss=,command='], capture_output=True, text=True, timeout=3)
        for line in r.stdout.splitlines():
            parts = line.split(None, 3)
            if len(parts) < 4 or not (parts[3] == path or parts[3].startswith(path + ' ')):
                continue
            pid = int(parts[0]); threads = None
            if sys.platform == 'darwin':
                t = subprocess.run(['ps', '-M', '-p', str(pid)], capture_output=True, text=True, timeout=3)
                threads = max(0, len(t.stdout.strip().splitlines()) - 1) or None
            else:
                try:
                    threads = int(next(l.split()[1] for l in open(f'/proc/{pid}/status') if l.startswith('Threads:')))
                except Exception:
                    threads = None
            rows.append(dict(pid=pid, cpu=float(parts[1]), memory_mb=round(int(parts[2]) / 1024), threads=threads))
    except Exception:
        pass
    return rows


def view(entry):
    if not entry or not entry.get('path'):
        raise ValueError('That engine is no longer available.')
    path = entry['path']
    return dict(id=entry.get('id'), machine=machine(), options=options(path) if Path(path).exists() else [],
                viewer=viewer_settings(entry), running=running(path), at=time.time())
