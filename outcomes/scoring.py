"""Paired forecasts from dated CTUIL evidence, restricted to one observation per application."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
import json, csv, os, re


def key(station):
    x=re.sub(r'[^a-z0-9]','',station.lower())
    return re.sub(r'(poolingstation|pgcil|ps|ss|pg)$','',x)


def load_seen():
    with open('benchmarks/wr50.csv',encoding='utf8') as f:
        return {r['application_id'] for r in csv.DictReader(f)}


def same(row, base):
    return row['mw']==base['mw'] and row['region']==base['region'] and key(row['station'])==key(base['station'])


def records(data):
    bucket=defaultdict(lambda:defaultdict(list))
    notes=[]
    for doc in data:
        if doc.get('upload','9999')>'2026-11-30':
            continue
        for r in doc['rows']:
            x=dict(r,issued=doc['upload'],edition=doc.get('label',''),ref=doc['url']+'#page='+str(r['page']))
            if doc['kind']=='jcc':
                notes.append(x)
            else:
                bucket[r['app']][doc['kind']].append(x)
    for r in notes:
        if len(r['ids'])==1 and r['event']<=r['issued'] and r.get('mw') and r.get('region'):
            bucket[r['ids'][0]]['letter'].append(r)
    return bucket


def build(data,seen):
    out=[]
    for app, h in sorted(records(data).items()):
        options=sorted(h['forecast'],key=lambda x:x['issued'])
        eligible=[x for x in options if x['event']<='2026-08-31' and
                  7<=(date.fromisoformat(x['event'])-date.fromisoformat(x['issued'])).days<=180]
        if not eligible:
            continue
        base=eligible[0]
        issued=base['issued']
        if any((not same(x,base) or x['event']!=base['event']) for x in options if x['issued']==issued):
            continue
        if any(r['issued']<=issued and r['status']=='effective' for r in h['register']):
            continue
        known=app in seen or app in {'2200000142','2200000039','2200000030','1200003122','1200002483','1200002501','1200002359','1200002676','1200002471','1200003586','1200003587','1200003843','1200002428'} or base['station'].startswith(('fatehgarh','gadag'))
        cohort='known' if known else 'test' if issued>='2026-01-01' else 'earlier'
        target=date.fromisoformat(base['event'])
        pred=target+timedelta(days=30)
        row=dict(app=app,region=base['region'],station=base['station'],mw=base['mw'],cohort=cohort,
                 issued=issued,official=target.isoformat(),challenger=pred.isoformat(),
                 forecast=base['ref'],status_first_observed='',prior_negative='',method='',state='unresolved',status_ref='',date_ref='',actual='',
                 official_error=None,challenger_error=None)
        out.append(row)
        positive=sorted((x for x in h['register'] if same(x,base) and x['issued']>issued
                         and x['status']=='effective' and x.get('asof','9999')>issued),key=lambda x:x['issued'])
        if not positive:
            continue
        first=positive[0]
        row.update(state='status_only',status_ref=first['ref'])
        row['status_first_observed']=first['issued']
        prior=[x.get('asof','') for x in h['register'] if same(x,base) and x['status']=='noteffective'
               and x.get('asof','')<first.get('asof','')]
        row['prior_negative']=max(prior,default='')
        if any(same(x,base) and x['status']=='noteffective' and x.get('asof','')>first.get('asof','9999')
               for x in h['register']):
            row['state']='status_conflict'
            continue
        audit=[r for r in h['audit'] if same(r,base) and r['status']=='effective' and r['event']<=min(r['issued'],r.get('asof','9999'))]
        # A letter has an ID but may refer to another tranche. Limit to stable capacities.
        stable=all(r['mw']==base['mw'] and r['region']==base['region'] for r in h['register']+h['forecast'])
        letters=[r for r in h['letter'] if r['region']==base['region'] and r['mw']==base['mw']
                 and (not r.get('station') or key(r['station'])==key(base['station']))]
        events=audit+(letters if stable else [])
        if not events:
            continue
        if len({r['event'] for r in events})!=1:
            row['state']='conflicting_dates'
            continue
        d=events[0]['event']
        if not issued<d<=min(first['issued'],'2026-11-30') or any(
                r['status']=='noteffective' and r.get('asof','')>=d and same(r,base)
                for r in h['register']):
            row['state']='timing_review'
            continue
        if first.get('asof','9999')<d:
            row['state']='timing_review'
            continue
        row['method']='compliance + register' if audit else 'minutes + register'
        actual=date.fromisoformat(d)
        row.update(state='matched',date_ref=events[0]['ref'],actual=d,
                   official_error=abs((actual-target).days),challenger_error=abs((actual-pred).days))
    return out


def metrics(rows):
    dated=[r for r in rows if r['state']=='matched']
    n=len(dated)
    sae=sum(r['official_error'] for r in dated)
    candidate=sum(r['challenger_error'] for r in dated)
    confirmed=[r for r in rows if r['status_ref'] and r['state']!='status_conflict']
    return dict(eligible=len(rows),effective_status=len(confirmed),
                status_transitions=sum(bool(r['prior_negative']) for r in confirmed),
                by_state=dict(Counter(r['state'] for r in rows)),dated=n,
                dated_mw=float(sum(Decimal(r['mw']) for r in dated)),
                dates=len({r['actual'] for r in dated}),stations=len({key(r['station']) for r in dated}),
                largest_shared_event=max(Counter((key(r['station']),r['actual']) for r in dated).values(),default=0),
                baseline=round(sae/n,2) if n else None, challenger=round(candidate/n,2) if n else None,
                relative_improvement=round(100*(sae-candidate)/sae,2) if sae else None,
                target_achieved=bool(n>=100 and sae>0 and 5*candidate<=4*sae))


def report(data, output):
    rows=build(data,load_seen())
    all_metrics={'all':metrics(rows)}
    all_metrics.update({group:metrics([r for r in rows if r['cohort']==group])
                        for group in ('earlier','known','test')})
    messages=['## Connection history · official dates vs a 30-day buffer','',
              '| Sample | Eligible | Effective status | Exact dates | Official MAE | Buffer MAE | Gain (%) |',
              '|---|---:|---:|---:|---:|---:|---:|']
    for group,m in all_metrics.items():
        print('METRIC',group,json.dumps(m))
        messages.append(('| '+group+' | {eligible} | {effective_status} | {dated} | {baseline} | {challenger} | {relative_improvement} |').format(**m).replace('None','n/a'))
    test=all_metrics['test']
    messages+=['', 'Held-out target met' if test['target_achieved'] else 'Held-out target not met.',
               '', 'Only the test row evaluates the target. The unit is one application. Lower MAE in days is better. A negative gain means the buffer did worse.',
               '', 'Dates require a matched Effective status and separate dated evidence. Register-only outcomes are never imputed. Missing outcomes and shared station events limit interpretation.',
               '', f"The test includes {test['stations']} stations and {test['dates']} distinct effective dates. This is a retrospective machine cross-check. See the evidence links in cases.csv."]
    body='\n'.join(messages)+'\n'
    (output/'summary.md').write_text(body,encoding='utf-8')
    (output/'metrics.json').write_text(json.dumps(all_metrics,indent=2))
    if rows:
        with (output/'cases.csv').open('w',encoding='utf-8',newline='') as fp:
            writer=csv.DictWriter(fp,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as fp:
            fp.write(body)
    if not rows:
        raise ValueError('No eligible historical forecasts')
