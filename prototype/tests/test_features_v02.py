"""Deterministic v0.2 feature checks. No neural model is loaded or queried."""
import copy
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request
import urllib.error
from micro_reasoner.domain import Atom,Fact,Rule,ValidationError,BudgetExceeded
from micro_reasoner.store import Store
from micro_reasoner.logic import closure,certificate,replay
from micro_reasoner.query import QueryEngine
from micro_reasoner.language import parse_question
from micro_reasoner.history import compare
from micro_reasoner.web import make_server
from micro_reasoner.__main__ import main

ROOT=Path(__file__).resolve().parents[1]
AT='2027-01-02T00:00:00Z'
WORLDS=[json.loads((ROOT/f'examples/world-v{i}.json').read_text()) for i in (1,2,3)]
PATTERN=dict(pred='located_in',args=['?item','?room'])

class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'versions.sqlite')
        for world in WORLDS: self.store.import_world(copy.deepcopy(world))
        self.s=[self.store.load('warehouse-demo',i,AT) for i in (1,2,3)]
    def tearDown(self): self.tmp.cleanup()

class QueryTests(Fixture):
    def test_find_binds_variables_and_returns_evidence(self):
        result=QueryEngine(self.s[0]).execute(dict(operation='find',pattern=PATTERN))
        self.assertFalse(result['model_called']);self.assertEqual(result['rows'][0]['bindings'],{'?item':'Neral','?room':'Sava'})
        self.assertEqual(result['rows'][0]['evidence'],['F1','F2','R1'])

    def test_counterfactual_version_changes_answer_without_mutation(self):
        first=QueryEngine(self.s[0]).execute(dict(operation='find',pattern=PATTERN))
        second=QueryEngine(self.s[1]).execute(dict(operation='find',pattern=PATTERN))
        self.assertEqual(first['rows'][0]['bindings']['?room'],'Sava')
        self.assertEqual(second['rows'][0]['bindings']['?room'],'Vault')
        self.assertEqual(QueryEngine(self.s[0]).execute(dict(operation='find',pattern=PATTERN)),first)

    def test_conflict_is_visible_and_excluded_from_count_by_default(self):
        engine=QueryEngine(self.s[2])
        found=engine.execute(dict(operation='find',pattern=PATTERN))
        self.assertEqual(found['rows'][0]['status'],'CONFLICT')
        self.assertEqual(engine.execute(dict(operation='count',pattern=PATTERN))['count'],0)
        self.assertEqual(engine.execute(dict(operation='count',pattern=PATTERN,statuses=['CONFLICT']))['count'],1)

    def test_refuted_and_negative_queries(self):
        engine=QueryEngine(self.s[1])
        rows=engine.execute(dict(operation='find',pattern=PATTERN,statuses=['REFUTED']))['rows']
        self.assertEqual(rows[0]['bindings']['?room'],'Sava')
        negative={**PATTERN,'neg':True}
        rows=engine.execute(dict(operation='find',pattern=negative,statuses=['SUPPORTED']))['rows']
        self.assertEqual(rows[0]['claim']['args'],['Neral','Sava'])

    def test_eq_ne_filters_and_invalid_filter_variables(self):
        engine=QueryEngine(self.s[0])
        self.assertEqual(engine.execute(dict(operation='find',pattern=PATTERN,filters={'?room':{'eq':'Sava'}}))['total_matches'],1)
        self.assertEqual(engine.execute(dict(operation='find',pattern=PATTERN,filters={'?room':{'ne':'Sava'}}))['total_matches'],0)
        for filters in ({'?missing':{'eq':'Sava'}},{'?room':{'sql':'DROP TABLE'}},{'?room':{'eq':1}}):
            with self.subTest(filters=filters),self.assertRaises(ValidationError): engine.execute(dict(operation='find',pattern=PATTERN,filters=filters))

    def test_distinct_count_uses_complete_scope_not_find_page(self):
        extra=copy.deepcopy(WORLDS[0]);extra['version']=4
        extra['facts'].append(dict(id='Fnew',atom=dict(pred='box_in_room',args=['Veko','Vault']),source_id='S1'))
        self.store.import_world(extra);engine=QueryEngine(self.store.load('warehouse-demo',4,AT))
        self.assertEqual(engine.execute(dict(operation='count',pattern=PATTERN))['count'],2)
        self.assertEqual(engine.execute(dict(operation='count',pattern=PATTERN,distinct=['?item']))['count'],1)
        page=engine.execute(dict(operation='find',pattern=PATTERN,limit=1))
        self.assertTrue(page['truncated']);self.assertEqual(page['total_matches'],2)
        with self.assertRaises(ValidationError): engine.execute(dict(operation='count',pattern=PATTERN,limit=1))
        with self.assertRaises(ValidationError): engine.execute(dict(operation='count',pattern=PATTERN,distinct=['?missing']))

    def test_repeated_variable_does_not_match_different_terms(self):
        result=QueryEngine(self.s[0]).execute(dict(operation='find',pattern=dict(pred='inside_box',args=['?x','?x'])))
        self.assertEqual(result['total_matches'],0)

    def test_generated_certificate_replays_and_reports_sources(self):
        result=QueryEngine(self.s[0]).execute(dict(operation='explain',pattern=dict(pred='located_in',args=['Neral','Sava'])))
        self.assertEqual(result['origin'],'symbolic_execution');self.assertEqual(result['status'],'SUPPORTED')
        self.assertEqual(result['certificate']['proof'][0]['premises'],['F1','F2'])
        self.assertEqual({s['id'] for s in result['sources']},{'S1','S2'})

    def test_unknown_explanation_has_no_invented_proof(self):
        result=QueryEngine(self.s[0]).execute(dict(operation='explain',pattern=dict(pred='located_in',args=['Missing','Elsewhere'])))
        self.assertEqual(result['status'],'UNKNOWN');self.assertEqual(result['certificate']['proof'],[])

    def test_conflict_certificate_has_both_roots(self):
        result=QueryEngine(self.s[2]).execute(dict(operation='explain',pattern=dict(pred='located_in',args=['Neral','Vault'])))
        self.assertEqual(result['status'],'CONFLICT');self.assertIsNotNone(result['certificate']['positive']);self.assertEqual(result['certificate']['negative'],'F4')

    def test_invalid_query_schema_limits_and_statuses_rejected(self):
        engine=QueryEngine(self.s[0])
        for extra in ({'limit':0},{'limit':101},{'limit':True},{'statuses':['UNKNOWN']},{'execute':'python'},{'distinct':['?item']}):
            with self.subTest(extra=extra),self.assertRaises(ValidationError): engine.execute(dict(operation='find',pattern=PATTERN,**extra))

class TraceTests(unittest.TestCase):
    def test_multistep_trace_is_ordered_and_id_collision_safe(self):
        facts=(Fact('P1',Atom('a',('X',)),'S'),)
        rules=tuple(Rule.parse(dict(id=f'R{i}',body=[dict(pred=left,args=['?x'])],head=dict(pred=right,args=['?x']),source_id='S')) for i,(left,right) in enumerate([('a','b'),('b','c')],1))
        known=closure(facts,rules);target=Atom('c',('X',))
        result=certificate(known,target,facts,rules)
        self.assertEqual(len(result['proof']),2)
        self.assertNotIn('P1',[s['id'] for s in result['proof']])
        self.assertEqual(replay(result,facts,rules,target),['P1','R1','R2'])
        with self.assertRaises(BudgetExceeded): certificate(known,target,facts,rules,max_steps=1)

    def test_initial_fact_budget_is_checked(self):
        facts=(Fact('F1',Atom('p',('X',)),'S'),Fact('F2',Atom('p',('Y',)),'S'))
        with self.assertRaises(BudgetExceeded): closure(facts,(),max_atoms=1)

class LanguageHistoryTests(Fixture):
    def test_english_and_serbian_templates_match_same_query(self):
        for text in ('Where is Neral?','Gde se nalazi Neral?','gdje se nalazi neral?'):
            spec=parse_question(text,self.s[0]);self.assertEqual(spec['pattern']['args'],['Neral','?location'])
        spec=parse_question('Da li se Neral nalazi u Sava?',self.s[0]);self.assertEqual(spec['operation'],'explain')
        self.assertEqual(spec,parse_question('Is Neral located in Sava?',self.s[0]))

    def test_unknown_entity_or_unrestricted_question_not_guessed(self):
        for text in ('Where is Unicorn?','Explain everything about Neral','Run Python code',''):
            with self.subTest(text=text),self.assertRaises(ValidationError): parse_question(text,self.s[0])

    def test_casefold_ambiguity_not_silently_resolved(self):
        world=copy.deepcopy(WORLDS[0]);world['version']=4
        world['facts'].append(dict(id='Fother',atom=dict(pred='p',args=['NERAL']),source_id='S1'))
        self.store.import_world(world)
        with self.assertRaises(ValidationError): parse_question('Where is Neral?',self.store.load('warehouse-demo',4,AT))

    def test_diff_reports_changed_and_added_records(self):
        result=compare(self.s[0],self.s[1])
        self.assertEqual([x['id'] for x in result['facts']['modified']],['F2'])
        self.assertEqual([x['id'] for x in result['facts']['added']],['F3'])
        self.assertEqual([x['id'] for x in result['sources']['modified']],['S1'])
        self.assertEqual(result['rules']['modified'],[])
        self.assertFalse(result['model_called'])

    def test_diff_requires_identical_scope_and_time(self):
        later=self.store.load('warehouse-demo',2,'2027-01-03T00:00:00Z')
        with self.assertRaises(ValidationError): compare(self.s[0],later)
        self.assertEqual([v['version'] for v in self.store.versions('warehouse-demo')],[1,2,3])

    def test_cli_exports_new_report_without_overwriting(self):
        path=Path(self.tmp.name)/'result.json'
        args=['question','--db',str(self.store.path),'--world','warehouse-demo','--version','1','--as-of',AT,'--text','Gde se nalazi Neral?','--output',str(path)]
        with patch('sys.stdout',new_callable=io.StringIO): self.assertEqual(main(args),0)
        result=json.loads(path.read_text());self.assertFalse(result['model_called']);before=path.read_bytes()
        with patch('sys.stderr',new_callable=io.StringIO): self.assertEqual(main(args),1)
        self.assertEqual(path.read_bytes(),before)

class WebTests(Fixture):
    def setUp(self):
        super().setUp();self.server=make_server(self.store.path,'warehouse-demo',AT,0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_address[1]}'
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=2);super().tearDown()
    def request(self,path,payload=None,headers=None):
        request=urllib.request.Request(self.url+path,data=json.dumps(payload).encode() if payload is not None else None,headers=headers or ({'Content-Type':'application/json'} if payload is not None else {}))
        return self.opener.open(request,timeout=3)

    def test_ui_and_read_only_metadata(self):
        with self.request('/') as response:
            self.assertIn(b'app.js',response.read());self.assertIn("frame-ancestors 'none'",response.headers['Content-Security-Policy'])
        with self.request('/api/meta') as response: self.assertEqual(len(json.load(response)['versions']),3)

    def test_question_api_is_symbolic_without_transport(self):
        with patch('micro_reasoner.transport.LocalLlama',side_effect=AssertionError('No models')):
            with self.request('/api/query',dict(version=1,question='Where is Neral?')) as response: result=json.load(response)
        self.assertFalse(result['model_called']);self.assertEqual(result['rows'][0]['bindings']['?location'],'Sava')

    def test_compare_and_snapshot_routes(self):
        with self.request('/api/compare',dict(before=1,after=2)) as response: result=json.load(response)
        self.assertEqual(result['facts']['modified'][0]['id'],'F2')
        with self.request('/api/snapshot',dict(version=3)) as response: self.assertEqual(len(json.load(response)['facts']),4)

    def test_external_origin_and_host_rejected(self):
        for headers in ({'Content-Type':'application/json','Origin':'https://example.com'},{'Content-Type':'application/json','Host':'evil.example'}):
            with self.subTest(headers=headers),self.assertRaises(urllib.error.HTTPError) as raised: self.request('/api/query',dict(version=1,question='Where is Neral?'),headers)
            self.assertEqual(raised.exception.code,403)

    def test_model_and_mutation_endpoints_do_not_exist(self):
        for path in ('/api/ask','/api/import','/../store.py'):
            with self.subTest(path=path),self.assertRaises(urllib.error.HTTPError) as raised: self.request(path,dict(version=1))
            self.assertEqual(raised.exception.code,404)

    def test_invalid_question_returns_error_not_fabricated_answer(self):
        with self.assertRaises(urllib.error.HTTPError) as raised: self.request('/api/query',dict(version=1,question='Tell me a story'))
        self.assertEqual(raised.exception.code,400)
        self.assertFalse(json.load(raised.exception)['model_called'])

if __name__=='__main__': unittest.main()
