"""Rebuild a narrow historical ledger in ephemeral GitHub Actions storage."""
import concurrent.futures as futures
import csv
import hashlib
import json
import os
import re
import subprocess
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote

from bs4 import BeautifulSoup
import requests
import pymupdf

BASE = 'https://www.ctuil.in/'
OUT = Path('results')
END = date(2026, 11, 30)
IST = timezone(timedelta(hours=5, minutes=30))
HEADERS = {'User-Agent': 'Joulewise-Grid/0.3 (+https://github.com/aakanshajagga14/joulewise-grid)'}
JCC = [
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


def layout(header, kind):
    def col(test):
        return next((i for i, name in enumerate(header) if test(name)), None)
    fields = dict(app=col(lambda x:'applicationid' in x), region=col(lambda x:x=='region'),
                  station=col(lambda x:'substation' in x))
    if kind=='audit':
        fields.update(mw=col(lambda x:'madeeffective' in x and 'mw' in x and 'tobemade' not in x[:15]),
                      event=col(lambda x:'madeeffective' in x and 'date' in x),
                      status=col(lambda x:'connectivitystatus' in x))
    else:
        fields.update(mw=col(lambda x:'connectivitymw' in x or 'presentconnectivity' in x))
        if kind=='forecast':
            fields['event']=col(lambda x:'expecteddate' in x and 'effective' in x)
        else:
            fields['status']=col(lambda x:'connectivitystatus' in x)
    return fields if None not in fields.values() else None


def monthly(raw,kind,label):
    rows=[]
    schemas={}
    stats=Counter()
    sample=''
    with pymupdf.open(stream=raw, filetype='pdf') as doc:
        for p,page in enumerate(doc,1):
            tables=page.find_tables(strategy='lines').tables
            for table in tables:
                content=table.extract()
                for i,row in enumerate(content,1):
                    values=[' '.join((s or '').split()) for s in row]
                    if any('applicationid' in compact(s) for s in values):
                        header=list(map(compact,values))
                        fields=layout(header,kind)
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
                    if not re.fullmatch(r'[0-9]{9,10}',key):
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
                    rows.append(dict(app=key,station=station,region=region,mw=mw,event=event,status=status,page=p,row=i))
        count=len(doc)
    if sample and not rows:
        print('SCHEMA',kind,label,sample)
    print('TABLE',kind,label,count,len(rows),dict(stats))
    return rows


def jcc(raw, label):
    rawtext = subprocess.run(['pdftotext','-layout','-','-'],input=raw,stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL,check=True,timeout=85).stdout.decode('utf8','replace')
    groups=[]
    lines=[]
    for p,text in enumerate(rawtext.split(chr(12)),1):
        for line in text.splitlines():
            if re.match(r'^\s{0,15}\d{1,3}[.)]?(?:\s{2,}|$)',line) and lines:
                groups.append(lines)
                lines=[]
            if line.strip():
                lines.append((p,line.rstrip()))
    groups.append(lines)
    dates=r'(\d{1,2}[./-]\d{1,2}[./-]20\d\d)'
    out=[]
    for group in groups:
        if not group or group[-1][0]-group[0][0]>4:
            continue
        width=max(len(s) for _,s in group)
        if width < 100:
            continue
        left=' '.join(s[:int(width*.34)].strip() for _,s in group)
        ids=set(re.findall(r'(?<!\d)([012]\d{8,9})(?!\d)',left))
        if not ids:
            continue
        hits=set()
        for frac in (0, .46, .56, .61, .66, .70, .74):
            col=' '.join(s[int(width*frac):].strip() for _,s in group).lower()
            col=' '.join(col.split())
            for match in re.finditer(r'(?:made\s+)?effective\s*(?:from|on|w\.?\s*e\.?\s*f\.?|with effect from)\s*[:.-]?\s*'+dates,col):
                before=col[max(0,match.start()-130):match.start()]
                if not re.search('connectivity|gna',before) or re.search(r'likely|proposed|tentative|to be |may be |shall be |would be |expected|interim|not ',before[-85:]):
                    continue
                if day(match[1]):
                    hits.add(day(match[1]))
        if len(hits)==1:
            out.append(dict(ids=sorted(ids),event=hits.pop(),page=group[0][0],last_page=group[-1][0]))
    print('MINUTES',label,len(out))
    return out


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
        rows=jcc(raw,label) if kind=='jcc' else monthly(raw,kind,label)
        return dict(kind=kind,label=label,url=url,sha256=hashlib.sha256(raw).hexdigest(),
                    upload=stamp.isoformat(),rows=rows)
    except Exception as exc:
        print('ERROR',kind,label,type(exc).__name__,url[:155],flush=True)
        return dict(kind=kind,label=label,url=url,failed=True,rows=[])


def collect():
    inputs=[]
    for kind,path in [('forecast','regenerators'),('register','gna2022updates'),('audit','Revocation')]:
        inputs.extend(index(kind,path))
    inputs.extend(('jcc',f[:12],urljoin(BASE,'uploads/ists_joint_coordination_meetings/minutes/'+f)) for f in JCC)
    inputs=list({item[2]:item for item in inputs}.values())
    print('SOURCE COUNT',len(inputs))
    with futures.ProcessPoolExecutor(max_workers=3) as pool:
        data=list(pool.map(load,inputs))
    return data


def evidence(data):
    forecasts=defaultdict(list)
    statuses=defaultdict(list)
    actuals=defaultdict(list)
    letters=[]
    for src in data:
        for row in src['rows']:
            obj=dict(row,upload=src['upload'],source=src['url']+'#page='+str(row['page']))
            if src['kind']=='jcc':
                letters.append(obj)
            else:
                mapping={'forecast':forecasts,'register':statuses,'audit':actuals}[src['kind']]
                mapping[row['app']].append(obj)
    print('UNIQUE',len(forecasts),len(statuses),len(actuals),len(letters))
    print('STATUS',Counter(r['status'] for records in statuses.values() for r in records))
    # One application per case. Exclude ambiguous MW histories and multiple date claims.
    for letter in letters:
        ids=set(letter['ids']) & (set(statuses)|set(forecasts))
        if len(ids)==1:
            app=ids.pop()
            if len(letter['ids'])==1 and letter['event']<=letter['upload']:
                actuals[app].append(dict(letter,app=app))
    print('DATED APPLICATIONS',len(actuals))
    return forecasts,statuses,actuals


def match(data):
    forecasts,statuses,actuals=evidence(data)
    pairs=[]
    for app,options in sorted(forecasts.items()):
        if len({(x['mw'],x['region'],x['station']) for x in options})!=1:
            continue
        options=sorted(options,key=lambda r:r['upload'])
        eligible=[r for r in options if 7<=(date.fromisoformat(r['event'])-date.fromisoformat(r['upload'])).days<=180 and r['event']<='2026-08-31']
        if not eligible:
            continue
        base=eligible[0]
        if len({r['event'] for r in options if r['upload']==base['upload']})!=1:
            continue
        ref=[r for r in statuses[app] if r['mw']==base['mw'] and r['region']==base['region']]
        if any(r['upload']<=base['upload'] and r['status']=='effective' for r in ref):
            continue
        pos=[r for r in ref if r['status']=='effective']
        obs=[r for r in actuals[app] if r.get('mw',base['mw'])==base['mw'] and r.get('region',base['region'])==base['region']]
        label='pending'
        actual=''
        if pos:
            label='status_only'
        if len({r['event'] for r in obs})==1:
            d=obs[0]['event']
            if base['upload']<d<=END.isoformat() and any(r['upload']>=d for r in pos):
                actual=d
                label='dated_match'
        pairs.append(dict(app=app,mw=base['mw'],station=base['station'],region=base['region'],
                          as_of=base['upload'],official=base['event'],label=label,actual=actual,
                          forecast_source=base['source'],events=obs,confirmed=pos[:1]))
    print('PAIRED',Counter(r['label'] for r in pairs))
    return pairs


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    data=collect()
    pairs=match(data)
    (OUT/'cases.json').write_text(json.dumps(pairs))
    (OUT/'sources.json').write_text(json.dumps([{k:v for k,v in d.items() if k!='rows'} for d in data]))
    (OUT/'observations.json').write_text(json.dumps(data,separators=(',',':')))
    if not pairs:
        raise SystemExit('No eligible cases')
