#!/usr/bin/env python3
"""Assemble a portable local app from the checked build, without network access."""
import argparse
from version import VIEWER_VERSION  # one version for Mac and Windows (ui/version.py)
import hashlib
import json
import base64
from pathlib import Path
import plistlib
import shutil
import subprocess
import zipfile

root=Path(__file__).resolve().parents[1]
TOP_UNUSED=('tcl*','tk*','itcl*','thread*','libtcl*','libtk*','pkgconfig')  # Tcl/Tk, beside the standard library
UNUSED=('*.a','__pycache__','site-packages','config-*','test','tests','idlelib','tkinter','turtledemo','turtle.py','ensurepip',
        'pydoc_data','sqlite3','curses','dbm','venv','lib2to3','_tkinter*','_curses*','_sqlite3*','_dbm*','_gdbm*')
def slim_runtime(lib,runtime,version):
    """Copy the standalone Python's lib with only what the viewer uses, and pack the standard library into one zip
    (10 Dec): Python reads it straight from lib/pythonXY.zip, so the app holds a few dozen files instead of over a
    thousand, which is what made unpacking and the first open slow. Left out: Tcl/Tk and tkinter, IDLE, turtle,
    pip's installer, docs data, sqlite, curses, dbm, venv and the test suites; the viewer imports none of them."""
    import fnmatch
    def ignore(d,names):
        pats=UNUSED+(TOP_UNUSED if Path(d)==Path(lib) else ())
        return [n for n in names if any(fnmatch.fnmatch(n,p) for p in pats)]
    shutil.copytree(lib,runtime/'lib',ignore=ignore,symlinks=True)
    stdlib=runtime/'lib'/('python'+version)
    python=runtime/'bin/python3'
    subprocess.run([str(python),'-I','-m','compileall','-q','-b','-j','0',str(stdlib)],check=True)  # .pyc beside each .py, by the bundled Python
    with zipfile.ZipFile(runtime/'lib'/('python'+version.replace('.','')+'.zip'),'w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(stdlib.rglob('*')):
            rel=path.relative_to(stdlib)
            if path.is_file() and rel.parts[0] not in ('lib-dynload','site-packages') and path.suffix!='.py' and '__pycache__' not in rel.parts:
                archive.write(path,rel.as_posix())
    for item in stdlib.iterdir():
        if item.name!='lib-dynload':
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    check=subprocess.run([str(python),'-I','-c','import json,http.server,ssl,socket,subprocess,threading,zipfile,urllib.request,ctypes,email,uuid,secrets,plistlib,unittest;print("ok")'],capture_output=True,text=True)
    if check.stdout.strip()!='ok':raise SystemExit('The slimmed Python runtime does not start: '+check.stderr[-400:])
ap=argparse.ArgumentParser();ap.add_argument('destination');ap.add_argument('--python-distribution',type=Path)
# A release carries everything prebuilt, so nothing is built or downloaded on the user's computer: Python,
# the two FoulBrood engines (with their nets and books) and the hivegame.com bot client.
ap.add_argument('--release',action='store_true');ap.add_argument('--engines',type=Path,help='folder with ThoraxRex (FoulBrood Engine with its book)')
ap.add_argument('--bot',type=Path,help='prebuilt hive-hydra for macOS arm64');args=ap.parse_args()
ENGINE_FOLDERS=('ThoraxRex',)  # FoulBrood Engine, with its opening book: the one engine the release ships
ENGINE_FOLDERS_ANY=ENGINE_FOLDERS
# Inside each engine folder only the engine itself ships: no old books, backups or test files.
ENGINE_FILES={'thoraxrex','thoraxrex.exe','thoraxrex-net.txt','thoraxrex-policy.txt','thoraxrex-book.txt'}
def engine_ignore(top):
    top=Path(top)
    return lambda d,names:[n for n in names if (Path(d)==top and n not in ENGINE_FOLDERS_ANY) or (Path(d)!=top and n not in ENGINE_FILES and not n.upper().startswith(('LICENSE','NOTICE','README')))]
if args.release:
    if not (args.python_distribution and args.engines and args.bot):ap.error('--release requires --python-distribution, --engines and --bot')
    for name in ENGINE_FOLDERS:
        exe=args.engines/name/'thoraxrex'
        if not exe.is_file():ap.error(f'missing prebuilt engine: {exe}')
        reply=subprocess.run([str(exe)],input='info\nexit\n',capture_output=True,text=True,timeout=60).stdout
        if 'id ' not in reply:ap.error(f'{exe} did not answer the UHP info command')
    if not args.bot.is_file():ap.error(f'missing prebuilt bot client: {args.bot}')
app=Path(args.destination)/'FoulBrood.app';contents=app/'Contents'
if app.exists():raise SystemExit('Destination app already exists; use a new staging directory.')
(contents/'MacOS').mkdir(parents=True,exist_ok=True)
resources=contents/'Resources'
(resources/'ui').mkdir(parents=True,exist_ok=True)
(resources/'target/release').mkdir(parents=True,exist_ok=True)
for name in sorted(p.name for p in (root/'ui').iterdir() if p.is_file() and (p.suffix in {'.py','.js','.css','.html','.json','.png','.svg','.ico','.ttf'} or p.name.startswith('OFL-')) and not p.name.startswith('test_') and p.name not in {'package_app.py','package_windows.py','make_icons.py','check_viewer.py'}):
    shutil.copy2(root/'ui'/name,resources/'ui'/name)
# Inline header art so existing running app versions can refresh without losing games.
html=resources/'ui/index.html'
html.write_text(html.read_text().replace('/foulbrood-hive.png','data:image/png;base64,'+base64.b64encode((root/'ui/foulbrood-hive.png').read_bytes()).decode()))
shutil.copytree(root/'ui/vendor',resources/'ui/vendor',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
for name in (['board_view'] if args.release else ['board_view','bench_search','foulbrood']):
    shutil.copy2(root/'target/release'/name,resources/'target/release'/name)
shutil.copy2(root/'ui/FoulBrood.icns',resources/'FoulBrood.icns')  # Finder, Launchpad and Dock icon
launcher=contents/'MacOS/FoulBrood'
shutil.copy2(root/'ui/launcher.py',resources/'launcher.py')
# A Dock app: opening or clicking it shows the board; Quit stops the board cleanly (see launcher.m).
subprocess.run(['/usr/bin/clang',str(root/'ui/launcher.m'),'-fobjc-arc','-framework','Cocoa','-Os','-mmacosx-version-min=11.0','-o',str(launcher)],check=True)
launcher.chmod(0o755)
with (contents/'Info.plist').open('wb') as f:
    plistlib.dump(dict(CFBundleExecutable='FoulBrood',CFBundleIdentifier='local.foulbrood.board',
                      CFBundleName='FoulBrood',CFBundleGetInfoString='FoulBrood · Swarm Global. Hive Local.',NSHumanReadableCopyright='Swarm Global. Hive Local.',CFBundleIconFile='FoulBrood',CFBundleDisplayName='FoulBrood',CFBundlePackageType='APPL',
                      CFBundleVersion=VIEWER_VERSION,CFBundleShortVersionString=VIEWER_VERSION,LSMinimumSystemVersion='11.0'),f)
if args.release:
    shutil.copytree(args.engines,resources/'engines/macos-arm64',ignore=engine_ignore(args.engines))
    (resources/'bot/macos-arm64').mkdir(parents=True);shutil.copy2(args.bot,resources/'bot/macos-arm64/hive-hydra')
if args.release:
    distribution=args.python_distribution
    metadata=json.loads((distribution/'PYTHON.json').read_text())
    if metadata['target_triple']!='aarch64-apple-darwin':raise SystemExit('FoulBrood for Mac needs the Apple Silicon Python distribution.')
    runtime=resources/'python';(runtime/'bin').mkdir(parents=True)
    version=metadata['python_major_minor_version']
    shutil.copy2(distribution/'install/bin'/('python'+version),runtime/'bin/python3')
    slim_runtime(distribution/'install/lib',runtime,version)
    licenses=resources/'Licenses';licenses.mkdir()
    shutil.copy2(root/'LICENSE',licenses/'FoulBrood-MIT.txt')
    shutil.copytree(distribution/'licenses',licenses/'Python')
    shutil.copy2(distribution/'PYTHON.json',licenses/'Python-distribution.json')
    (licenses/'Visual-Hive.txt').write_text('Analytic notation converter. Source included in Resources/ui/vendor/visual_hive.\n')
    shutil.copy2(root/'ui/vendor/certifi/README.txt',licenses/'certifi.txt')  # CA list (MPL-2.0), with its LICENSE in Resources/ui/vendor/certifi
    files={str(p.relative_to(resources)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(resources.rglob('*')) if p.is_file()}
    build_id=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()[:16]
    (resources/'release.json').write_text(json.dumps(dict(version=VIEWER_VERSION,build_id=build_id,architecture='arm64',engines_included=True,python_version=metadata['python_version']),indent=2)+'\n')
    # Ad-hoc integrity signatures are local and do not claim Developer ID/notarization.
    for path in sorted(app.rglob('*')):
        if path.is_file() and not path.is_symlink():
            with path.open('rb') as f:magic=f.read(4)
            if magic in (b'\xcf\xfa\xed\xfe',b'\xce\xfa\xed\xfe',b'\xca\xfe\xba\xbe'):
                subprocess.run(['/usr/bin/codesign','--force','--sign','-',str(path)],check=True,capture_output=True)
    subprocess.run(['/usr/bin/codesign','--force','--deep','--sign','-',str(app)],check=True,capture_output=True)
    subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(app)],check=True,capture_output=True)
    (Path(args.destination)/'START-HERE.txt').write_text('''FoulBrood v1.0 for Mac (Apple Silicon)

1. Double-click the ZIP to extract it, and drag FoulBrood into Applications.
2. The first time only: right-click (or Control-click) FoulBrood and choose Open, then Open again.
   (macOS says it cannot check the developer, because FoulBrood is not signed through Apple.
    If there is no Open button: System Settings > Privacy & Security > Open Anyway.)
3. The board opens in your browser.

Everything is included: Python, the FoulBrood engines and the hivegame.com bot.

Settings, games and logs: Documents/FoulBroodData in your home folder.
''')
print(app)
