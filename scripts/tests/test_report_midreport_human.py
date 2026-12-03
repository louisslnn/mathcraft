"""Human-only reporting must not consume model judgments or impersonate reviewers."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks.mathcraft_midreport.data import csv_write
from benchmarks.mathcraft_midreport.protocol import DIMENSIONS
from benchmarks.mathcraft_midreport.tests.test_midreport import make_audit
from scripts.report_midreport_human import report


class HumanReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.audit = make_audit(cls.root)
        cls.original = (cls.audit / 'student-review.csv').read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def tearDown(self):
        (self.audit / 'student-review.csv').write_bytes(self.original)

    def complete(self):
        cases = {c['review_id']: c for c in json.loads((self.audit / 'audit.json').read_text())['cases']}
        with (self.audit / 'student-review.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            case = cases[row['review_id']]
            for dimension in DIMENSIONS:
                row[dimension] = ('unassessable' if case['question'] is None else
                                  'not_applicable' if dimension == 'multiple_choice' and case['format'] != 'Multiple Choice' else
                                  'uncertain')
            row.update(reviewed='yes', reviewer='Synthetic reviewer', independent_answer='Fixture only', evidence='Fixture only')
        csv_write(self.audit / 'student-review.csv', rows)
        return rows

    def test_blank_reviews_are_incomplete_and_no_model_is_loaded(self):
        with patch('benchmarks.mathcraft_midreport.judge.JudgeBackend.__init__', side_effect=AssertionError('Forbidden model load')):
            result = report(self.audit, self.root / 'blank-report')
        self.assertEqual(result['status'], 'incomplete human review')
        summary = json.loads((self.root / 'blank-report/summary.json').read_text())
        self.assertEqual(summary['review_coverage']['reviewed'], 0)
        self.assertNotIn('judge_coverage', summary)
        self.assertNotIn('judge', summary['allocation_by_phase'])
        self.assertEqual((self.audit / 'student-review.csv').read_bytes(), self.original)

    def test_completed_review_has_no_false_passes_or_judge_metrics(self):
        self.complete()
        result = report(self.audit, self.root / 'complete-report')
        self.assertEqual(result['status'], 'complete single-reviewer pilot')
        summary = json.loads((self.root / 'complete-report/summary.json').read_text())
        self.assertEqual(summary['review_coverage']['reviewed'], 24)
        self.assertEqual(sum(r.get('combined_pass', 0) for r in summary['audit'].values()), 0)
        self.assertNotIn('agreement', summary)
        self.assertNotIn('controls', summary)

    def test_different_reviewers_are_not_reported_as_one(self):
        rows = self.complete()
        rows[0]['reviewer'] = 'Another reviewer'
        csv_write(self.audit / 'student-review.csv', rows)
        with self.assertRaisesRegex(ValueError, 'one reviewer'):
            report(self.audit, self.root / 'multiple-report')


if __name__ == '__main__':
    unittest.main()
