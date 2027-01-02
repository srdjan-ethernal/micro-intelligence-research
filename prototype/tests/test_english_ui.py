"""The public project interface and generated research pages use English only."""
import importlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]

class EnglishInterfaceTests(unittest.TestCase):
    def test_workbench_default_language_and_labels(self):
        ui=ROOT/'prototype/micro_reasoner/ui'
        page=(ui/'index.html').read_text(encoding='utf-8')
        script=(ui/'app.js').read_text(encoding='utf-8')
        self.assertIn('<html lang="en">',page)
        self.assertIn('Where is Neral?',page)
        self.assertIn('Check question',page)
        self.assertIn('Knowledge base version',page)
        for old in ('POTVRĐENO','OPOVRGNUTO','KONFLIKT','NEPOZNATO','Proveri pitanje','Gde se nalazi'):
            self.assertNotIn(old,page+script)

    def test_generated_site_has_only_english_tracks_and_transcripts(self):
        sys.path.insert(0,str(ROOT))
        try:
            builder=importlib.import_module('site_builder')
            with tempfile.TemporaryDirectory() as temporary:
                out=Path(temporary);(out/'media').mkdir()
                (out/'01-components.sr.txt').write_text('obsolete')
                (out/'media/01-components.sr.vtt').write_text('obsolete')
                with patch.object(builder,'OUT',out): builder.build_site()
                page=(out/'index.html').read_text(encoding='utf-8')
                self.assertEqual(page.count('<video '),3)
                self.assertEqual(page.count('<track '),3)
                self.assertEqual(page.count('srclang="en" label="English" default'),3)
                self.assertNotIn('lang="sr"',page)
                self.assertNotIn('Srpski',page)
                self.assertNotIn('Poglavlja',page)
                self.assertFalse(list(out.rglob('*.sr.txt')))
                self.assertFalse(list(out.rglob('*.sr.vtt')))
                self.assertTrue((out/'workbench/index.html').exists())
        finally: sys.path.remove(str(ROOT))

if __name__=='__main__': unittest.main()
