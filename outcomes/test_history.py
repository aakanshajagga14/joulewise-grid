"""Synthetic source and linkage checks for the hosted replay."""
import unittest
from history import compact, day, layout, number
from scoring import build, metrics
from cells import clauses


def match(data):
    return build(data,set())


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

    def test_station_mismatch(self):
        data=sample()
        data[-1]['rows'][0]['station']='different'
        self.assertEqual(match(data)[0]['state'],'status_only')

    def test_later_revision_never_removes_original(self):
        items=sample([(('forecast','2026-04-15'),dict(mw='50',event='2026-07-01'))])
        self.assertEqual(match(items)[0]['official'],'2026-03-31')

    def test_report_unavailable_at_cutoff(self):
        data=sample()
        data[-1]['upload']='2026-12-01'
        self.assertEqual(match(data)[0]['state'],'status_only')

    def test_unconfirmed_mw(self):
        data=sample()[:-1]
        data.append(dict(kind='jcc',upload='2026-07-01',url='https://ctuil.in/letter.pdf',
                         rows=[dict(ids=['0123456789'],region='WR',page=3,event='2026-04-30')]))
        self.assertEqual(match(data)[0]['state'],'status_only')

    def test_language(self):
        for text, expected in [('CTU has made effective the Connectivity for 600MW w.e.f. 02.01.2026','600'),
                               ('65MW: made effective w.e.f. 02.01.2026','65'),
                               ('Connectivity effective w.e.f. 02.01.2026','')]:
            self.assertEqual(list(clauses(text,day)),[(expected,'2026-01-02')])
        self.assertEqual(list(clauses('Proposed Connectivity effective from 03.02.2026',day)),[])

    def test_gates(self):
        r=match(sample())[0]
        self.assertEqual((r['official_error'],r['challenger_error']),(30,0))
        self.assertFalse(metrics([r])['target_achieved'])
        self.assertIsNone(metrics([])['relative_improvement'])
        r['official_error']=0
        self.assertIsNone(metrics([r])['relative_improvement'])
