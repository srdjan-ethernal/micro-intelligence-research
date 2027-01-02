"""Portable viewer parity against Python over manually authored fictional fixtures."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from micro_reasoner.exporter import export_fixture_demo
from micro_reasoner.store import Store
from micro_reasoner.query import QueryEngine
from micro_reasoner.language import parse_question
from micro_reasoner.domain import ValidationError

ROOT=Path(__file__).resolve().parents[1]
AT='2027-01-02T00:00:00Z'

class ExportTests(unittest.TestCase):
    def test_export_is_explicitly_materialized_and_non_overwriting(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/'workbench';receipt=export_fixture_demo(folder)
            self.assertFalse(receipt['model_called']);self.assertEqual(receipt['versions'],3)
            self.assertIn('precomputed', (folder/'index.html').read_text(encoding='utf-8'))
            self.assertTrue((folder/'demo-data.js').exists())
            with self.assertRaises(ValidationError): export_fixture_demo(folder)

    @unittest.skipUnless(shutil.which('node'),'Node.js unavailable; portable parity requires Node')
    def test_browser_query_functions_match_python_reference(self):
        # Node evaluates pure data/query functions, not a browser or UI automation.
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/'workbench';export_fixture_demo(folder)
            store=Store(Path(temp)/'reference.sqlite')
            for version in (1,2,3): store.import_world(json.loads((ROOT/f'examples/world-v{version}.json').read_text()))
            cases=[]
            for version in (1,2,3):
                snapshot=store.load('warehouse-demo',version,AT);engine=QueryEngine(snapshot)
                specs=[
                    dict(operation='find',pattern=dict(pred='located_in',args=['?item','?room'])),
                    dict(operation='find',pattern=dict(pred='located_in',args=['?item','?room']),statuses=['REFUTED']),
                    dict(operation='find',pattern=dict(pred='located_in',args=['?item','?room'],neg=True)),
                    dict(operation='find',pattern=dict(pred='located_in',args=['?item','?room']),filters={'?room':{'ne':'Sava'}}),
                    dict(operation='count',pattern=dict(pred='located_in',args=['?item','?room']),distinct=['?item']),
                    dict(operation='count',pattern=dict(pred='located_in',args=['?item','?room']),statuses=['CONFLICT']),
                    dict(operation='explain',pattern=dict(pred='located_in',args=['Neral','Sava'])),
                    dict(operation='explain',pattern=dict(pred='located_in',args=['Unknown','Nowhere']))]
                for spec in specs: cases.append(dict(body=dict(version=version,spec=spec),expected=engine.execute(spec)))
                question='Gde se nalazi Neral?'
                cases.append(dict(body=dict(version=version,question=question),expected=engine.execute(parse_question(question,snapshot))))
            (folder/'cases.json').write_text(json.dumps(cases,ensure_ascii=False),encoding='utf-8')
            result=subprocess.run(['node',str(ROOT/'tests/portable-parity.cjs'),str(folder)],capture_output=True,text=True,encoding='utf-8',timeout=20)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('27 portable query cases passed',result.stdout)

if __name__=='__main__': unittest.main()
