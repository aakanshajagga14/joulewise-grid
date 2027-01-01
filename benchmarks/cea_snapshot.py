"""Count project-level target revisions independently of line-level progress."""
import calendar
import re
from statistics import median

_MONTHS = tuple(calendar.month_abbr[1:])
_DATE = r'(' + '|'.join(_MONTHS) + r')\s*-\s*(\d{2})\b'
_HEADER = re.compile(
    r'^\s*([1-9]\d{0,2})\s+(?!\s*kv\b).+?\s+(?:\d{1,3}(?:,\d{3})*|\d+)\s+'
    + _DATE + r'\s+' + _DATE + r'\s+' + _DATE, re.IGNORECASE
)


def as_month(token, year):
    return f'20{year}-{_MONTHS.index(token.title()) + 1:02}'


def elapsed(start, end):
    return 12 * (int(end[:4]) - int(start[:4])) + int(end[5:]) - int(start[5:])


def extract_projects(pages):
    """Match numbered project summaries only. Never use row IDs across reports."""
    rows = []
    expected = None
    for page, text in pages:
        if expected is None:
            count = re.search(r'No\. of Projects\s+(\d+)\b', text)
            if count:
                expected = int(count[1])
        for line in text.splitlines():
            hit = _HEADER.match(line)
            if not hit:
                continue
            project, a, b, c, d, e, f = hit.groups()
            transfer, original, target = as_month(a, b), as_month(c, d), as_month(e, f)
            if transfer > min(original, target):
                raise ValueError(f'Project {project} has dates before its SPV transfer')
            rows.append(dict(page=page, project=int(project), transfer_month=transfer,
                             original_month=original, target_month=target,
                             shift_months=elapsed(original, target)))
    if not expected or [r['project'] for r in rows] != list(range(1, expected + 1)):
        raise ValueError('Missing, duplicate or unordered headers. Check the source PDF.')
    return rows


def summarize(rows):
    offsets = [r['shift_months'] for r in rows]
    later = [v for v in offsets if v > 0]
    return dict(n=len(rows), later=len(later), unchanged=offsets.count(0),
                earlier=sum(v < 0 for v in offsets), six_plus=sum(v >= 6 for v in offsets),
                twelve_plus=sum(v >= 12 for v in offsets),
                median_later=median(later) if later else None)


def snapshot(pages, edition):
    year, month = edition.split('-')
    if len(year) != 4 or not year.isdigit() or month not in {f'{i:02}' for i in range(1, 13)}:
        raise ValueError('Use YYYY-MM for the report edition')
    cover = ' '.join(pages[0][1].lower().split())
    if ('under construction' not in cover or 'competitive bidding' not in cover or
            not re.search(_MONTHS[int(month)-1].lower() + r'[a-z]*[\s,.-]+' + year, cover)):
        raise ValueError('Cover does not match the requested CEA TBCB report edition')
    rows = extract_projects(pages)
    forward = [r for r in rows if r['original_month'] > edition]
    return dict(edition=edition, all_projects=summarize(rows),
                originally_due_after_report_month=summarize(forward), projects=rows)
