import importlib.util
from pathlib import Path
import tempfile
import unittest

script=Path(__file__).resolve().parents[1]/'scripts/check_brief_links.py'
spec=importlib.util.spec_from_file_location('checker',script)
checker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class BriefLinkChecks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'vault'
        self.root.mkdir()
        (self.root/'wiki').mkdir()
        self.doc=self.root/'wiki/brief.md'

    def test_real_files_encoded_assets_and_wiki_links(self):
        (self.root/'image one.png').write_bytes(b'image')
        (self.root/'wiki/note.md').write_text('source')
        self.doc.write_text('![画面](../image%20one.png)\n[[wiki/note|知识]]\n[来源](https://example.com/a)')
        result=checker.check(self.doc,self.root)
        self.assertEqual(result['checked'],2)
        self.assertFalse(result['issues'])
        self.assertEqual(result['external_not_checked'],1)

    def test_missing_asset_fails(self):
        self.doc.write_text('[样片](../missing.mp4)')
        self.assertEqual(checker.check(self.doc,self.root)['issues'][0]['reason'],'missing')

    def test_existing_file_outside_vault_fails(self):
        (self.root.parent/'outside.png').write_bytes(b'image')
        self.doc.write_text('![画面](../../outside.png)')
        self.assertEqual(checker.check(self.doc,self.root)['issues'][0]['reason'],'outside_vault')

    def test_code_examples_do_not_create_missing_links(self):
        self.doc.write_text('```md\n[x](missing.md)\n```\n`[y](missing.md)`')
        result=checker.check(self.doc,self.root)
        self.assertEqual(result['checked'],0)
        self.assertFalse(result['issues'])

    def test_html_video_poster_and_source(self):
        doc=self.doc.with_suffix('.html')
        (self.root/'sample.mp4').write_bytes(b'video')
        (self.root/'poster.png').write_bytes(b'image')
        doc.write_text('<video poster="../poster.png"><source src="../sample.mp4"></video>')
        self.assertEqual(checker.check(doc,self.root)['checked'],2)
        self.assertFalse(checker.check(doc,self.root)['issues'])

    def test_wiki_without_root_reports_incomplete_check(self):
        self.doc.write_text('[[wiki/note]]')
        self.assertTrue(checker.check(self.doc)['warnings'])


if __name__=='__main__':unittest.main()
