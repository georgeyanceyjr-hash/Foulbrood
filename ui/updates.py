"""Check for updates: compare this copy's version with the latest release published on GitHub.
Only runs when the person clicks the button; nothing is sent but the request itself."""
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

REPO = 'georgeyanceyjr-hash/Foulbrood'
RELEASES = 'https://api.github.com/repos/%s/releases?per_page=30' % REPO
PAGE = 'https://github.com/%s/releases' % REPO


def installed_version(root):
    """The version written into a release (Resources/release.json); None for a development copy."""
    try:
        data = json.loads((Path(root) / 'release.json').read_text(encoding='utf-8'))
        version = str(data.get('version') or '').strip()
        return version or None
    except (OSError, ValueError, AttributeError):
        return None


def parse_version(text):
    """'v1.2', '1.2.0', 'FoulBrood v1.2' -> (1, 2, 0); None when there is no version number."""
    match = re.search(r'(\d+)\.(\d+)(?:\.(\d+))?', str(text or ''))
    return tuple(int(x or 0) for x in match.groups()) if match else None


def shown(version):
    parts = list(version)
    while len(parts) > 2 and parts[-1] == 0:
        parts.pop()
    return 'v' + '.'.join(str(p) for p in parts)


def platform_words(platform=None):
    import sys
    platform = platform or sys.platform
    return ('mac', 'macos', 'apple') if platform == 'darwin' else ('windows', 'win') if platform.startswith('win') else ()


def pick(releases, words):
    """The newest published release (no drafts or pre-releases); when a version has separate Mac and Windows
    releases (tags like v1.1-macos and v1.1-windows), the one for this computer."""
    published = []
    for release in releases if isinstance(releases, list) else []:
        if not isinstance(release, dict) or release.get('draft') or release.get('prerelease'):
            continue
        version = parse_version(release.get('tag_name')) or parse_version(release.get('name'))
        if version:
            published.append((version, release))
    if not published:
        return None, None
    newest = max(v for v, _ in published)
    same = [r for v, r in published if v == newest]
    label = lambda r: (str(r.get('tag_name')) + ' ' + str(r.get('name'))).lower()
    mine = [r for r in same if any(re.search(r'(?<![a-z])' + w + r'(?![a-z])', label(r)) for w in words)]
    return newest, (mine or same)[0]


def check(root, opener=urlopen, timeout=8, platform=None):
    current = installed_version(root)
    try:
        request = Request(RELEASES, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'FoulBrood'})
        with opener(request, timeout=timeout) as response:
            releases = json.loads(response.read().decode('utf-8'))
    except Exception:  # offline, GitHub down, rate limit ...
        return dict(ok=False, current=current, message="Couldn't reach GitHub. Check your connection and try again.")
    latest, release = pick(releases, platform_words(platform))
    if latest is None:
        return dict(ok=True, newer=False, current=current, latest=None, url=PAGE,
                    message='No release has been published on GitHub yet.')
    url = release.get('html_url') if isinstance(release.get('html_url'), str) else PAGE
    if not url.startswith('https://github.com/%s/' % REPO):
        url = PAGE  # only ever send people to this project's own release pages
    mine = parse_version(current)
    if mine is None:  # a development copy: say what is out, without calling it an update
        return dict(ok=True, newer=False, current=None, latest=shown(latest), url=url,
                    message='This is a development copy. The latest release is FoulBrood %s.' % shown(latest))
    if latest > mine:
        return dict(ok=True, newer=True, current=shown(mine), latest=shown(latest), url=url,
                    message='FoulBrood %s is available. You have %s.' % (shown(latest), shown(mine)))
    return dict(ok=True, newer=False, current=shown(mine), latest=shown(latest), url=url,
                message='You have the latest version (%s).' % shown(mine))
