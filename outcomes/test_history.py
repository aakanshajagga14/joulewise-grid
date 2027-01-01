"""Synthetic source and linkage checks for the hosted replay."""
import unittest
from history import compact, day, layout, match, number


def sample(extra=()):
    def doc(kind, stamp, **changes):
        r=dict(app='0123456789', station='abc', mw='76.8', region='WR', page=1,
               event='', status='')
        r.update(changes)
        return dict(kind=kind, upload=stamp, url='https://ctuil.in/test.pdf',rows=[r])
    return [doc('forecast','2026-01-01',event='2026-03-31'),
            doc('register','2026-02-01',status='noteffective'),
            doc('register','2026-06-01',status='effective'),
            doc('audit','2026-06-30',status='effective',event='2026-04-30'),
            *[doc(*args,**kwargs) for args,kwargs in extra]]


class HistoryTests(unittest.TestCase):
    def test_date_and_decimal(self):
        self.assertEqual(day('27-Jun-26'),'2026-06-27')
        self.assertEqual(day('31.02.2026'),'')
        self.assertEqual(number('76.80'),'76.8')
        self.assertEqual(number('1,050.00'),'1050')
        self.assertEqual(number('0'),'')

    def test_headers(self):
        h=['Application ID', 'Region', 'Substation', 'Installed Capacity (MW)',
           'Connectivity (MW)', 'Expected date of connectivity/GNA to be made effective']
        self.assertEqual(layout(list(map(compact,h)),'forecast')['mw'],4)
        self.assertIsNone(layout(list(map(compact,h[:-1])),'forecast'))

    def test_status_is_not_a_date(self):
        a=match(sample()[:-1])[0]
        self.assertFalse(a['actual'])
        self.assertEqual(a['app'],'0123456789')

    def test_conflict(self):
        data=sample([(('audit','2026-07-01'),dict(status='effective',event='2026-05-02'))])
        self.assertFalse(match(data)[0]['actual'])

    def test_repeated_schedule(self):
        data=sample([(('forecast','2026-02-10'),dict(event='2026-04-15'))])
        self.assertEqual(match(data)[0]['official'],'2026-03-31')
        self.assertEqual(match(data)[0]['actual'],'2026-04-30')

    def test_wrong_mw(self):
        data=sample()
        data[-1]['rows'][0]['mw']='1000'
        self.assertFalse(match(data)[0]['actual'])

    def test_preexisting_effectiveness_excluded(self):
        data=sample([(('register','2025-12-31'),dict(status='effective'))])
        self.assertEqual(match(data),[])
