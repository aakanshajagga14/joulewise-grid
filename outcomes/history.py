"""Rebuild a narrow historical ledger in ephemeral GitHub Actions storage."""
import concurrent.futures as futures
import calendar
from cells import grid, jcc_rows
from scoring import report
import hashlib
import os
import json
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import requests
import pymupdf

BASE = 'https://www.ctuil.in/'
OUT = Path('results')
END = date(2026, 11, 30)
IST = timezone(timedelta(hours=5, minutes=30))
HEADERS = {'User-Agent': 'Joulewise-Grid/0.3 (+https://github.com/aakanshajagga14/joulewise-grid)'}
JCC = [
    "174134339900Minutes%20of%2046th%20JCC%20meeting%20of%20WR.PDF",
    "173199138625Letter%20and%20Minutes%20of%2045th%20JCC%20meeting%20of%20WR.pdf",
    "174177726242Letter_MoM_32nd%20JCC_NR.pdf",
    "173190636867Letter%20and%20Minutes%20of%2031st%20JCC%20meeting%20of%20NR.pdf",
    "174791510571Letter%20and%20Minutes%20of%2049th%20JCC%20of%20SR.PDF",
    "174045926741Letter%20and%20Minutes%20of%2048th%20JCC%20of%20SR.PDF",
    "173199144234Letter%20and%20Minutes%20of%2047th%20JCC%20meeting%20of%20SR.pdf",
    "179241493513MoM_53rd%20JCC_WR.pdf",
    "178489915499MoM_52nd%20JCC_WR.pdf",
    "177695445167MoM_51st%20JCC_WR.pdf",
    "177078949838MoM_50th%20JCC_WR.pdf",
    "176476660495Minutes%20of%20Meeting_49th%20JCC_WR.pdf",
    "175747879327Minutes%20of%20Meeting_48th%20JCC_WR.PDF",
    "174920907487Letter_MOM_47th_JCC_WR.PDF",
    "17988085045340th%20NR%20JCC.pdf",
    "17924102191039th_JCC_MoM_NR.pdf",
    "17842090753338th_JCC_NR.pdf",
    "17769566045337th_JCC_MoM_NR.pdf",
    "177087568503MoM_36th_JCC_NR%20(1).pdf",
    "176361432771MoM_35th_JCC_meeting.pdf",
    "175697131748Letter_and_MoM_34th_JCC_NR.pdf",
    "174737114294Letter_MOM_33rd_JCC_NR.PDF",
    "179238800384Minutes%20of%2055th%20JCC%20of%20SR.pdf",
    "178480706716Letter%20and%20Minutes%20of%2054th%20JCC%20of%20SR.pdf",
    "177694959769Letter%20and%20Minutes%20of%2053rd%20JCC%20of%20SR.pdf",
    "177001327748Letter%20and%20Minutes%20of%2052nd%20JCC%20of%20SR.pdf",
    "176292752397Letter%20and%20Minutes%20of%2051st%20JCC%20of%20SR.pdf",
    "175498007847Letter%20and%20Minutes%20of%2050th%20JCC%20of%20SR.PDF"
]


def fetch(url):
    for attempt in range(3):
        p = urlsplit(url)
        if p.scheme != 'https' or p.netloc not in ('www.ctuil.in', 'ctuil.in'):
            raise ValueError('Non-CTUIL source')
        try:
            with requests.get(url, headers=HEADERS, timeout=(12, 50), stream=True,
                              allow_redirects=False) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers['location'])
                    continue
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 64 * 1024 * 1024:
                        raise ValueError('Size cap')
                return bytes(data)
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise ValueError('Too many redirects')


def index(kind, path, archive=True):
    soup = BeautifulSoup(fetch(urljoin(BASE, path)), 'html.parser')
    links = []
    for row in soup.select('table tr'):
        cells = row.find_all('td')
        files = [a['href'] for a in row.select('a[href]') if '.pdf' in a['href'].lower()]
        if not cells or not files:
            continue
        label = cells[2 if kind == 'audit' else 0].get_text(strip=True)
        url = urljoin(BASE, files[0])
        if '/uploads/' in url:
            links.append((kind, label, url))
    print('INDEX', kind, path, len(links))
    if archive:
        link = next((a.get('href') for a in soup.select('a[href]') if 'archive' in a.get_text().lower()
                     and 'archive' in a['href'].lower() and path.split('_')[0].lower() in a['href'].lower()), None)
        if link:
            links.extend(index(kind, link, False))
    return links


def compact(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())


def day(s):
    s = re.sub(r'\s+', '', s).replace('/', '-').replace('.', '-')
    for fmt in ('%d-%m-%Y','%d-%b-%y','%d-%m-%y','%d-%b-%Y'):
        try:
            d = datetime.strptime(s, fmt).date()
            if 2010 <= d.year < 2045:
                return d.isoformat()
        except ValueError:
            pass
    return ''


def number(s):
    v = re.sub(r'[,\s]', '', s)
    if re.fullmatch(r'\d+(?:\.\d+)?',v) and 0 < Decimal(v) <= 20000:
        return format(Decimal(v).normalize(),'f')
    return ''


def connectivity_alias(category, name):
    if not compact(category).startswith('deemedgna'):
        return ''
    ids=set(re.findall(r'\bConnectivity\s*:\s*(\d{9,13})\b',name,re.I))
    return ids.pop() if len(ids)==1 else ''


def layout(header, kind):
    def col(test):
        return next((i for i, name in enumerate(header) if test(name)), None)
    fields = dict(app=col(lambda x:'applicationid' in x), region=col(lambda x:x=='region'),
                  station=col(lambda x:'substation' in x))
    if kind=='audit':
        def observed(x):
            return ('madeeffective' in x and not x.split('madeeffective')[0].endswith('tobe')
                    and not any(word in x for word in ('expected','anticipated','proposed','likely')))
        def unique(test):
            indices=[i for i,x in enumerate(header) if test(x)]
            return indices[0] if len(indices)==1 else None
        fields.update(mw=unique(lambda x:observed(x) and 'mw' in x),
                      event=unique(lambda x:observed(x) and 'mw' not in x and
                                ('date' in x or x=='connectivitygnamadeeffectivetobemadeeffective')),
                      status=col(lambda x:'connectivitystatus' in x))
    else:
        fields.update(mw=col(lambda x:'connectivitymw' in x or 'presentconnectivity' in x or 'connectivitydeemedgna' in x))
        if kind=='forecast':
            fields['event']=col(lambda x:'expecteddate' in x and ('effective' in x or x=='expecteddate'))
        else:
            fields['status']=col(lambda x:x in ('connectivitystatus','status') or x.startswith(('statuseffectivenoteffective','statuseffectiveparteffective')))
    if kind=='register':
        category=col(lambda x:x=='category')
        name=col(lambda x:x in ('nameofapplicant','applicantname'))
        if category is not None and name is not None:
            fields.update(category=category,name=name)
    return fields if None not in fields.values() else None


def period(label, kind):
    if kind=='audit':
        return day(label)
    s=compact(label)
    for i,m in enumerate(calendar.month_abbr[1:],1):
        if s.startswith(m.lower()) and s[-2:].isdigit():
            yr=int(s[-2:])+2000
            return date(yr,i,calendar.monthrange(yr,i)[1]).isoformat()
    return ''


def monthly(raw,kind,label):
    rows=[]
    schemas={}
    stats=Counter()
    sample=''
    with pymupdf.open(stream=raw, filetype='pdf') as doc:
        for p,page in enumerate(doc,1):
            quick=grid(page)
            headers=[list(map(compact,row)) for row in quick[:4]
                     if any('applicationid' in compact(cell) for cell in row)]
            use_grid=bool(quick and (any(layout(h,kind) for h in headers) or
                                     (not headers and len(quick[0]) in schemas)))
            if use_grid:
                tables=[quick]
            elif kind=='audit' or p==1 or schemas or headers:
                tables=[t.extract() for t in page.find_tables(strategy='lines').tables]
            else:
                tables=[]
            for content in tables:
                for i,row in enumerate(content,1):
                    values=[' '.join((s or '').split()) for s in row]
                    if any('applicationid' in compact(s) for s in values):
                        header=list(map(compact,values))
                        fields=layout(header,kind)
                        schemas.pop(len(row),None)
                        if fields:
                            schemas[len(row)]=fields
                        elif not sample:
                            sample='|'.join(header)[:450]
                        continue
                    schema=schemas.get(len(row))
                    if not schema:
                        stats['unknown']+=1
                        continue
                    obj={k:values[v] for k,v in schema.items()}
                    key=re.sub(r'\s','',obj['app'])
                    if not re.fullmatch(r'[0-9]{9,13}',key):
                        stats['id']+=1
                        continue
                    station,region=compact(obj['station']),obj['region'].upper()
                    mw=number(obj['mw'])
                    event=day(obj['event']) if 'event' in obj else ''
                    status=compact(obj.get('status',''))
                    if kind=='audit' and status!='effective':
                        stats['not_actual']+=1
                        continue
                    if kind=='register' and status not in ('effective','noteffective'):
                        stats['other']+=1
                        continue
                    if not station or len(station)>90 or region not in ('NR','WR','ER','NER','SR') or not mw or (kind!='register' and not event):
                        stats['incomplete']+=1
                        continue
                    alias=connectivity_alias(obj.get('category',''),obj.get('name',''))
                    rows.append(dict(app=key,alias=alias,station=station,region=region,mw=mw,event=event,
                                     status=status,page=p,row=i,asof=period(label,kind)))
        count=len(doc)
    if sample and not rows:
        print('SCHEMA',kind,label,sample)
    print('TABLE',kind,label,count,len(rows),dict(stats))
    return rows


def load(item):
    kind,label,url=item
    try:
        token=re.search(r'/(1[6-8]\d{8})\d{1,3}',url)
        if not token:
            raise ValueError('Missing upload proxy')
        stamp=datetime.fromtimestamp(int(token[1]),IST).date()
        raw=fetch(url)
        if not raw.startswith(b'%PDF-'):
            raise ValueError('Wrong media type')
        if kind=='jcc':
            name=url.upper()
            region='NR' if label=='176361432771' else next(v for v in ('WR','NR','SR') if v in name.split('/')[-1])
            with pymupdf.open(stream=raw,filetype='pdf') as doc:
                rows,details=jcc_rows(doc,region,day)
                print('MINUTES',label,region,len(rows),details)
        else:
            rows=monthly(raw,kind,label)
        return dict(kind=kind,label=label,url=url,sha256=hashlib.sha256(raw).hexdigest(),
                    upload=stamp.isoformat(),rows=rows)
    except Exception as exc:
        print('ERROR',kind,label,type(exc).__name__,url[:155],flush=True)
        return dict(kind=kind,label=label,url=url,failed=True,rows=[])


def recover(root):
    # Restore only data from a validated run of this same workflow. Never execute artifact code.
    if not (root/'schema.txt').is_file() or (root/'schema.txt').read_text().strip()!='ctuil-observations-v1':
        raise ValueError('Incompatible snapshot. Start a fresh collection.')
    data=json.loads((root/'observations.json').read_text(encoding='utf-8'))
    if not data or len({doc['url'] for doc in data})!=len(data):
        raise ValueError('Empty or duplicate source list')
    missing=[]
    for i,doc in enumerate(data):
        url=urlsplit(doc['url'])
        if (url.scheme!='https' or url.netloc not in ('www.ctuil.in','ctuil.in') or
                not url.path.startswith('/uploads/') or doc['kind'] not in ('forecast','register','audit','jcc')):
            raise ValueError('Unexpected source')
        if doc.get('failed'):
            missing.append(i)
        elif not re.fullmatch('[0-9a-f]{64}',doc['sha256']):
            raise ValueError('Missing source digest')
    print('RESTORE',len(data)-len(missing),'reports, retrying',len(missing))
    for i in missing:
        doc=data[i]
        data[i]=load((doc['kind'],doc['label'],doc['url']))
    return data


def collect():
    inputs=[]
    for kind,path in [('forecast','regenerators'),('register','gna2022updates'),('audit','Revocation')]:
        inputs.extend(index(kind,path))
    inputs.extend(('jcc',f[:12],urljoin(BASE,'uploads/ists_joint_coordination_meetings/minutes/'+f)) for f in JCC)
    inputs=list({item[2]:item for item in inputs}.values())
    def include(item):
        kind,label,url=item
        t=re.search(r'/(1[6-8]\d{8})\d{1,3}',url)
        if not t:
            return False
        uploaded=datetime.fromtimestamp(int(t[1]),IST).date()
        if not date(2024,10,1)<=uploaded<=END:
            return False
        return kind=='jcc' or bool(period(label,kind))
    inputs=[item for item in inputs if include(item)]
    print('SOURCE COUNT',len(inputs))
    with futures.ProcessPoolExecutor(max_workers=3) as pool:
        data=list(pool.map(load,inputs))
    return data

if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    previous=os.getenv('PRIOR_RUN','')
    data=recover(Path('previous')) if previous else collect()
    failed=sum(bool(item.get('failed')) for item in data)
    print('FINAL DOWNLOAD FAILURES',failed)
    (OUT/'schema.txt').write_text('ctuil-observations-v1')
    if previous:
        (OUT/'replay.json').write_text(json.dumps(dict(parent=previous,failed=failed)))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as fp:
            fp.write(f"Source reports available: {len(data)-failed}/{len(data)}. Source download or parser failures: {failed}.\n\n")
            if previous:
                fp.write(f"Reused derived observations from run {previous}. Retried failed sources only.\n\n")
    for kind in ('forecast','register','audit','jcc'):
        src=[s for s in data if s['kind']==kind]
        print('COVERAGE',kind, len(src),'sources',sum(bool(s['rows']) for s in src),'usable',sum(len(s['rows']) for s in src),'rows')
    (OUT/'sources.json').write_text(json.dumps([{k:v for k,v in d.items() if k!='rows'}|{'count':len(d['rows'])} for d in data]))
    (OUT/'observations.json').write_text(json.dumps(data,separators=(',',':')))
    report(data,OUT)
