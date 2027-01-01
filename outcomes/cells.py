"""Derive typed cells from PDF rulings. Keep only the fields needed for the study."""
import re
from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal


def grid(page, threshold=.50):
    vertical, horizontal = [], []
    def edge(x,y,X,Y):
        if abs(x-X)<1.4 and abs(y-Y)>2:
            vertical.append(((x+X)/2,min(y,Y),max(y,Y)))
        if abs(y-Y)<1.4 and abs(x-X)>2:
            horizontal.append(((y+Y)/2,min(x,X),max(x,X)))
    for path in page.get_cdrawings():
        for kind,*args in path['items']:
            if kind=='l':
                edge(*args[0],*args[1])
            if kind=='re':
                x,y,X,Y=args[0]
                edge(x,y,x,Y)
                edge(x,y,X,y)
                edge(X,y,X,Y)
                edge(x,Y,X,Y)
    def merge(edges):
        groups=[]
        for x,y,Y in sorted(edges):
            if not groups or x-groups[-1][0]>1.8:
                groups.append((x,[]))
            groups[-1][1].append((y,Y))
        length=[]
        for x,pieces in groups:
            end=-1000
            span=0
            for a,b in sorted(pieces):
                span+=max(0,b-max(a,end))
                end=max(end,b)
            length.append((x,span))
        high=max((s for _,s in length),default=0)
        return [x for x,s in length if s>=threshold*high]
    xs,ys=merge(vertical),merge(horizontal)
    if not (4<=len(xs)<=46 and 2<=len(ys)<=300):
        return []
    cells=[[[] for _ in xs[1:]] for _ in ys[1:]]
    for x,y,X,Y,word,*_ in page.get_text('words'):
        i=bisect_right(ys,(y+Y)/2)-1
        j=bisect_right(xs,(x+X)/2)-1
        if 0<=i<len(ys)-1 and 0<=j<len(xs)-1:
            cells[i][j].append((round(y,1),x,word))
    return [[' '.join(w for _,_,w in sorted(cell)) for cell in row] for row in cells]


def norm(x):
    return re.sub('[^a-z0-9]','',x.lower())


def cap(token):
    token=token.replace(',','')
    if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',token) and 0<Decimal(token)<=20000:
        return format(Decimal(token).normalize(),'f')
    return ''


def clauses(text, day):
    s=' '.join(text.lower().replace('–','-').split())
    stamp=r'(\d{1,2}[./-]\d{1,2}[./-]20\d{2})'
    wef=r'(?:w\s*\.?\s*e\s*\.?\s*f\.?|with effect from|from)\s*[:.-]?\s*'
    amount=r'([\d,]+(?:\.\d+)?)\s*mw\b'
    rules=[r'(?:has\s+)?made\s+effective\s+(?:the\s+)?connectivity\s*(?:\(\s*\d+\s*\))?\s*(?:under gna\s*)?(?:of|for)\s*'+amount+r'\s*'+wef,
           amount+r'\s*[:\-]?\s*(?:has been |is )?(?:made )?effective\s*'+wef,
           r'connectivity\s+(?:under\s+gna\s+)?(?:has been |is )?(?:made )?effective\s*'+wef]
    for i,rule in enumerate(rules):
        for m in re.finditer(rule+stamp,s):
            if re.search(r'(?:proposed|likely|expected|to be|shall be|would be|may be|not|will be)\s*$',s[max(0,m.start()-32):m.start()]):
                continue
            d=day(m.groups()[-1])
            if d:
                yield (cap(m[1]) if i<2 else '',d)


def applicant_id(text):
    # Ignore explicitly labelled parent references only after a primary ID.
    ids=r'(?<!\d)(\d{9,13})(?!\d)'
    parent=r'earlier\s*lta|previous\s*lta|\blta\s*[:\-]?\s*(?=\d{9})|\(\s*\d+(?:\.\d+)?\s*MW\s+out\s+of\b'
    primary=re.split(parent,text,flags=re.I)[0]
    found=set(re.findall(ids,primary))
    return found.pop() if len(found)==1 else ''


def applicant_column(row,region):
    if region=='SR' and 'connectivityappl' in norm(row[2]) and not re.search(r'\d{9}',row[1]):
        return 2
    return 2 if region=='NR' else 1


def jcc_rows(doc,region,day):
    # Each serial anchors a table row. Combine only consecutive continuation cells.
    last=None
    seen=[]
    details=defaultdict(int)
    for page in doc:
        p=page.number+1
        rows=grid(page,.38)
        for row in rows:
            if len(row)<6 or len(row)>16:
                continue
            if re.fullmatch(r'\s*\d{1,3}[.)]?\s*',row[0]):
                last=[p,p,row]
                seen.append(last)
            elif (not row[0].strip() and last and len(last[2])==len(row)
                  and p<=last[1]+1 and p-last[0]<=3):
                last[2]=[a+' '+b for a,b in zip(last[2],row)]
                last[1]=p
    output=[]
    for first,end,row in seen:
        details['rows']+=1
        if not any('effective' in s.lower() for s in row):
            continue
        details['text']+=1
        applicant=applicant_column(row,region)
        identifier=applicant_id(row[applicant])
        if not identifier:
            continue
        details['id']+=1
        quantity=row[applicant+1].strip().lower()
        m=re.match(r'^([\d,]+(?:\.\d+)?)\s*(?:mw\b|$)',quantity)
        rowmw=cap(m[1]) if m else ''
        matches=set()
        for cell in row[applicant+2:]:
            for stated,d in clauses(cell,day):
                if stated and rowmw and stated!=rowmw:
                    continue
                if re.search(r'\b(?:partial|partly|tranche|out of)\b',cell,re.I) or (not stated and not rowmw):
                    continue
                mw=stated or rowmw
                matches.add((mw,d))
        if len(matches)!=1:
            continue
        mw,d=matches.pop()
        if not mw:
            continue
        details['matched']+=1
        output.append(dict(ids=[identifier],mw=mw,region=region,event=d,page=first,last_page=end,
                           station=norm(row[1])[:65] if applicant==2 else '',row=row[0].strip()))
    return output,dict(details)
