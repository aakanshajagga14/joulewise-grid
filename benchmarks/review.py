"""Score a fixed set of reviewed WR50 schedules against WR51 evidence."""
import csv
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).parent
CUTOFF = date(2026, 2, 10)
DUE_BY = date(2026, 3, 31)
OBSERVED_BY = date(2026, 4, 30)


def read(name):
    with (HERE / name).open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream, strict=True))


def unique(rows):
    index = {}
    for row in rows:
        key = row['application_id']
        if not key or key.strip() != key or key in index:
            raise ValueError('Missing or duplicate application in this single-tranche sample')
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', row['mw']) or Decimal(row['mw']) <= 0:
            raise ValueError('Expected positive MW')
        if not row['station'].strip():
            raise ValueError('Station required')
        index[key] = row
    return index


def score(blocks, updates):
    """Only this cohort has one reviewed tranche per application."""
    before, after = unique(blocks), unique(updates)
    if not before or before.keys() != after.keys():
        raise ValueError('Both sides must cover the complete frozen set')
    results = []
    for key, base in before.items():
        observed = after[key]
        if (base['station'] != observed['station'] or
                Decimal(base['mw']) != Decimal(observed['mw'])):
            raise ValueError('Capacity or station mismatch')
        target = date.fromisoformat(base['event_date'])
        if not CUTOFF < target <= DUE_BY:
            raise ValueError('Outside the original schedule window')
        kind = observed['kind']
        slip = revision = None
        if kind == 'effective':
            actual = date.fromisoformat(observed['event_date'])
            letter = date.fromisoformat(observed['letter_date'])
            if not CUTOFF < actual <= OBSERVED_BY or letter > OBSERVED_BY:
                raise ValueError('Outcome or letter outside observation window')
            slip = (actual - target).days
        elif kind == 'schedule':
            revision = (date.fromisoformat(observed['event_date']) - target).days
        elif kind != 'conditional' or observed['event_date']:
            raise ValueError('Unknown status or dated conditional observation')
        if kind != 'effective' and observed['letter_date']:
            raise ValueError('Only effective outcomes have an effectiveness letter here')
        results.append(dict(application_id=key, station=base['station'], mw=base['mw'],
                            target=base['event_date'], status=kind, date=observed['event_date'] or None,
                            letter=observed['letter_date'] or None, slip_days=slip,
                            revision_days=revision, wr50_page=int(base['date_page']),
                            wr51_page=int(observed['date_page'])))
    resolved = [r for r in results if r['slip_days'] is not None]
    errors = [abs(r['slip_days']) for r in resolved]
    return dict(blocks=len(results), scored=len(resolved), unresolved=len(results)-len(resolved),
                late=sum(r['slip_days'] > 0 for r in resolved),
                on_time=errors.count(0), early=sum(r['slip_days'] < 0 for r in resolved),
                revised=sum(r['revision_days'] not in (None, 0) for r in results),
                conditional=sum(r['status'] == 'conditional' for r in results),
                scored_mw=float(sum(Decimal(r['mw']) for r in resolved)),
                total_mw=float(sum(Decimal(r['mw']) for r in results)),
                mae_days=round(mean(errors), 2) if errors else None,
                median_absolute_days=median(errors) if errors else None, rows=results)


def assess_extraction(blocks, candidates):
    """Measure exact field recovery within the audited window, not the full report."""
    pool = [r for r in candidates if r['kind'] == 'schedule'
            and CUTOFF < date.fromisoformat(r['event_date']) <= DUE_BY]
    def identity(row):
        return row['application_id'], row['event_date']
    def complete(row):
        mw = None if row['mw'] is None else Decimal(str(row['mw']))
        return identity(row), row['station'], mw
    expected, found = map(lambda items: {identity(r) for r in items}, (blocks, pool))
    exact = {complete(r) for r in blocks} & {complete(r) for r in pool}
    return dict(reviewed=len(blocks), extracted=len(pool), matched_id_date=len(expected & found),
                exact_with_mw_station=len(exact), missed=sorted(expected - found),
                extra=sorted(found - expected))


if __name__ == '__main__':
    import json
    print(json.dumps(score(read('wr50.csv'), read('wr51.csv')), indent=2))
