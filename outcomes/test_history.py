"""Synthetic source and linkage checks for the hosted replay."""
import unittest
from history import compact, day, layout, number, connectivity_alias
from scoring import build, metrics, key, records, transitions, alias_map
from cells import clauses, applicant_id, applicant_column


def match(data):
    return build(data,set())


def sample(extra=()):
    def doc(kind, stamp, **changes):
        r=dict(app='0123456789', station='abc', mw='76.8', region='WR', page=1,
               event='', status='', asof=stamp)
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


    def test_header_versions(self):
        cols=['applicationid','region','substation','connectivitymw']
        for header in ('status','statuseffectiveparteffectivetobemadeeffective'):
            self.assertEqual(layout(cols+[header],'register')['status'],4)
        cols=cols[:3]+['connectivitystatus','connectivitygnamadeeffectivetobemadeeffectivemw']
        date='dateofconnectivitygnamadeeffectivetobemadeeffective'
        self.assertEqual(layout(cols+[date],'audit')['event'],5)
        for dates in ([date,date],['expected'+date],['dateofconnectivitygnatobemadeeffective']):
            self.assertIsNone(layout(cols+dates,'audit'))

    def test_parent_and_secondary_ids(self):
        self.assertEqual(applicant_id('1200000001 (33 MW out of 60MW 1200000002)'),'1200000001')
        self.assertEqual(applicant_id('1200000001 LTA 1200000002'),'1200000001')
        self.assertEqual(applicant_id('1200000001 / 1200000002'),'')
        self.assertEqual(applicant_id('LTA 1200000002'),'')
        self.assertEqual(applicant_column(['1','ABC PS','Connectivity Appl No. 1200000001','50MW'],'SR'),2)

    def test_legacy_aliases(self):
        name='Connectivity: 123456789, LTA: 987654321'
        self.assertEqual(connectivity_alias('Deemed GNA to gen',name),'123456789')
        self.assertEqual(connectivity_alias('Main',name),'')
        self.assertEqual(connectivity_alias('Deemed GNA',name+' Connectivity: 123456788'),'')
        data=sample()
        data[1]['rows'][0]['alias']='123456789'
        self.assertEqual(alias_map(data),{'123456789':'0123456789'})
        data[2]['rows'][0].update(alias='123456789',app='0123456788')
        self.assertFalse(alias_map(data))

    def test_section_number(self):
        self.assertEqual(key('ABC PS (Sec-II)'),key('ABC (Sec-II)'))
        self.assertNotEqual(key('ABC PS (Sec-I)'),key('ABC (Sec-II)'))

    def test_status_boundaries(self):
        data=sample()[:3]
        data[1]['rows'][0]['asof']='2026-01-31'
        data[2]['rows'][0]['asof']='2026-05-31'
        data[2]['url']='https://ctuil.in/other.pdf'
        self.assertEqual(len(transitions(records(data))),1)
        self.assertFalse(match(data)[0]['actual'])
        data[1]['rows'][0]['station']='other'
        self.assertFalse(transitions(records(data)))

    def test_station_evidence(self):
        data=sample()[:-1]
        letter=dict(ids=['0123456789'],mw='76.8',region='WR',page=2,event='2026-04-30',station='')
        data.append(dict(kind='jcc',upload='2026-07-01',url='https://ctuil.in/letter.pdf',rows=[letter]))
        row=match(data)[0]
        self.assertEqual(row['state'],'station_review')
        self.assertFalse(row['actual'])
        letter['station']='abc'
        self.assertEqual(match(data)[0]['state'],'matched')

    def test_future_register_not_evidence(self):
        data=sample()
        data[2]['rows'][0]['asof']='2026-06-30'
        self.assertEqual(match(data)[0]['state'],'unresolved')
        self.assertEqual(metrics(match(data))['status_transitions'],0)

    def test_status_count_is_inventory_intersection(self):
        data=sample()
        self.assertEqual(metrics(match(data))['status_transitions'],0)
        data[2]['url']='https://ctuil.in/new_register.pdf'
        self.assertEqual(metrics(match(data))['status_transitions'],1)
        self.assertEqual(build(data,{'123456789'})[0]['cohort'],'known')
