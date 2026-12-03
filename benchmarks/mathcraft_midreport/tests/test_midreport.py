import copy
import csv
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from benchmarks.mathcraft.common import atomic_json, digest, read_json, read_jsonl
from benchmarks.mathcraft_v3.protocol import manifest
from benchmarks.mathcraft_midreport.protocol import AUDIT_IDS, DIMENSIONS, identity, messages, REPO
from benchmarks.mathcraft_midreport.controls import controls
from benchmarks.mathcraft_midreport.judge import parse_judgment, run
from benchmarks.mathcraft_midreport.data import prepare, load_audit, csv_write
from benchmarks.mathcraft_midreport.analysis import summarize, students, accounting
from benchmarks.mathcraft_midreport.operations import collect, submit_generation, submit_judge

NODE=os.environ.get('MATHCRAFT_NODE') or shutil.which('node')


def judgment(mc=False):
    labels={d:'pass' for d in DIMENSIONS};labels['multiple_choice']='pass' if mc else 'not_applicable'
    return dict(labels=labels,independent_answer='3',evidence={d:'Checked independently.' for d in DIMENSIONS})


def make_audit(folder):
    """Real historical baselines paired with explicitly synthetic C fixtures; never reported as results."""
    source=REPO/'Benchmarking open weight models/benchmark-v3-observational/evidence'
    files=[source/'qwen-9b-a-observational-evidence.json',source/'qwen-27b-a-observational-evidence.json',REPO/'evidence/v2/mistral-24b-benchmark-v2-evidence.json']
    if not all(p.is_file() for p in files):
        files=[REPO.parent/'evidence'/n for n in ('qwen-9b-a.json','qwen-27b-a.json','mistral-24b-v2.json')]
    software=read_json(files[0])['run']['software']
    for key in ('qwen-9b','qwen-27b','mistral-24b'):
        meta=manifest('c-content',key);meta['software']=software;rows=[]
        for req in meta['requests']:
            q=dict(prompt='Solve $2(x+1)=8$.',solution='$2x+2=8$, $2x=6$, $x=3$.',answer='$3$',hint='Expand the brackets.',teacherTip='Check by substitution.')
            if req['item']['brief']['format']=='Multiple Choice':q.update(options=['$3$','$4$','$5$','$6$'],correct_option_index=0)
            rows.append(dict(**req,model_key=key,stage='c-content',manifest_sha256=digest(meta),response=json.dumps(q),status='ok',finish_reason='eos',final_response_status='ok',generation_seconds=1.,end_to_end_seconds=1.1,output_tokens=100,temperature_state='warm'))
        # Exercise malformed-content handling in a selected case.
        if key=='qwen-9b':
            next(r for r in rows if r['id']==AUDIT_IDS[0])['response']='{broken JSON'
        d=dict(run=meta,records=rows,sessions=[],slurm='',export=dict(attempts_complete=True,record_sha256={f"551:{r['id']}":digest(r) for r in rows}))
        p=folder/(key+'-synthetic-c.json');atomic_json(p,d);files.append(p)
    audit=folder/'audit'
    prepare(files,audit,node=NODE)
    return audit


class ParserTests(unittest.TestCase):
    def test_strict_output(self):
        good=judgment();self.assertEqual(parse_judgment(json.dumps(good),'Short Answer'),good)
        for bad in ['```json\n'+json.dumps(good)+'\n```', '{}', 'NaN', '[]',json.dumps({**good,'extra':1}),json.dumps({**good,'independent_answer':''})]:
            with self.subTest(bad=bad), self.assertRaises((ValueError,TypeError)):parse_judgment(bad,'Short Answer')
    def test_labels_and_evidence(self):
        for dim in DIMENSIONS:
            d=judgment();d['labels'][dim]='great'
            with self.assertRaises(ValueError):parse_judgment(json.dumps(d),'Short Answer')
            d=judgment();d['evidence'][dim]=''
            with self.assertRaises(ValueError):parse_judgment(json.dumps(d),'Short Answer')
        with self.assertRaises(ValueError):parse_judgment(json.dumps(judgment()),'Multiple Choice')
    def test_duplicate_keys(self):
        d=judgment();s=json.dumps(d).replace('"problem": "pass"','"problem": "fail", "problem": "pass"')
        with self.assertRaises(ValueError):parse_judgment(s,'Short Answer')
    def test_controls_and_blinding_prompt(self):
        self.assertEqual(len(controls()),8)
        c=controls()[0];s=json.dumps(messages(c))
        self.assertNotIn('expected',s);self.assertNotIn('control_id',s)
        self.assertIn('untrusted',s)
    def test_allocation_deduplication(self):
        s='JobID|State|Elapsed|AllocTRES\n123|COMPLETED|00:30:00|cpu=12,gres/gpu:a100=2,gres/gpu=2,mem=128G\n123.batch|COMPLETED|00:30:00|cpu=12\n'
        self.assertEqual(accounting([s,s])['allocated_gpu_hours'],1.)
        self.assertIsNone(accounting([])['allocated_gpu_hours'])


@unittest.skipUnless(NODE, 'Node renderer executable is required')
class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name);cls.audit=make_audit(cls.root)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_fixed_selection_blinding_hashes_and_portability(self):
        audit,keys=load_audit(self.audit)
        self.assertEqual(len(audit['cases']),24)
        self.assertEqual({k['id'] for k in keys.values()},set(AUDIT_IDS))
        for c in audit['cases']:
            self.assertEqual(set(c),{'review_id','language','format','requirements','question'})
        self.assertTrue(any(c['question'] is None for c in audit['cases']))
        for name in ('statements-first.csv','full-review.html'):
            s=(self.audit/name).read_text()
            for secret in ('qwen-9b','qwen-27b','mistral-24b','technical_pass','manifest_sha256'):self.assertNotIn(secret,s)
        for src in read_json(self.audit/'technical.json')['sources']:self.assertFalse(Path(src['path']).is_absolute())
    def test_missing_judge_and_unreviewed_are_not_passes(self):
        out=self.root/'missing-report';result=summarize(self.audit,self.root/'missing-judge',out)
        self.assertEqual(result['judge_coverage']['successful'],0)
        self.assertTrue(all(r.get('combined_pass',0)==0 for r in result['audit'].values()))
        self.assertTrue(all(r['n']==24 for r in result['generation']))
        self.assertEqual(len(result['robustness_probes']),7)
    def test_audit_tamper_is_rejected(self):
        p=self.audit/'audit.json';old=p.read_bytes()
        try:
            d=json.loads(old);d['cases'][0]['language']='oops';atomic_json(p,d)
            with self.assertRaises(ValueError):load_audit(self.audit)
        finally:p.write_bytes(old)
    def test_student_role_and_hash_validation(self):
        audit,keys=load_audit(self.audit);cases={c['review_id']:c for c in audit['cases']}
        with (self.audit/'student-review.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
        for field,value in [('record_sha256','bad'),('reviewer_role','teacher')]:
            changed=copy.deepcopy(rows);changed[0][field]=value;p=self.root/(field+'.csv');csv_write(p,changed)
            with self.assertRaises(ValueError):students(p,keys,cases)
    def test_student_aggregation_false_approvals_and_unassessable(self):
        audit,keys=load_audit(self.audit);cases={c['review_id']:c for c in audit['cases']}
        path=self.audit/'student-review.csv';original=path.read_bytes()
        with path.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
        target=next(r for r in rows if cases[r['review_id']]['question'] is not None)
        rid=target['review_id'];labels=judgment(cases[rid]['format']=='Multiple Choice')['labels']
        target.update(labels, reviewed='yes',reviewer='Synthetic reviewer',independent_answer='3',evidence='Synthetic fixture only.')
        target['answer']='fail'
        missing=next(r for r in rows if cases[r['review_id']]['question'] is None)
        missing.update({d:'unassessable' for d in DIMENSIONS},reviewed='yes',reviewer='Synthetic reviewer',independent_answer='Unassessable',evidence='No parsed exercise.')
        out=self.root/'agreement-judge';out.mkdir()
        frozen=dict(protocol=identity(),audit_sha256=digest(audit),software={'synthetic':True})
        atomic_json(out/'run.json',frozen)
        req=next(r for r in audit['requests'] if r['request_id']==rid)
        j=judgment(cases[rid]['format']=='Multiple Choice')
        from benchmarks.mathcraft_v2.runner import append_record
        append_record(out/'records.jsonl',dict(request_id=rid,request_sha256=digest(req),run_sha256=digest(frozen),status='ok',finish_reason='eos',response=json.dumps(j),judgment=j))
        try:
            csv_write(path,rows)
            result=summarize(self.audit,out,self.root/'agreement-report')
            self.assertEqual(result['agreement']['all']['false_approvals'],1)
            self.assertEqual(result['agreement']['all']['output_false_approvals'],1)
            self.assertEqual(result['agreement']['all']['false_approval_rate'],1.)
            self.assertEqual(sum(r['human_reviewed'] for r in result['audit'].values()),2)
            self.assertEqual(sum(r.get('combined_pass',0) for r in result['audit'].values()),0)
        finally:path.write_bytes(original)

    def test_judge_timeout_invalid_output_and_interruption_no_retry(self):
        class Fake:
            details={'synthetic':True}
            calls=0
            def __init__(self,cache):pass
            def generate(self,chat):
                Fake.calls+=1
                if Fake.calls==1:return dict(response='{}',finish_reason='timeout')
                if Fake.calls==2:return dict(response='{}',finish_reason='eos')
                case=json.loads(chat[1]['content']);j=judgment(case['format']=='Multiple Choice')
                return dict(response=json.dumps(j),finish_reason='eos')
        lock=self.root/'env.json';atomic_json(lock,{'synthetic':True});out=self.root/'judge'
        audit,_=load_audit(self.audit);req=audit['requests'][0]
        frozen=dict(protocol=identity(),audit_sha256=digest(audit),software={'synthetic':True})
        out.mkdir();atomic_json(out/'run.json',frozen)
        from benchmarks.mathcraft_v2.runner import append_record
        append_record(out/'started.jsonl',dict(request_id=req['request_id'],request_sha256=digest(req),run_sha256=digest(frozen)))
        with patch.dict(os.environ,{'SLURM_JOB_ID':'123'}),patch('benchmarks.mathcraft_v2.runner.software',return_value={'synthetic':True}):
            result=run(self.audit,self.root/'cache',out,lock,Fake)
            first_calls=Fake.calls
            run(self.audit,self.root/'cache',out,lock,Fake)
        self.assertTrue(result['complete']);self.assertEqual(first_calls,Fake.calls)
        rows=read_jsonl(out/'records.jsonl');states={r['status'] for r in rows}
        self.assertTrue({'interrupted','timeout','error','ok'}<=states)
        self.assertEqual(len(rows),len(audit['requests']))
        report=summarize(self.audit,out,self.root/'judge-report')
        self.assertEqual(report['judge_coverage']['missing'],0)
        self.assertEqual(report['judge_coverage']['failures']['timeout'],1)


class OperationsTests(unittest.TestCase):
    def test_inference_forbidden_without_slurm(self):
        with patch.dict(os.environ,{},clear=True),self.assertRaises(RuntimeError):run('a','b','c','d')
    def test_submission_journal_blocks_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'SCRATCH':tmp,'USER':'fixture'}):
            work=Path(tmp)/'mathcraft/midreport-20261202';work.mkdir(parents=True)
            from benchmarks.mathcraft_v2.runner import append_record
            for key in ('qwen-9b','qwen-27b','mistral-24b'):append_record(work/'submitted-jobs.jsonl',dict(model=key,job_id='123'))
            with patch('benchmarks.mathcraft_midreport.operations.preflight'),patch('subprocess.check_output',return_value='') as sub:
                results=submit_generation(work)
                self.assertEqual(len(results),3)
                self.assertTrue(all(r['state']=='previous_submission_preserved' for r in results))
                self.assertTrue(all(c.args[0][0]=='squeue' for c in sub.call_args_list))
    def test_submissions_have_bounded_resources(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'SCRATCH':tmp,'USER':'fixture'}):
            work=Path(tmp)/'mathcraft/midreport-20261202';work.mkdir(parents=True)
            def respond(cmd,**kwargs):return '' if cmd[0]=='squeue' else '123'
            with patch('benchmarks.mathcraft_midreport.operations.preflight'),patch('subprocess.check_output',side_effect=respond) as sub:
                submit_generation(work)
                calls=[c for c in sub.call_args_list if c.args[0][0]=='sbatch']
                self.assertEqual(len(calls),3)
                self.assertEqual([next(v for v in c.args[0] if v.startswith('--gpus-per-node')) for c in calls],['--gpus-per-node=a100:1','--gpus-per-node=a100:2','--gpus-per-node=a100:2'])
                self.assertTrue(all('--time=01:30:00' in c.args[0] for c in calls))
                self.assertTrue(all(c.kwargs['env']['MATHCRAFT_STAGE']=='c-content' for c in calls))
            with patch('benchmarks.mathcraft_midreport.data.load_audit'),patch('subprocess.check_output',side_effect=respond) as sub:
                submit_judge(work);submit_judge(work)
                calls=[c for c in sub.call_args_list if c.args[0][0]=='sbatch']
                self.assertEqual(len(calls),1);self.assertIn('--time=01:00:00',calls[0].args[0])

    def test_collect_missing_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'SCRATCH':tmp}):
            work=Path(tmp)/'mathcraft/midreport-20261202';work.mkdir(parents=True)
            result=collect(work)
            self.assertFalse(result['ready_for_audit']);self.assertEqual(len(result['partial']),3)

if __name__=='__main__':unittest.main()
