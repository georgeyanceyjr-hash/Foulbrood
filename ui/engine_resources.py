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
RESOURCE = re.compile(r'(?i:thread|worker|parallel|hash|memory|cache|table|ttsize|mib$|mb$)|(?:^|[a-z0-9_])(?:Cores?|CPUs?)$')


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


_GPU = {}


def gpus():
    """Graphics chips of this computer (names; Apple chips with their GPU core count). Read once."""
    if 'v' in _GPU:
        return _GPU['v']
    found = []
    try:
        if sys.platform == 'darwin':
            import json
            r = subprocess.run(['/usr/sbin/system_profiler', 'SPDisplaysDataType', '-json'], capture_output=True, text=True, timeout=10)
            for g in json.loads(r.stdout or '{}').get('SPDisplaysDataType', []):
                name = g.get('sppci_model') or g.get('_name')
                if name:
                    cores = g.get('sppci_cores')
                    found.append(name + (' (%s GPU cores)' % cores if cores else ''))
        elif sys.platform.startswith('win'):
            from platform_support import process_options
            ps = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
            r = subprocess.run([str(ps), '-NoProfile', '-Command', '(Get-CimInstance Win32_VideoController).Name'],
                               capture_output=True, text=True, timeout=10, **process_options())
            found = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    except Exception:
        found = []
    _GPU['v'] = found[:4]
    return _GPU['v']


def gpu_busy_mac():
    """How busy the graphics chip is right now, for the whole computer (macOS reports no per-program figure)."""
    try:
        r = subprocess.run(['/usr/sbin/ioreg', '-r', '-d', '1', '-w', '0', '-c', 'IOAccelerator'], capture_output=True, text=True, timeout=3)
        m = re.search(r'"Device Utilization %"\s*=\s*(\d+)', r.stdout)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def options(path):
    """The engine's own thread and memory options (UHP `options`): name, type, value, default, min, max."""
    try:
        key = (path, Path(path).stat().st_mtime)
    except OSError:
        return []
    with _LOCK:
        if key in _OPTIONS:
            return _OPTIONS[key]
    found = []
    try:
        from external_engines import UHP, option_rows
        engine = UHP(path)
        try:
            engine.reply()
            found = [r for r in option_rows(engine.command('options', 6)) if RESOURCE.search(r['name'])]
        finally:
            engine.close()
    except Exception:
        found = []
    with _LOCK:
        _OPTIONS[key] = found
    return found


def running(path):
    """Copies of this engine running now: CPU (100% = one core), memory, threads."""
    rows = []
    try:
        if sys.platform.startswith('win'):
            from platform_support import process_options
            # Two looks half a second apart: CPU time used in between = how many cores it keeps busy.
            p = path.replace("'", "''")
            script = ("$a=@{}; Get-Process | Where-Object { $_.Path -eq '%s' } | ForEach-Object { $a[$_.Id]=$_.CPU }; "
                      "Start-Sleep -Milliseconds 500; Get-Process | Where-Object { $_.Path -eq '%s' } | ForEach-Object { "
                      "$c=if($a.ContainsKey($_.Id)){[math]::Round(($_.CPU-$a[$_.Id])*200,1)}else{''}; "
                      "$g=''; try { $s=(Get-Counter ('\\GPU Engine(pid_'+$_.Id+'_*)\\Utilization Percentage') -ErrorAction Stop).CounterSamples; "
                      "$g=[math]::Round((($s | Measure-Object CookedValue -Sum).Sum),0) } catch {}; "
                      "'{0};{1};{2};{3};{4}' -f $_.Id, [math]::Round($_.WorkingSet64/1MB), $_.Threads.Count, $c, $g }") % (p, p)
            ps = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
            r = subprocess.run([str(ps), '-NoProfile', '-Command', script], capture_output=True, text=True, timeout=8,
                               **process_options())
            for line in r.stdout.split():
                pid, mem, th, cpu, gpu = (line.split(';') + ['', '', '', '', ''])[:5]
                if pid.isdigit():
                    try:
                        c = float(cpu.replace(',', '.')) if cpu else None
                    except ValueError:
                        c = None
                    rows.append(dict(pid=int(pid), cpu=c, memory_mb=int(mem) if mem.isdigit() else None,
                                     threads=int(th) if th.isdigit() else None, gpu=min(100, int(gpu)) if gpu.isdigit() else None))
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


def _seen_file():
    return Path(os.environ.get('FOULBROOD_DATA_DIR', str(Path.home() / 'Documents/Codex/FoulBroodData'))) / 'engine-seen.json'


def seen_get(path):
    try:
        import json
        return json.loads(_seen_file().read_text(encoding='utf-8')).get(path)
    except Exception:
        return None


def _seen_set(path, cores):
    import json
    with _LOCK:
        try:
            data = json.loads(_seen_file().read_text(encoding='utf-8'))
        except Exception:
            data = {}
        if cores <= (data.get(path) or 0):
            return
        data[path] = cores
        try:
            _seen_file().write_text(json.dumps(data), encoding='utf-8')
        except Exception:
            pass


def watch(path, proc):
    """While an engine runs, note the most cores it keeps busy (four times a second, Mac and Linux)."""
    proc._fb_started = time.monotonic()
    if sys.platform.startswith('win'):
        return

    def sample():
        peak = 0.0
        while proc.poll() is None:
            time.sleep(0.25)  # quick engines search for well under a second
            if not getattr(proc, '_fb_searching', False):
                continue  # starting up is not searching
            try:
                r = subprocess.run(['ps', '-o', '%cpu=', '-p', str(proc.pid)], capture_output=True, text=True, timeout=2)
                peak = max(peak, float(r.stdout.strip() or 0))
            except Exception:
                return
            if peak >= 50:
                _seen_set(path, max(1, round(peak / 100)))
    threading.Thread(target=sample, daemon=True).start()


def finish(path, proc):
    """When an engine is closed: its CPU time over its lifetime = how many cores it kept busy on average.
    Catches quick engines that finish before the sampling in watch() looks (Mac and Linux)."""
    if sys.platform.startswith('win') or proc.poll() is not None:
        return
    started = getattr(proc, '_fb_started', None)
    if not started:
        return
    try:
        r = subprocess.run(['ps', '-o', 'time=', '-p', str(proc.pid)], capture_output=True, text=True, timeout=2)
        parts = [float(x) for x in r.stdout.strip().replace('-', ':').split(':')]
    except Exception:
        return
    cpu = 0.0
    for x in parts:
        cpu = cpu * 60 + x
    wall = time.monotonic() - started
    if cpu >= 0.005 and wall > 0 and cpu / wall >= 0.3:  # even a search of a few milliseconds counts
        _seen_set(path, max(1, round(cpu / wall)))


def view(entry):
    if not entry or not entry.get('path'):
        raise ValueError('That engine is no longer available.')
    path = entry['path']
    opts = options(path) if Path(path).exists() else []
    run = running(path)
    gpu_all = gpu_busy_mac() if run and sys.platform == 'darwin' else None
    for r in run:  # seen right now too (Windows has no background sampling)
        if (r.get('cpu') or 0) >= 50:
            _seen_set(path, max(1, round(r['cpu'] / 100)))
    mach = dict(machine(), gpus=gpus())
    return dict(id=entry.get('id'), machine=mach, options=opts, running=run, gpu_whole=gpu_all, seen_cores=seen_get(path), at=time.time())
