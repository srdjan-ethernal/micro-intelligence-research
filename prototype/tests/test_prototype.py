"""Functional software checks with reviewed fixtures and mock model responses only."""
import copy
import io
import json
from pathlib import Path
import tempfile
import sqlite3
import unittest
from unittest.mock import patch
from micro_reasoner.domain import Atom,Rule,ValidationError,BudgetExceeded
from micro_reasoner.store import Store
from micro_reasoner.logic import closure,classify,replay,verify
from micro_reasoner.controller import Controller,Budgets
from micro_reasoner.transport import Completion,LocalLlama,NoRedirect
from micro_reasoner.__main__ import main

ROOT=Path(__file__).resolve().parents[1]
WORLD=json.loads((ROOT/'examples/world-v1.json').read_text())
PROOF=json.loads((ROOT/'examples/expected-proof.json').read_text())
QUERY=Atom.parse(json.loads((ROOT/'examples/query.json').read_text())['query'])
AT='2027-01-02T00:00:00Z'

class FakeBackend:
    def __init__(self,actions,prompt=300,output=80,finish='stop'):
        self.actions=iter(actions);self.prompt=prompt;self.output=output;self.finish=finish;self.messages=[];self.requests=0
    def check_model(self): pass
    def count_tokens(self,messages): return self.prompt
    def complete(self,messages,max_tokens):
        self.requests+=1;self.messages.append(copy.deepcopy(messages))
        action=next(self.actions)
        if isinstance(action,Exception): raise action
        return Completion(copy.deepcopy(action),self.prompt,self.output,self.finish,'mock-only')

class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'knowledge.sqlite')
        self.store.import_world(copy.deepcopy(WORLD))
        self.snapshot=self.store.load('warehouse-demo',1,AT)
    def tearDown(self): self.tmp.cleanup()

class StoreTests(Fixture):
    def test_import_and_provenance(self):
        self.assertEqual(len(self.snapshot.facts),2);self.assertEqual(len(self.snapshot.rules),1)
        self.assertEqual(self.snapshot.facts[0].source_id,'S1')
        self.assertEqual(len(self.snapshot.content_hash),64)

    def test_existing_version_cannot_be_replaced(self):
        changed=copy.deepcopy(WORLD);changed['facts']=[]
        with self.assertRaises(ValidationError): self.store.import_world(changed)
        self.assertEqual(self.store.load('warehouse-demo',1,AT),self.snapshot)

    def test_new_version_does_not_mutate_old(self):
        changed=copy.deepcopy(WORLD);changed['version']=2;changed['facts'][1]['atom']['args'][1]='OtherRoom'
        self.store.import_world(changed)
        self.assertEqual(self.store.load('warehouse-demo',1,AT).content_hash,self.snapshot.content_hash)
        self.assertNotEqual(self.store.load('warehouse-demo',2,AT).content_hash,self.snapshot.content_hash)

    def test_world_isolation(self):
        changed=copy.deepcopy(WORLD);changed['world_id']='other';self.store.import_world(changed)
        self.assertEqual(len(self.store.load('other',1,AT).facts),2)
        with self.assertRaises(ValidationError): self.store.load('missing',1,AT)

    def test_half_open_time_validity(self):
        changed=copy.deepcopy(WORLD);changed['version']=2
        changed['facts'][0].update(valid_from=AT,valid_to='2027-01-03T00:00:00Z')
        changed['rules'][0].update(valid_to='2027-01-03T00:00:00Z')
        self.store.import_world(changed)
        self.assertEqual(len(self.store.load('warehouse-demo',2,AT).facts),2)
        later=self.store.load('warehouse-demo',2,'2027-01-03T00:00:00Z')
        self.assertEqual(len(later.facts),1);self.assertEqual(later.rules,())

    def test_naive_timestamp_and_reversed_interval_rejected(self):
        with self.assertRaises(ValidationError): self.store.load('warehouse-demo',1,'2027-01-02')
        changed=copy.deepcopy(WORLD);changed['version']=2
        changed['facts'][0].update(valid_from='2027-01-03T00:00:00Z',valid_to=AT)
        with self.assertRaises(ValidationError): self.store.import_world(changed)

    def test_duplicate_fact_and_missing_source_rejected_atomically(self):
        for defect in ('duplicate','source'):
            changed=copy.deepcopy(WORLD);changed['version']=2
            if defect=='duplicate': changed['facts'].append(changed['facts'][0])
            else: changed['facts'][0]['source_id']='missing'
            with self.assertRaises(ValidationError): self.store.import_world(changed)
            with self.assertRaises(ValidationError): self.store.load('warehouse-demo',2,AT)

    def test_search_has_hard_caps_and_no_false_completeness(self):
        facts,rules,complete=self.snapshot.search(['Neral'],max_facts=1,max_rules=1)
        self.assertEqual([f.id for f in facts],['F1']);self.assertFalse(complete)
        self.assertEqual(rules[0].id,'R1')
        self.assertTrue(self.snapshot.search()[2])

    def test_load_missing_database_does_not_create_one(self):
        path=Path(self.tmp.name)/'missing.sqlite'
        with self.assertRaises(Exception): Store(path).load('warehouse-demo',1,AT)
        self.assertFalse(path.exists())

    def test_external_database_modification_is_detected(self):
        from contextlib import closing
        with closing(sqlite3.connect(self.store.path)) as db,db:
            db.execute('UPDATE sources SET text=? WHERE id=?',('changed','S1'))
        with self.assertRaises(ValidationError): self.store.load('warehouse-demo',1,AT)

    def test_source_text_can_default_to_empty(self):
        changed=copy.deepcopy(WORLD);changed['version']=2;del changed['sources'][0]['text']
        self.store.import_world(changed)
        self.assertEqual(self.store.load('warehouse-demo',2,AT).sources[0]['text'],'')

class LogicTests(Fixture):
    def test_reviewed_join_proof(self):
        result=verify(PROOF,self.snapshot.facts,self.snapshot.rules,self.snapshot,QUERY)
        self.assertEqual(result['evidence'],['F1','F2','R1']);self.assertTrue(result['verified'])

    def test_wrong_variable_binding_rejected(self):
        changed=copy.deepcopy(PROOF);changed['proof'][0]['claim']['args'][1]='WrongRoom'
        with self.assertRaises(ValidationError): replay(changed,self.snapshot.facts,self.snapshot.rules,QUERY)

    def test_missing_and_future_premises_rejected(self):
        changed=copy.deepcopy(PROOF);changed['proof'][0]['premises'][0]='P2'
        with self.assertRaises(ValidationError): replay(changed,self.snapshot.facts,self.snapshot.rules,QUERY)

    def test_cannot_cite_hidden_fact(self):
        with self.assertRaises(ValidationError): replay(PROOF,self.snapshot.facts[:1],self.snapshot.rules,QUERY)

    def test_unsafe_rule_rejected(self):
        raw=copy.deepcopy(WORLD['rules'][0]);raw['head']['args'][0]='?unbound'
        with self.assertRaises(ValidationError): Rule.parse(raw)

    def test_signed_contradiction_does_not_explode(self):
        changed=copy.deepcopy(WORLD);changed['version']=2
        changed['facts'].append(dict(id='F3',atom=QUERY.opposite().json(),source_id='S1'))
        self.store.import_world(changed);s=self.store.load('warehouse-demo',2,AT)
        known=closure(s.facts,s.rules)
        self.assertEqual(classify(known,QUERY),'CONFLICT')
        self.assertEqual(classify(known,Atom('located_in',('Unrelated','Elsewhere'))),'UNKNOWN')
        with self.assertRaises(ValidationError): verify(PROOF,s.facts,s.rules,s,QUERY)
        proposal=copy.deepcopy(PROOF);proposal.update(answer='CONFLICT',negative='F3')
        self.assertTrue(verify(proposal,s.facts,s.rules,s,QUERY)['verified'])

    def test_unknown_requires_exhaustive_check(self):
        proposal=dict(action='answer',answer='UNKNOWN',proof=[],positive=None,negative=None)
        with self.assertRaises(ValidationError): verify(proposal,(),(),self.snapshot,QUERY)
        unrelated=Atom('located_in',('Missing','Sava'))
        self.assertTrue(verify(proposal,(),(),self.snapshot,unrelated)['verified'])

    def test_refuted_explicitly_and_negative_query(self):
        opposite=QUERY.opposite()
        proposal=copy.deepcopy(PROOF);proposal.update(answer='REFUTED',negative='P1',positive=None)
        self.assertTrue(verify(proposal,self.snapshot.facts,self.snapshot.rules,self.snapshot,opposite)['verified'])

    def test_work_exhaustion_never_yields_unknown(self):
        with self.assertRaises(BudgetExceeded): closure(self.snapshot.facts,self.snapshot.rules,max_work=1)

    def test_atom_budget_is_enforced_before_returning_result(self):
        with self.assertRaises(BudgetExceeded): closure(self.snapshot.facts,self.snapshot.rules,max_atoms=2)

    def test_recursive_cycle_terminates(self):
        raw=dict(id='Rcycle',body=[dict(pred='inside_box',args=['?x','?y'])],head=dict(pred='inside_box',args=['?x','?y']),source_id='S2')
        known=closure(self.snapshot.facts,(Rule.parse(raw),))
        self.assertEqual(len(known),2)

class ControllerTests(Fixture):
    def test_verified_hybrid_result(self):
        backend=FakeBackend([PROOF]);r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertTrue(r['verified']);self.assertEqual(r['status'],'SUPPORTED');self.assertEqual(backend.requests,1)

    def test_neural_mode_does_not_run_symbolic_verifier(self):
        proposal=dict(action='answer',answer='UNKNOWN',proof=[],positive=None,negative=None)
        with patch('micro_reasoner.controller.verify',side_effect=AssertionError('must not be used')):
            r=Controller(FakeBackend([proposal])).ask(self.snapshot,QUERY,mode='neural')
        self.assertFalse(r['verified']);self.assertEqual(r['status'],'UNKNOWN')

    def test_invalid_proof_can_be_revised_without_gold_feedback(self):
        bad=copy.deepcopy(PROOF);bad['positive']='missing'
        backend=FakeBackend([bad,PROOF]);r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertTrue(r['verified']);self.assertEqual(backend.requests,2)
        payload=json.loads(backend.messages[1][1]['content'])
        self.assertIn('No corrected answer',payload['feedback'])

    def test_lookup_replaces_evidence_window(self):
        backend=FakeBackend([dict(action='lookup',entities=['Neral','Sava'],predicates=[]),PROOF])
        r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertTrue(r['verified']);self.assertEqual(backend.requests,2)

    def test_call_budget(self):
        backend=FakeBackend([dict(action='lookup')]*4)
        r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertEqual(backend.requests,4);self.assertEqual(r['reason'],'call_budget_exhausted');self.assertFalse(r['verified'])

    def test_context_admission_before_completion(self):
        backend=FakeBackend([PROOF],prompt=4000)
        r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertEqual(backend.requests,0);self.assertEqual(r['reason'],'context_budget_exceeded')

    def test_output_budget_charges_reserved_invalid_generations(self):
        backend=FakeBackend([dict(action='not-valid')]*4)
        r=Controller(backend,Budgets(total_output_tokens=512)).ask(self.snapshot,QUERY)
        self.assertEqual(backend.requests,1);self.assertEqual(r['reason'],'output_budget_exhausted')

    def test_transport_failure_does_not_retry_unknown_usage(self):
        backend=FakeBackend([ValueError('malformed JSON')])
        r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertEqual(backend.requests,1);self.assertEqual(r['reason'],'transport_protocol_error');self.assertEqual(r['reserved_output_tokens'],512)

    def test_truncation_is_never_accepted(self):
        backend=FakeBackend([PROOF]*4,finish='length')
        r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertFalse(r['verified']);self.assertEqual(backend.requests,4)

    def test_server_over_budget_rejected(self):
        backend=FakeBackend([PROOF],output=513)
        r=Controller(backend).ask(self.snapshot,QUERY)
        self.assertEqual(r['reason'],'server_token_budget_violation')

    def test_abstention_not_claimed_as_verified_unknown(self):
        r=Controller(FakeBackend([dict(action='abstain')])).ask(self.snapshot,QUERY)
        self.assertIsNone(r['status']);self.assertFalse(r['verified'])

class TransportTests(unittest.TestCase):
    def test_disabled_by_default_no_io(self):
        t=LocalLlama('http://127.0.0.1:8080','0.5b')
        with patch.object(t.opener,'open',side_effect=AssertionError('network forbidden')):
            with self.assertRaises(ValidationError): t.count_tokens([])

    def test_external_credentialed_and_path_urls_rejected(self):
        for url in ('https://example.com:443','http://192.168.1.1:8080','http://user:secret@127.0.0.1:8080','http://127.0.0.1:8080/v1','http://127.0.0.1'):
            with self.subTest(url=url),self.assertRaises((ValidationError,ValueError)): LocalLlama(url,'0.5b')

    def test_redirects_rejected(self):
        with self.assertRaises(ValidationError): NoRedirect().redirect_request(None,None,None,None,None,None)

    def test_tokenizer_contract_without_network(self):
        t=LocalLlama('http://127.0.0.1:8080','0.5b',enabled=True)
        with patch.object(t,'_request',side_effect=[dict(prompt='template'),dict(tokens=[1,2,3])]) as mocked:
            self.assertEqual(t.count_tokens([]),3)
        self.assertEqual(mocked.call_args_list[0].args[0],'/apply-template')
        self.assertEqual(mocked.call_args_list[1].args[1]['parse_special'],True)

    def test_cli_gate_before_database_or_transport_access(self):
        args=['ask','--db','missing.sqlite','--world','w','--version','1','--as-of',AT,'--query-file','missing.json','--model','0.5b']
        with patch('micro_reasoner.__main__.LocalLlama',side_effect=AssertionError('must not construct')),patch('sys.stderr',new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as result: main(args)
        self.assertEqual(result.exception.code,2)

if __name__=='__main__': unittest.main()
