"""Integration checks on genuine downloaded evidence, never fresh GPU inference."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from benchmarks.mathcraft.common import digest
from scripts import build_authoring_findings as findings

ROOT=Path(__file__).resolve().parents[2]

class RealEvidenceTests(unittest.TestCase):
    def temporary_report(self,p):
        target=p/'comparison';target.mkdir()
        shutil.copy2(findings.REPORT/'comparison.json',target/'comparison.json')
        (p/'output/validation/authoring-revision-v1').mkdir(parents=True)
        return target

    def test_real_conversations_tokens_and_denominators(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);target=self.temporary_report(p)
            with patch.object(findings,'REPORT',target),patch.object(findings,'REPO',p):result=findings.build()
            self.assertEqual(sum(v['actual_conversations_verified'] for v in result['verification']),75)
            self.assertEqual(sum(v['token_captures_verified'] for v in result['verification']),75)
            self.assertTrue(all(v['scored_wall_minutes']<60 for v in result['execution'].values()))
            with (target/'per-output.csv').open() as stream:
                import csv
                rows=list(csv.DictReader(stream))
            self.assertEqual(len(rows),75)
            self.assertEqual(len({(r['model'],r['task']) for r in rows}),75)

    def test_modified_parent_history_rejected_even_after_record_rehash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);download=p/'downloaded';shutil.copytree(findings.DOWNLOAD,download)
            path=download/'results/qwen-27b/evidence.json';bundle=json.loads(path.read_text())
            row=next(r for r in bundle['records'] if r['id']=='R02');row['messages'][-2]['content']='Substituted parent output'
            bundle['record_sha256']['R02']=digest(row);path.write_text(json.dumps(bundle))
            with patch.object(findings,'DOWNLOAD',download):
                with self.assertRaisesRegex(ValueError,'conversation'):findings.build()

    def test_predecode_capture_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);download=p/'downloaded';shutil.copytree(findings.DOWNLOAD,download)
            path=download/'results/mistral-24b/tokens/P01.json';row=json.loads(path.read_text());row['generated_token_ids'][0]+=1;path.write_text(json.dumps(row))
            with patch.object(findings,'DOWNLOAD',download):
                with self.assertRaisesRegex(ValueError,'token record'):findings.build()

    def test_statement_seal_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);audit=p/'audit';shutil.copytree(findings.AUDIT,audit)
            path=audit/'statement-stage-sealed.json';row=json.loads(path.read_text());row['answers'][0]['independent_answer']='Changed after exposure';path.write_text(json.dumps(row))
            with patch.object(findings,'AUDIT',audit):
                with self.assertRaisesRegex(ValueError,'Sealed'):findings.build()

if __name__=='__main__':unittest.main()
