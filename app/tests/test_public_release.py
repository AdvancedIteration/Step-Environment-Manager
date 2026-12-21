"""Release discovery and public links use isolated metadata, never real payments."""
import io
import json
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import release_info as release


class PublicReleaseTests(unittest.TestCase):
    def opener(self, data):
        def open_request(request, timeout):
            self.assertEqual(request.full_url, release.LATEST_API)
            self.assertEqual(request.get_method(), 'GET')
            self.assertIsNone(request.data)
            self.assertLessEqual(timeout, 15)
            return io.BytesIO(json.dumps(data).encode())
        return open_request

    def test_stable_versions_and_trusted_link(self):
        major, minor, patch_version = release.version_tuple(release.VERSION)
        newer_patch = f'{major}.{minor}.{patch_version + 1}'
        newer_minor = f'v{major}.{minor + 10}.0'
        for tag,state in [('v'+release.VERSION,'current'),(newer_patch,'available'),('v0.9.0','current'),(newer_minor,'available')]:
            result=release.latest(self.opener({'tag_name':tag,'html_url':'https://untrusted.invalid/'}))
            self.assertEqual(result['state'],state)
            self.assertEqual(result['url'],release.REPOSITORY_URL+'/releases/tag/'+tag)

    def test_missing_release_is_not_network_failure(self):
        def missing(*a,**kw):raise HTTPError(release.LATEST_API,404,'Not Found',{},None)
        self.assertEqual(release.latest(missing),{'state':'unpublished'})
        def failure(*a,**kw):raise HTTPError(release.LATEST_API,403,'Rate limited',{},None)
        with self.assertRaises(HTTPError):release.latest(failure)

    def test_bad_or_preview_metadata_is_rejected(self):
        for data in [{'tag_name':'v1.0.1','prerelease':True},{'tag_name':'v1.0.1','draft':True},{'tag_name':'../../bad'},{'tag_name':'v2.0.0-rc1'}]:
            with self.assertRaises(ValueError):release.latest(self.opener(data))

    def test_huge_response_is_rejected(self):
        with self.assertRaises(ValueError):release.latest(lambda *a,**kw:io.BytesIO(b' '* (1024*1024+1)))

    def test_all_languages_and_support_currency(self):
        keys=set(release.STRINGS['en'])
        for lang,values in release.STRINGS.items():
            self.assertEqual(set(values),keys)
            self.assertIn('PayPal',values['support_hint'])
            self.assertRegex(release.VERSION,r'^\d+\.\d+\.\d+$')

    def test_theme_definition_precedence_and_legacy_fallback(self):
        import tempfile
        import theme_profile
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            candidates=[root/'Manager/theme.json',root/'Step Environment Manager/theme.json',root/'Manager/manager.json']
            for path in candidates:path.parent.mkdir(parents=True,exist_ok=True)
            with patch('theme_profile.describe',return_value={'theme':'Example'}),patch('theme_profile.game_path',return_value=root):
                self.assertEqual(theme_profile.location(root),candidates[0])
                candidates[2].write_text('{}');self.assertEqual(theme_profile.location(root),candidates[2])
                candidates[1].write_text('{}');self.assertEqual(theme_profile.location(root),candidates[1])
                candidates[0].write_text('{}');self.assertEqual(theme_profile.location(root),candidates[0])


if __name__=='__main__':unittest.main()
