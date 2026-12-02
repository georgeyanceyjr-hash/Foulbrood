import io,json,tempfile,unittest
from pathlib import Path
from urllib.error import URLError
import updates

def gh(releases):
    def opener(request,timeout=8):
        assert request.full_url.startswith('https://api.github.com/repos/georgeyanceyjr-hash/Foulbrood/releases')
        return io.BytesIO(json.dumps(releases).encode())
    return opener
def rel(tag,name='',draft=False,pre=False):
    return dict(tag_name=tag,name=name or tag,draft=draft,prerelease=pre,html_url='https://github.com/georgeyanceyjr-hash/Foulbrood/releases/tag/'+tag)

class UpdateCheckTests(unittest.TestCase):
    """Check for updates (About box): compares this copy's version with the newest published GitHub release."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/'release.json').write_text(json.dumps(dict(version='1.0',build_id='x')))
    def tearDown(self):self.tmp.cleanup()
    def test_up_to_date(self):
        r=updates.check(self.root,gh([rel('v1.0')]),platform='darwin')
        self.assertEqual((r['ok'],r['newer'],r['message']),(True,False,'You have the latest version (v1.0).'))
    def test_newer_release_links_to_its_page(self):
        r=updates.check(self.root,gh([rel('v1.1'),rel('v1.0')]),platform='darwin')
        self.assertTrue(r['newer']);self.assertEqual(r['latest'],'v1.1');self.assertTrue(r['url'].endswith('/tag/v1.1'))
        self.assertEqual(r['message'],'FoulBrood II v1.1 is available. You have v1.0.')
    def test_drafts_and_prereleases_are_ignored(self):
        r=updates.check(self.root,gh([rel('v2.0',draft=True),rel('v1.5',pre=True),rel('beta-3-macos',pre=True),rel('v1.0')]),platform='darwin')
        self.assertFalse(r['newer'])
        r=updates.check(self.root,gh([rel('beta-3-macos',pre=True)]),platform='darwin')
        self.assertEqual(r['message'],'No release has been published on GitHub yet.')
    def test_separate_mac_and_windows_releases(self):
        both=[rel('v1.1-windows','FoulBrood II v1.1 — Windows'),rel('v1.1-macos','FoulBrood II v1.1 — Mac'),rel('v1.0-macos')]
        self.assertTrue(updates.check(self.root,gh(both),platform='darwin')['url'].endswith('/v1.1-macos'))
        self.assertTrue(updates.check(self.root,gh(both),platform='win32')['url'].endswith('/v1.1-windows'))
    def test_versions_compare_as_numbers(self):
        self.assertTrue(updates.check(self.root,gh([rel('v1.10'),rel('v1.9')]),platform='darwin')['latest']=='v1.10')
        self.assertTrue(updates.check(self.root,gh([rel('v1.0.1')]),platform='darwin')['newer'])
        self.assertEqual(updates.parse_version('FoulBrood II v1.2'),(1,2,0))
    def test_offline(self):
        def down(request,timeout=8):raise URLError('offline')
        r=updates.check(self.root,down);self.assertFalse(r['ok']);self.assertIn("Couldn't reach GitHub",r['message'])
    def test_only_this_projects_pages(self):
        bad=rel('v9.9');bad['html_url']='https://evil.example/download'
        self.assertEqual(updates.check(self.root,gh([bad]),platform='darwin')['url'],updates.PAGE)
    def test_development_copy(self):
        (self.root/'release.json').unlink()
        r=updates.check(self.root,gh([rel('v1.1')]),platform='darwin')
        self.assertFalse(r['newer']);self.assertIn('development copy',r['message'])

if __name__=='__main__':unittest.main()
