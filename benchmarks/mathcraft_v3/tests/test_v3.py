import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from benchmarks.mathcraft.common import digest
from benchmarks.mathcraft_v2 import protocol as v2
from benchmarks.mathcraft_v3.protocol import BASES, CONTENT, manifest, messages, schema, seed
from benchmarks.mathcraft_v3.assembly import assemble,evaluate,independent_math,strip_outer_fence
from benchmarks.mathcraft_v3.evaluation import percentile,review_pass
from benchmarks.mathcraft_v3.runner import validate_saved
from benchmarks.mathcraft_v3.backend import ServerBackend,Tokenizer


def item(mc=False):
    return next(i for i in v2.items() if i['id']==('s2-statistics.en' if mc else 's2-equation.en'))

def content():
    return dict(prompt='Solve:\n\n$$\n2(x+5)-3=3x\n$$',solution='Expand and subtract to obtain $x=7$.',answer='$7$',hint='Expand the parentheses.',teacherTip='Check by substitution.')


class AssemblyTests(unittest.TestCase):
    def test_metadata_is_owned_by_application(self):
        q=assemble(json.dumps(dict(reversed(list(content().items())))),item())['questions'][0]
        self.assertEqual(tuple(q),v2.FIELDS);self.assertIsNone(q['verification_expression'])
        for field,brief in [('format','format'),('topic','topic'),('subtopic','subtopic'),('prepLevel','level'),('difficulty','difficulty')]:self.assertEqual(q[field],item()['brief'][brief])
    def test_rejects_model_metadata_and_verification_expression(self):
        for field in ('format','verification_expression','extra'):
            with self.subTest(field=field),self.assertRaises(ValueError):assemble(json.dumps({**content(),field:'x'}),item())
    def test_missing_empty_duplicate_nonfinite_wrong_types(self):
        for text in ['{}','{"prompt":"a","prompt":"b"}',json.dumps({**content(),'hint':''}),json.dumps({**content(),'answer':2}),'NaN','[]']:
            with self.subTest(text=text),self.assertRaises((ValueError,TypeError)):assemble(text,item())
    def test_multiple_choice_labels(self):
        c={**content(),'options':['$7$','$8$','$9$','$10$'],'correct_option_index':0}
        q=assemble(json.dumps(c),item(True))['questions'][0]
        self.assertIn('- A) $7$',q['prompt']);self.assertEqual(q['answer'],'A) $7$')
    def test_invalid_options(self):
        good={**content(),'options':['$7$','$8$','$9$','$10$'],'correct_option_index':0}
        for change in [{'correct_option_index':True},{'correct_option_index':4},{'options':['a']*4},
                       {'options':['A) $7$','$8$','$9$','$10$']},{'answer':'A) $7$'},
                       {'options':['$1/2$','$0.5$','$1$','$2$']}]:
            with self.subTest(change=change),self.assertRaises(ValueError):assemble(json.dumps({**good,**change}),item(True))
    def test_fence_is_only_outer_complete_wrapper(self):
        text=json.dumps({'a':1})
        self.assertEqual(strip_outer_fence('```json\n'+text+'\n```'),(text,True))
        for value in ['```json\n{}','preamble\n```json\n{}\n```','```json\n{}\n``` trailing','```json\n```\n{}\n```']:
            self.assertEqual(strip_outer_fence(value),(value,False))
    def test_bad_internal_json_is_not_repaired(self):
        row={'id':item()['id'],'item':item(),'response':'```json\n{"x":"\\q"}\n```','status':'ok','finish_reason':'eos','final_response_status':'ok'}
        r=evaluate(row,adapted=True);self.assertTrue(r['adapted']);self.assertFalse(r['technical_pass'])
    def test_incomplete_never_passes(self):
        row={'id':item()['id'],'item':item(),'response':json.dumps(content()),'status':'ok','finish_reason':'length','final_response_status':'ok'}
        self.assertFalse(evaluate(row,True)['technical_pass'])
    def test_real_linear_check_and_wrong_answer(self):
        self.assertEqual(independent_math(content())['status'],'target_verified')
        self.assertEqual(independent_math({**content(),'answer':'$9$'})['status'],'target_failed')
    def test_unsafe_or_unsupported_equations_not_evaluated(self):
        for prompt in ['Solve $x*x=4$','Solve $__import__("os").system("echo oops")=x$','Find the shortest path','Solve $x=x$']:
            self.assertEqual(independent_math({**content(),'prompt':prompt})['status'],'unsupported')


class ProtocolTests(unittest.TestCase):
    def test_a_preserves_exact_messages_profile_limits_seed(self):
        for key in ('qwen-9b','qwen-27b'):
            meta=manifest('a-no-thinking',key)
            expected=v2.profile(key);expected['enable_thinking']=False
            self.assertEqual(meta['profile'],expected)
            self.assertEqual(len(meta['requests']),25)
            for req in meta['requests']:
                self.assertEqual(req['messages'],v2.messages(req['item']));self.assertEqual(req['seed'],v2.request_seed(req['id']))
    def test_only_thinking_changes(self):
        with self.assertRaises(ValueError):manifest('a-no-thinking','mistral-24b')
    def test_confirmation_seeds_and_probe_denominators(self):
        m=manifest('c-content','qwen-9b',BASES)
        self.assertEqual(len(m['requests']),75)
        self.assertEqual(sum(not r['item']['robustness'] for r in m['requests']),72)
        self.assertEqual(len({(r['seed'],r['id']) for r in m['requests']}),75)
    def test_d_pair_has_identical_prompts_and_profiles(self):
        a=manifest('d-plain','qwen-9b');b=manifest('d-schema','qwen-9b')
        for key in ('requests','profile','limits','model','bases'):self.assertEqual(a[key],b[key])
        self.assertFalse(a['constrained']);self.assertTrue(b['constrained'])
    def test_c_d_have_identical_prompts(self):
        a=manifest('c-content','qwen-9b');b=manifest('d-plain','qwen-9b')
        self.assertEqual(a['requests'],b['requests'])
    def test_no_requirement_to_generate_metadata(self):
        s=messages(item(),'c-content')[0]['content']
        self.assertIn('Application code supplies known metadata',s)
        self.assertEqual(set(schema(item())['properties']),set(CONTENT))
    def test_source_fingerprint_does_not_modify_v2(self):
        before=v2.fingerprint();manifest('c-content','qwen-9b');self.assertEqual(before,v2.fingerprint())
    def test_resume_rejects_mutated_identity_and_duplicates(self):
        meta=manifest('c-content','qwen-9b');row={**meta['requests'][0],'manifest_sha256':digest(meta)}
        validate_saved(meta,[row])
        with self.assertRaises(ValueError):validate_saved(meta,[row,row])
        with self.assertRaises(ValueError):validate_saved(meta,[{**row,'seed':42}])
        with self.assertRaises(ValueError):validate_saved(meta,[{**row,'manifest_sha256':'wrong'}])


class ExtractionTests(unittest.TestCase):
    def test_non_thinking_does_not_require_thinking_boundary(self):
        tokenizer=object.__new__(Tokenizer)
        class Fake:
            def decode(self,tokens,skip_special_tokens=False):return '{}'
        tokenizer.tokenizer=Fake()
        result=tokenizer.split([1,2],[2])
        self.assertEqual(result['response'],'{}');self.assertEqual(result['final_response_status'],'ok')
    def test_non_thinking_leak_rejected(self):
        tokenizer=object.__new__(Tokenizer)
        class Fake:
            def decode(self,tokens,skip_special_tokens=False):return '<think>unfinished'
        tokenizer.tokenizer=Fake()
        self.assertEqual(tokenizer.split([1],[2])['final_response_status'],'thinking_leak')


class ServingAndReviewTests(unittest.TestCase):
    def test_external_servers_rejected_before_network(self):
        for url in ['https://example.com/v1','http://example.com/v1','http://a:b@localhost/v1']:
            with self.assertRaises(ValueError):ServerBackend('qwen-9b',url,{},'d-schema',{})
    def test_unverified_serving_fails_closed(self):
        with self.assertRaises(ValueError):ServerBackend('qwen-9b','http://localhost:8000/v1',{},'d-schema',{})
    def test_p95_is_interpolated(self):self.assertAlmostEqual(percentile([10,20,30,40],.95),38.5)
    def test_unreviewed_or_partial_never_usable(self):
        self.assertFalse(review_pass(None,False));self.assertFalse(review_pass({'reviewed':'no'},False))
        good={'reviewed':'yes',**{f:'pass' for f in ('problem','answer','solution','hint','teacherTip','language','brief_compliance')},'multiple_choice':'not_applicable'}
        self.assertTrue(review_pass(good,False));self.assertFalse(review_pass(good,True))
        self.assertFalse(review_pass({**good,'solution':'uncertain'},False))

if __name__=='__main__':unittest.main()

class RunnerIntegrationTests(unittest.TestCase):
    def test_resume_and_failed_attempt_are_not_regenerated(self):
        from benchmarks.mathcraft_v3 import runner
        meta=manifest('c-content','qwen-9b');meta['requests']=meta['requests'][:2]
        calls=[]
        class FakeRenderer:
            details={'test':True}
            def __init__(self,node):pass
            def render(self,a):return {'render_pass':True,'errors':[]}
            def close(self):pass
        class FakeBackend:
            details={'test':True}
            def __init__(self,*args):pass
            def generate(self,messages,seed,item):
                calls.append(item['id'])
                if item['id'].endswith('.en'):raise ValueError('recorded failure')
                return {'response':json.dumps(content()),'response_raw':json.dumps(content()),'finish_reason':'eos',
                        'final_response_status':'ok','generation_seconds':.01}
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/'run';lock=Path(folder)/'lock.json';lock.write_text('{}')
            with patch.dict('os.environ',{'SLURM_JOB_ID':'123'}),patch.object(runner,'manifest',return_value=meta),\
                 patch.object(runner,'Renderer',FakeRenderer),patch.object(runner,'TransformersBackend',FakeBackend),\
                 patch('benchmarks.mathcraft_v2.runner.software',return_value={}):
                runner.run('c-content','qwen-9b',folder,out,lock)
                result=runner.run('c-content','qwen-9b',folder,out,lock)
            self.assertEqual(len(calls),2);self.assertTrue(result['already_complete'])
            records=[json.loads(line) for line in (out/'records.jsonl').read_text().splitlines()]
            self.assertEqual(records[1]['status'],'error');self.assertFalse(records[1]['validated_output'])
            self.assertEqual(records[0]['assessment']['assembled']['questions'][0]['verification_expression'],None)
    def test_interrupted_start_is_preserved_as_failure(self):
        from benchmarks.mathcraft_v3 import runner
        from benchmarks.mathcraft.common import atomic_json
        meta=manifest('c-content','qwen-9b');meta['requests']=meta['requests'][:1]
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/'run';out.mkdir();lock=Path(folder)/'lock.json';lock.write_text('{}')
            frozen={**meta,'software':{}};atomic_json(out/'run.json',frozen)
            start={**meta['requests'][0],'manifest_sha256':digest(frozen),'session_id':'interrupted'}
            (out/'started.jsonl').write_text(json.dumps(start)+'\n')
            with patch.dict('os.environ',{'SLURM_JOB_ID':'123'}),patch.object(runner,'manifest',return_value=meta),patch.object(runner,'TransformersBackend') as backend:
                result=runner.run('c-content','qwen-9b',folder,out,lock)
            backend.assert_not_called();self.assertTrue(result['already_complete'])
            row=json.loads((out/'records.jsonl').read_text());self.assertEqual(row['finish_reason'],'interrupted')
    def test_slurm_guard_before_files_or_weights(self):
        from benchmarks.mathcraft_v3.runner import run
        with patch.dict('os.environ',{},clear=True),self.assertRaises(RuntimeError):run('c-content','qwen-9b','unused','unused','unused')

class MultilineChoiceTests(unittest.TestCase):
    def test_display_options_do_not_use_legacy_first_line_duplicate_check(self):
        c={**content(),'answer':'$$\n\\frac{1}{2}\n$$',
           'options':['$$\n\\frac{1}{2}\n$$','$$\n\\frac{1}{3}\n$$','$$\n\\frac{1}{4}\n$$','$$\n\\frac{1}{5}\n$$'],
           'correct_option_index':0}
        row={'id':item(True)['id'],'item':item(True),'response':json.dumps(c),'status':'ok','finish_reason':'eos','final_response_status':'ok'}
        score=evaluate(row,True)
        self.assertTrue(score['checks']['contract_pass'],score['checks']['contract_errors'])
        self.assertTrue(score['checks']['structured_options_validated'])
        self.assertIn('- A)\n\n  $$',score['assembled']['questions'][0]['prompt'])
    def test_supported_answer_must_match_selected_option(self):
        c={**content(),'options':['$1$','$2$','$3$','$4$'],'correct_option_index':0}
        with self.assertRaises(ValueError):assemble(json.dumps(c),item(True))

class ServerRequestTests(unittest.TestCase):
    def test_schema_is_only_request_change_between_d_arms(self):
        from benchmarks.mathcraft_v3.protocol import profile
        b=object.__new__(ServerBackend);b.key='qwen-9b';b.limits=manifest('d-plain','qwen-9b')['limits'];b.tokenizer=None
        captured=[]
        def fake(path,payload):
            captured.append(payload)
            return {'choices':[{'message':{'content':json.dumps(content())},'finish_reason':'stop'}],
                    'usage':{'prompt_tokens':100,'completion_tokens':50}}
        b._request=fake
        for stage in ('d-plain','d-schema'):
            b.stage=stage;b.generate(messages(item(),stage),seed(item()['id']),item())
        ordinary,constrained=captured;extra=constrained.pop('structured_outputs')
        self.assertEqual(ordinary,constrained);self.assertEqual(extra,{'json':schema(item())})
        self.assertEqual(ordinary['temperature'],profile('qwen-9b')['temperature'])
    def test_client_input_guard_prevents_submission(self):
        b=object.__new__(ServerBackend);b.key='qwen-9b';b.stage='d-plain';b.limits={'max_input_tokens':1}
        class Fake:
            def encode(self,messages):return [1,2]
        b.tokenizer=Fake();b._request=lambda *a:self.fail('Overlong prompt must not reach server')
        with self.assertRaises(ValueError):b.generate([],1,item())


class ReviewIntegrityTests(unittest.TestCase):
    def test_export_rejects_forged_record_hash(self):
        from benchmarks.mathcraft_v3.evaluation import load_evidence
        meta=manifest('c-content','qwen-9b');meta['requests']=meta['requests'][:1]
        row={**meta['requests'][0],'manifest_sha256':digest(meta)}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'evidence.json'
            path.write_text(json.dumps({'run':meta,'records':[row],'export':{'attempts_complete':True,'record_sha256':{}}}))
            with self.assertRaises(ValueError):load_evidence(path)
    def test_prepared_bank_refuses_unreviewed_content(self):
        from benchmarks.mathcraft_v3.bank import build
        with tempfile.TemporaryDirectory() as folder:
            with patch('benchmarks.mathcraft_v3.bank.read_reviews',return_value={'assistant':{},'teacher':{}}):
                with self.assertRaises(ValueError):build([],folder,Path(folder)/'bank')

class OptionalInferenceSmokeTests(unittest.TestCase):
    def test_real_cpu_sampling_is_reproducible_without_thinking_boundary(self):
        import importlib.util
        if not importlib.util.find_spec('torch') or not importlib.util.find_spec('transformers'):
            self.skipTest('Run in the existing mathcraft-bench-venv for CPU inference smoke tests')
        import torch
        from types import SimpleNamespace
        from transformers import GPT2Config,GPT2LMHeadModel
        from benchmarks.mathcraft_v3.backend import TransformersBackend
        from benchmarks.mathcraft_v3.protocol import profile
        b=object.__new__(TransformersBackend);b.torch=torch;b.count=0;b.sync=lambda:None
        b.profile=profile('qwen-9b');b.limits={'max_input_tokens':4096,'max_new_tokens':8,'timeout_seconds':20}
        b.model=GPT2LMHeadModel(GPT2Config(vocab_size=16,n_layer=1,n_head=1,n_embd=16,bos_token_id=1,eos_token_id=2)).eval()
        b.tokenizer=SimpleNamespace(encode=lambda chat:[1,4,7],split=lambda tokens,eos:{'response_raw':'CPU fixture','response':'CPU fixture','reasoning_tokens':None,'final_output_tokens':len(tokens),'final_response_status':'ok'})
        a=b.generate([],1234,item());c=b.generate([],1234,item())
        self.assertEqual(a['generated_token_ids'],c['generated_token_ids']);self.assertGreater(a['output_tokens'],0)
        self.assertLessEqual(a['output_tokens'],8);self.assertEqual(a['gpu_seconds'],0)
    def test_all_pinned_tokenizers_accept_a_and_c_input_limits(self):
        import importlib.util
        if not importlib.util.find_spec('transformers'):self.skipTest('Transformers unavailable in this Python')
        from benchmarks.mathcraft_v3.protocol import MODELS,REPO
        cache=REPO/'benchmarks/mathcraft/cache/tokenizers'
        if any(not (cache/key/'mathcraft-stage.json').exists() for key in MODELS):self.skipTest('Pinned local tokenizers unavailable')
        for key in MODELS:
            t=Tokenizer(cache/key,MODELS[key])
            for stage in ('a-no-thinking','c-content') if key.startswith('qwen') else ('c-content',):
                for i in v2.items():
                    ids=t.encode(messages(i,stage));self.assertGreater(len(ids),0);self.assertLessEqual(len(ids),4096)
                    if key.startswith('qwen'):
                        self.assertFalse(t.tokenizer.decode(ids,skip_special_tokens=False).endswith('<think>\n'))

class ReportingTests(unittest.TestCase):
    def test_missing_latency_is_reported_and_math_failure_blocks_usability(self):
        from benchmarks.mathcraft_v3 import evaluation
        from benchmarks.mathcraft_v3.protocol import DIMENSIONS
        meta=manifest('c-content','qwen-9b');mh=digest(meta);rows=[];reviews={'assistant':{},'teacher':{}}
        for n,req in enumerate(meta['requests']):
            c=content()
            if req['item']['brief']['format']=='Multiple Choice':c.update(options=['$7$','$8$','$9$','$10$'],correct_option_index=0)
            if n==0:c['answer']='$9$'
            row={**req,'model_key':'qwen-9b','manifest_sha256':mh,'response':json.dumps(c),'status':'ok','finish_reason':'eos',
                 'final_response_status':'ok','renderer':{'render_pass':True},'end_to_end_seconds':None if n==1 else 10,'temperature_state':'warm'}
            rows.append(row)
            for role in reviews:
                reviews[role][(mh,req['base_seed'],req['id'])]={'reviewed':'yes',**{d:'pass' for d in DIMENSIONS},
                    'multiple_choice':'pass' if req['item']['brief']['format']=='Multiple Choice' else 'not_applicable'}
        d={'run':meta,'records':rows,'sessions':[]}
        with tempfile.TemporaryDirectory() as folder,patch.object(evaluation,'load_evidence',return_value=d),patch.object(evaluation,'read_reviews',return_value=reviews),patch.object(evaluation,'write_report'):
            report=evaluation.summarize(['fixture'],folder)
        model=report['models'][0]
        self.assertEqual(model['unmeasured_attempts'],1);self.assertFalse(model['latency_measurements_complete']);self.assertNotIn('warm_latency_target_met',model)
        self.assertEqual(model['joint_review_pass'],23);self.assertFalse(model['confirmation_complete'])
        self.assertEqual(report['latency_analysis'],{'mode':'descriptive','pass_fail_thresholds':None})
        self.assertNotIn('latency_target',report)
        self.assertNotIn('joint_reviewed_validated_under_30s',model)
        for row in rows:row['end_to_end_seconds']=600
        with tempfile.TemporaryDirectory() as folder,patch.object(evaluation,'load_evidence',return_value=d),patch.object(evaluation,'read_reviews',return_value=reviews),patch.object(evaluation,'write_report'):
            slow=evaluation.summarize(['fixture'],folder)['models'][0]
        self.assertEqual(slow['latency']['warm']['median'],600)
        self.assertTrue(slow['latency_measurements_complete'])
        self.assertEqual(slow['joint_review_pass'],model['joint_review_pass'])
        self.assertEqual(slow['joint_reviewed_warm_latency']['median'],600)

class ClosedThinkingLeakTests(unittest.TestCase):
    def test_closed_reasoning_cannot_be_stripped_into_final_candidate(self):
        t=object.__new__(Tokenizer)
        class Fake:
            def decode(self,tokens,skip_special_tokens=False):
                return 'reasoning {}' if skip_special_tokens else '<think>reasoning</think>{}'
        t.tokenizer=Fake()
        self.assertEqual(t.split([1],[2])['final_response_status'],'thinking_leak')


class ObservationalProtocolTests(unittest.TestCase):
    def test_manifest_has_descriptive_latency_and_no_acceptance_thresholds(self):
        meta=manifest('a-no-thinking','qwen-9b')
        self.assertEqual(meta['latency_analysis'],{'mode':'descriptive','pass_fail_thresholds':None})
        self.assertNotIn('latency_target_seconds',meta)
        self.assertEqual(meta['limits']['timeout_seconds'],900)
        self.assertEqual(meta['limits']['max_new_tokens'],8192)
