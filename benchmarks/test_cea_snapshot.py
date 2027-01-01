import unittest

from benchmarks.cea_snapshot import snapshot, summarize


class ProjectSnapshotTests(unittest.TestCase):
    cover = (1, 'Under Construction Tariff Based Competitive Bidding November, 2026')
    header = 'No. of Projects  2'
    one = '1  Scheme Alpha  PGCIL  1,234  May-24 Nov-26 Mar - 27'
    component = '  400 kV D/C line   PGCIL  50  May-24 Nov-26 Apr - 27'
    two = '2 Scheme Beta Other 789 Jun-24 Dec-26 Dec - 27'

    def read(self, rows, edition='2026-11'):
        return snapshot([self.cover, (3, self.header + '\n' + '\n'.join(rows))], edition)

    def test_components_and_time_boundary(self):
        data = self.read([self.one, self.component, self.two])
        self.assertEqual([r['shift_months'] for r in data['projects']], [4, 12])
        self.assertEqual(data['all_projects']['median_later'], 8)
        self.assertEqual(data['originally_due_after_report_month']['n'], 1)
        self.assertEqual(data['all_projects']['twelve_plus'], 1)

    def test_layout_changes_fail_closed(self):
        for pair in [[self.one], [self.two, self.one], [self.one, self.one],
                     [self.one, self.two.replace('Dec - 27', '')],
                     [self.one, self.two.replace('Jun-24', 'Jun-28')]]:
            with self.subTest(rows=pair), self.assertRaises(ValueError):
                self.read(pair)
        with self.assertRaises(ValueError):
            self.read([self.one, self.two], '2026-10')

    def test_no_later_dates(self):
        result = summarize([{'shift_months': 0}, {'shift_months': -1}])
        self.assertEqual(result['unchanged'], 1)
        self.assertEqual(result['earlier'], 1)
        self.assertIsNone(result['median_later'])
        self.assertEqual(summarize([])['n'], 0)
