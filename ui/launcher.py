#!/usr/bin/python3
"""Double-click launcher for the self-contained Mac app bundle."""
import json
import os
import sys
from pathlib import Path
import subprocess
import time
import urllib.request


def working_board(candidate, resources=None, build_id=None):
    if not candidate.startswith('http://127.0.0.1:'):return False
    try:
        with urllib.request.urlopen(candidate+'/health',timeout=1) as response:
            health=json.load(response)
            if health.get('app')!='foulbrood-local-board':return False
            if resources is not None and health.get('bundle_path')!=str(resources):return False
            if build_id is not None and health.get('build_id')!=build_id:return False
        # A moved bundle can leave a live process whose assets no longer exist.
        with urllib.request.urlopen(candidate+'/',timeout=2) as response:
            return b'id="board"' in response.read()
    except Exception:return False


SPARE_MB = 200  # room for games, reviews, logs and engine settings after setup


def folder_mb(path):
    try:return sum(p.stat().st_size for p in Path(path).rglob('*') if p.is_file())/1e6
    except OSError:return 0


def check_space(runtime, resources):
    """Before anything is set up: make sure the disk has room. Raises with a plain message if not."""
    import shutil
    first=not (runtime/'Engines').is_dir()
    need=SPARE_MB+(folder_mb(resources/'engines')+folder_mb(resources/'bot') if first else 0)
    probe=runtime
    while not probe.exists() and probe.parent!=probe:probe=probe.parent
    free=shutil.disk_usage(probe).free/1e6
    if free<need:
        raise RuntimeError(f'FoulBrood II needs about {need:.0f} MB free on this disk and only {free:.0f} MB is free. '
                           'Free up some space, then open FoulBrood II again.')


def main():
    resources=Path(__file__).resolve().parents[1]/'Resources'
    release=(resources/'release.json').exists()
    config=json.loads((resources/('release.json' if release else 'beta.json')).read_text()) if release or (resources/'beta.json').exists() else {}
    default=Path.home()/'Library'/'Application Support'/'FoulBrood GUI Beta' if config and not release else Path.home()/'Documents'/'FoulBroodData'
    dev=Path.home()/'Documents'/'Codex'/'FoulBroodData'
    if not config and dev.is_dir():default=dev  # the development Mac keeps its data here
    runtime=Path(os.environ.get('FOULBROOD_DATA_DIR',str(default)))
    env=os.environ.copy()
    env.update(FOULBROOD_ENGINES_FILE=str(runtime/'engines.json'),FOULBROOD_ENGINE_CACHE=str(runtime/'engine-cache'),FOULBROOD_DATA_DIR=str(runtime),FOULBROOD_BUILD_ID=config.get('build_id','development'))
    if '--state-path' not in sys.argv and '--quit' not in sys.argv:check_space(runtime,resources)
    runtime.mkdir(parents=True,exist_ok=True)
    state=runtime/'server.json'
    if '--state-path' in sys.argv:  # for the Dock app: where the running board writes its address
        print(state);return
    if '--quit' in sys.argv:  # Quit from the Dock: ask the running board to stop (bot offline, engines closed)
        try:
            saved=json.loads(state.read_text())
            if working_board(saved['url']):
                import signal
                os.kill(int(saved['pid']),signal.SIGTERM)
                for _ in range(50):
                    if not state.exists():break
                    time.sleep(.1)
        except Exception:pass
        return
    url=None
    if state.exists():
        try:
            saved=json.loads(state.read_text())
            candidate=saved['url']
            if working_board(candidate,resources,config.get('build_id','development')):url=candidate
        except Exception:pass
    if url is None:
        if state.exists():state.unlink()
        with (runtime/'server.log').open('a') as log:
            process=subprocess.Popen([sys.executable,'-E','-s','-B',str(resources/'ui/server.py'),'--state-file',str(state)],
                                     cwd=str(resources),env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        for _ in range(1200):  # first run copies and checks the engines before the board opens
            if process.poll() is not None:raise RuntimeError('The local board could not start. Details: '+str(runtime/'server.log'))
            if state.exists():
                url=json.loads(state.read_text())['url'];break
            time.sleep(.1)
        if url is None:raise RuntimeError('FoulBrood II took too long to start. Details: '+str(runtime/'server.log'))
    subprocess.run(['/usr/bin/open',url],check=True)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        subprocess.run(['/usr/bin/osascript','-e','on run argv\ndisplay alert "FoulBrood II" message (item 1 of argv)\nend run',str(exc)])
