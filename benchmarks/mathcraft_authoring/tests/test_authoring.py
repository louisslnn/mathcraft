import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
from fractions import Fraction
from benchmarks.mathcraft.common import atomic_json,digest
from benchmarks.mathcraft_authoring import protocol,runner,review,analysis,checks,controls
from benchmarks.mathcraft_authoring.backend import decode_result

TEXT='STATEMENT:\nSolve 2(x+1)=8.\nANSWER:\nx=3\nSOLUTION:\n2x+2=8, 2x=6, x=3.\nHINT:\nExpand.\nTEACHER_NOTE:\nEquivalent transformations.'

class ProtocolTests(unittest.TestCase):
    def test_coverage_and_dependencies(self):
        rows=protocol.tasks();self.assertEqual(len(rows),25)
        self.assertEqual(sum(r['language']=='fr' for r in rows[:15]),8)
        self.assertEqual(sum(r['language']=='en' for r in rows),12)
        known=set()
        for r in rows:
            if r['parent']:self.assertIn(r['parent'],known)
            known.add(r['id'])
        self.assertEqual(rows[16]['parent'],'R01')
        self.assertEqual({r['brief']['grade'] for r in rows[:15]},{1,2,3,4,5})
        self.assertEqual({r['brief']['pathway'] for r in rows[:15]},{None,'CST','TS','SN'})
    def test_latest_version_history(self):
        rows={r['id']:r for r in protocol.tasks()}
        p={'messages':protocol.messages(rows['P06'],{}),'response':'ORIGINAL'}
        r={'messages':protocol.messages(rows['R01'],{'P06':p}),'response':'UPDATED BAG'}
        chat=protocol.messages(rows['R02'],{'R01':r})
        self.assertEqual([m['content'] for m in chat if m['role']=='assistant'],['ORIGINAL','UPDATED BAG'])
    def test_only_three_non_thinking_models(self):
        self.assertEqual(set(protocol.MODELS),{'qwen-9b','qwen-27b','mistral-24b'})
        for m in protocol.MODELS:self.assertFalse(protocol.profile(m)['enable_thinking'])
    def test_source_closure(self):
        names=[str(p) for p in protocol.source_files()]
        self.assertTrue(any('mathcraft_delivery/backend.py' in p for p in names))
        self.assertFalse(any('private-key' in p or 'narval-evidence' in p for p in names))

class MathematicsTests(unittest.TestCase):
    def test_probability_both_orders(self):self.assertEqual(checks.probability(5,3),Fraction(15,28))
    def test_equivalent_and_missing_options(self):
        self.assertFalse(checks.choices(['3/5','6/10','1/2','1/4'],'3/5')['distinct'])
        self.assertEqual(checks.choices(['1/5','2/5','3/10','15/44'],'15/28')['correct_indices'],[])
    def test_direct_route_and_tie(self):
        x=checks.shortest_routes([('N','S',45),('N','W',20),('W','S',25),('N','E',30),('E','S',20)],'N','S')
        self.assertEqual(x['minimum'],45);self.assertEqual(len(x['optimal']),2)
    def test_graph_revision_creates_tie(self):
        self.assertEqual(len(checks.shortest_routes([('A','B',2),('B','C',3),('A','C',8)],'A','C')['optimal']),1)
        self.assertEqual(len(checks.shortest_routes([('A','B',5),('B','C',3),('A','C',8)],'A','C')['optimal']),2)
    def test_exponential_adjacent_period(self):
        for args in [(100,'1.5',5000),(100,'0.8',30,'at_most')]:
            x=checks.first_period(*args)
            if len(args)==3:self.assertGreaterEqual(x['value'],5000);self.assertLess(x['previous'],5000)
            else:self.assertLessEqual(x['value'],30);self.assertGreater(x['previous'],30)
    def test_exact_algebra_and_statistics(self):
        self.assertEqual(checks.linear_equation(3,-2,2,-3)['value'],-1)
        self.assertEqual(checks.linear_equation(2,3,2,4)['kind'],'none')
        self.assertEqual(checks.statistics_pair([1,2,4])['mean'],Fraction(7,3))
    def test_whole_people(self):
        self.assertEqual(checks.whole_people(450,40,1850),35);self.assertIsNone(checks.whole_people(100,20,90))
    def test_trigonometry(self):
        self.assertEqual(checks.sine_properties(3,2)['period_pi_multiple'],1)
        self.assertAlmostEqual(checks.observer_height(45,32.5,1.7),30.3681617363,places=5)
    def test_unsupported_does_not_pass(self):
        for call in [lambda:checks.probability(0,2),lambda:checks.shortest_routes([('A','B',-2)],'A','B'),lambda:checks.first_period(1,'1.01',100,max_period=1)]:
            with self.assertRaises(ValueError):call()

class RuntimeTests(unittest.TestCase):
    def test_capture_precedes_decode_failure(self):
        captured=[];tokenizer=Mock();tokenizer.split.side_effect=TypeError('decoder mismatch')
        raw={'generated_token_ids':[1,2],'generation_seconds':3}
        with self.assertRaises(TypeError):decode_result(tokenizer,raw,[2],captured.append)
        self.assertEqual(captured,[raw])
    def test_parent_gate_is_availability_only(self):
        self.assertTrue(runner.usable_parent({'status':'ok','final_response_status':'ok','response':'STATEMENT: 2+2=? ANSWER: 17. SOLUTION: 2+2=17.'}))
        self.assertFalse(runner.usable_parent({'status':'error','response':''}))
    def test_interruption_preserves_tokens_without_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);atomic_json(p/'run.json',{'model_key':'qwen-9b'})
            (p/'started.jsonl').write_text(json.dumps({'id':'P01','model_key':'qwen-9b','task':protocol.tasks()[0]})+'\n')
            atomic_json(p/'tokens/P01.json',{'generated_token_ids':[5,6],'generation_seconds':2})
            rows=runner.recover(p)
            self.assertEqual(len(rows),25);self.assertEqual(rows[0]['status'],'interrupted');self.assertEqual(rows[0]['generated_token_ids'],[5,6])
            self.assertEqual(sum(r['status']=='not_started' for r in rows),24)
    def test_running_export_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);atomic_json(p/'run.json',{'model_key':'qwen-9b','slurm_job_id':'42'})
            with patch.object(runner.subprocess,'check_output',return_value='42|RUNNING|0:0|00:01|gpu=1\n'):
                with self.assertRaises(ValueError):runner.export(p,p/'out.json')
    def test_hard_deadline_kills_worker_group(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'run';proc=Mock(pid=123,returncode=-15);proc.poll.return_value=None
            def launch(*args,**kwargs):atomic_json(p/'ready.json',{'generation_started_unix':0});return proc
            with patch.dict(os.environ,{'SLURM_JOB_ID':'42'}),patch.object(runner,'identity',return_value={}),patch.object(runner.subprocess,'Popen',side_effect=launch),patch.object(runner.time,'time',return_value=3601),patch('os.killpg') as kill,patch.object(runner,'export',return_value={'ok':True}):runner.supervise('qwen-9b','cache',p,'lock')
            self.assertTrue(kill.called)
            self.assertEqual(json.loads((p/'supervisor.json').read_text())['reason'],'generation_deadline')

class WorkflowTests(unittest.TestCase):
    def fixture(self,p):
        paths=[]
        for model in protocol.MODELS:
            rows=[dict(id=t['id'],model_key=model,task=t,status='ok',response=TEXT,generation_seconds=5,finish_reason='eos',messages=[]) for t in protocol.tasks()]
            path=p/(model+'.json');atomic_json(path,{'run':{'protocol':{'version':'fixture'},'model_key':model},'records':rows,'record_sha256':{r['id']:digest(r) for r in rows}});paths.append(path)
        return paths
    def unlocked(self,p):
        audit=p/'audit';review.prepare(self.fixture(p),audit);solutions=json.loads((audit/'independent-solutions.json').read_text())
        for s in solutions:s.update(reviewed=True,independent_answer='x=3',calculations='2(x+1)=8 -> x+1=4 -> x=3',extraction_status='extracted',reviewer='synthetic fixture')
        atomic_json(audit/'independent-solutions.json',solutions);review.unlock(audit,audit/'independent-solutions.json');return audit
    def test_statement_first(self):
        self.assertEqual(review.statement(TEXT),'Solve 2(x+1)=8.')
        self.assertEqual(review.statement('Unlabelled math\nANSWER: 7'),'Unlabelled math')
        self.assertEqual(review.statement('unextractable unlabelled text'),'')
    def test_cannot_unlock_unreviewed_statements(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);review.prepare(self.fixture(p),p/'audit')
            with self.assertRaises(ValueError):review.unlock(p/'audit',p/'audit/independent-solutions.json')
            self.assertFalse((p/'audit/full-review.html').exists())
    def test_tampered_evidence_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);paths=self.fixture(p);data=json.loads(paths[0].read_text());data['records'][0]['response']='tampered';atomic_json(paths[0],data)
            with self.assertRaises(ValueError):review.prepare(paths,p/'audit')
    def test_incomplete_review_has_no_leader(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);audit=self.unlocked(p);result=analysis.report(audit,audit/'assessments.json',p/'report')
            self.assertEqual(result['status'],'incomplete_review');self.assertIsNone(result['provisional_leader']);self.assertEqual(len(result['unreviewed']),81)
    def test_repeats_excluded_from_denominator(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);audit=self.unlocked(p);rows=json.loads((audit/'assessments.json').read_text());mapping={e['audit_id']:e for e in json.loads((audit/'private-map.json').read_text())['entries']}
            for a in rows:
                t=mapping[a['audit_id']]['row']['task'];a.update(reviewed=True,reviewer='synthetic fixture only',assessable=True,correction_category='C0',correction_evidence='fixture')
                for dim in protocol.DIMENSIONS:a['dimensions'][dim]={'label':'not_applicable' if dim=='revision' and t['kind']=='initial' or dim=='choices' and t['brief']['format']!='Multiple Choice' else 'pass','evidence':'fixture'}
            atomic_json(audit/'assessments.json',rows);result=analysis.report(audit,audit/'assessments.json',p/'report')
            self.assertEqual(len(result['repeat_checks']),6)
            for m in protocol.MODELS:self.assertEqual(result['models'][m]['usable'],25);self.assertEqual(result['models'][m]['revision']['usable'],10)
            self.assertIsNone(result['provisional_leader'])
    def test_uncertain_cannot_be_usable(self):
        t=protocol.tasks()[0];a={'reviewed':True,'reviewer_role':'assistant_diagnostic','reviewer':'fixture','assessable':True,'correction_category':'C0','correction_evidence':'fixture','dimensions':{d:{'label':'uncertain','evidence':'fixture'} for d in protocol.DIMENSIONS}}
        with self.assertRaises(ValueError):analysis.validate(a,t)
    def test_eight_controls(self):
        data=controls.cases();self.assertEqual(sum(c['expected']=='pass' for c in data),2);self.assertEqual(len(data),8)

if __name__=='__main__':unittest.main()
