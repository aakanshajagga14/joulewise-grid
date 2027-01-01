"""Exercise the remote job boundaries without fetching a PDF."""
import unittest
from unittest.mock import patch

from benchmarks import run
from benchmarks.review import assess_extraction, read, score


class BenchmarkTests(unittest.TestCase):
    def test_reviewed_snapshot(self):
        result = score(read('wr50.csv'), read('wr51.csv'))
        self.assertEqual((result['blocks'], result['scored'], result['unresolved']), (13, 6, 7))
        self.assertEqual((result['mae_days'], result['scored_mw'], result['total_mw']), (14, 5100, 7260.8))
        self.assertEqual((result['late'], result['revised'], result['conditional']), (4, 6, 1))

    def test_parse_coverage_is_distinct_from_outcome_coverage(self):
        r = dict(application_id='010', mw='76.8', event_date='2026-03-31', station='A')
        candidate = dict(r, kind='schedule', mw=None)
        metrics = assess_extraction([r], [candidate, dict(r, kind='effective')])
        self.assertEqual((metrics['matched_id_date'], metrics['exact_with_mw_station']), (1, 0))
        self.assertEqual(assess_extraction([r], [dict(candidate, mw=76.8)])['exact_with_mw_station'], 1)

    @patch('benchmarks.run.download', return_value=b'unexpected')
    def test_source_change(self, _):
        with self.assertRaisesRegex(ValueError, 'Source bytes changed'):
            run.fetch(run.WR[50])

    @patch('benchmarks.run.discover', return_value=run.Source('cea', '2026-12', 'unused'))
    @patch('benchmarks.run.download', side_effect=OSError())
    def test_no_newer_report_substitution(self, download, discover):
        with self.assertRaisesRegex(ValueError, 'November 2026'):
            run.fetch(run.PINNED['cea'])
        download.assert_called_once()
        discover.assert_called_once()

    @patch('benchmarks.run.parse')
    @patch('benchmarks.run.fetch', return_value=([], {'source': 'https://example.com'}))
    def test_review_queue(self, fetch, parse):
        prior = read('wr51.csv')
        parse.return_value = [dict(r, page=3) for r in prior if r['kind'] != 'conditional']
        result, _ = run.follow_up(52)
        self.assertEqual(len(result['candidates']), 6)
        self.assertEqual(len(result['unmatched']), 1)
        self.assertTrue(all(r['kind'] == 'schedule' for r in result['candidates']))
