"""Fetch public documents on an ephemeral runner and report small, auditable results."""
import argparse
import hashlib
import json
import logging
import os
import time
from pathlib import Path

from ingest.ctuil import parse
from ingest.pipeline import download, extract, verify_edition
from ingest.sources import MINUTES, PINNED, Source, discover

from .cea_snapshot import snapshot
from .review import assess_extraction, read, score

WR = {
    50: PINNED['ctuil'],
    51: Source('ctuil', 'wr-51', 'https://www.ctuil.in' + MINUTES + '177695445167MoM_51st%20JCC_WR.pdf'),
    52: Source('ctuil', 'wr-52', 'https://www.ctuil.in' + MINUTES + '178489915499MoM_52nd%20JCC_WR.pdf'),
    53: Source('ctuil', 'wr-53', 'https://www.ctuil.in' + MINUTES + '179241493513MoM_53rd%20JCC_WR.pdf'),
}
DIGESTS = {
    'ctuil-wr-50': 'ca3aea05c806568f9dad3a09a20fcbfa6945a2c86f9d2601eac092e860a9608c',
    'ctuil-wr-51': 'fe1f02abf05e255ab26ac4ddad2fcdb4d99066f05bcd21b8a556e3e52329ebad',
    'ctuil-wr-53': 'f8b5f012b75d3da5ff389a78c00aab0f541e6c09d187f3db87e031676005c5cc',
    'cea-2026-11': '0f5d973243beb163798713fa708bc69d7c2cc15ee9389285cb3a9ef19a4d3287',
}


def fetch(source):
    try:
        data = download(source)
    except (OSError, ValueError):
        if source.feed != 'cea':
            raise
        # CEA can rotate its links. Never substitute another month for this run.
        current = discover('cea')
        if current.edition != source.edition:
            raise ValueError('Recover the archived November 2026 link before repeating this study')
        source = current
        data = download(source)
    sha = hashlib.sha256(data).hexdigest()
    if source.label in DIGESTS and DIGESTS[source.label] != sha:
        raise ValueError('Source bytes changed. Review before updating the benchmark.')
    _, pages = extract(data)
    verify_edition(source, pages)
    meta = dict(source=source.url, edition=source.edition, sha256=sha, pages=len(pages))
    print(source.label, sha, len(pages), 'pages', flush=True)
    return pages, meta


def connectivity():
    blocks, observations = read('wr50.csv'), read('wr51.csv')
    result = score(blocks, observations)
    result['documents'] = []
    for issue, reviewed in ((50, blocks), (51, observations)):
        pages, meta = fetch(WR[issue])
        result['documents'].append(meta)
        if any(not 1 <= int(row[field]) <= len(pages)
               for row in reviewed for field in ('id_page', 'date_page')):
            raise ValueError('Review points to a missing PDF page')
        if issue == 50:
            result['recovery'] = assess_extraction(blocks, list(parse(pages)))
        del pages
    summary = [
        '## CTUIL · Western Region · WR50 to WR51',
        f"Confirmed **{result['scored']} of {result['blocks']}**. "
        f"Mean absolute error of the official schedule **{result['mae_days']} days**.",
        f"{result['late']} late, {result['on_time']} on time, {result['early']} early. "
        f"{result['revised']} revised targets and {result['conditional']} conditional cases remain unscored.",
        "Four late blocks share the same developer and effective date. This measures the official schedule.",
        'WR50 extraction, on the reviewed subset only',
        '| Reviewed | ID and date recovered | Also matched MW and station |',
        '| ---: | ---: | ---: |',
        '| {reviewed} | {matched_id_date} | {exact_with_mw_station} |'.format(**result['recovery'])]
    return result, summary


def construction():
    pages, meta = fetch(PINNED['cea'])
    result = snapshot(pages, meta['edition'])
    result['document'] = meta
    all_rows = result['all_projects']
    future = result['originally_due_after_report_month']
    summary = [
        '## CEA · November 2026 · TBCB schemes under construction',
        f"**{future['later']} of {future['n']}** projects originally due after November already "
        f"show a later target. **{future['six_plus']}** shifted by at least six months.",
        f"Across all {all_rows['n']} schemes, {all_rows['later']} show a later target. "
        f"Median shift among those projects is {all_rows['median_later']} months.",
        'These are target changes within an unfinished portfolio. Actual completion times remain unknown.']
    return result, summary


def follow_up(issue):
    # Discovery only. Do not silently incorporate machine matches into the reviewed score.
    pending = {r['application_id'] for r in read('wr51.csv') if r['kind'] != 'effective'}
    pages, meta = fetch(WR[issue])
    matches = [r for r in parse(pages) if r['application_id'] in pending]
    found = {r['application_id'] for r in matches}
    result = dict(document=meta, candidates=matches, unmatched=sorted(pending - found))
    summary = [f'## CTUIL · WR{issue} · review queue',
               f"Candidate updates for {len(found)} of {len(pending)} open IDs. "
               "Review the tranche and letter before changing any status. No match is inconclusive."]
    for r in matches:
        summary.append("- {application_id} · {kind} · {event_date} · [page {page}](".format(**r)
                       + meta['source'] + '#page=' + str(r['page']) + ')')
    return result, summary


TASKS = {'ctuil': connectivity, 'cea': construction, 'wr52': lambda: follow_up(52),
         'wr53': lambda: follow_up(53)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('job', choices=TASKS)
    args = cli.parse_args()
    logging.getLogger('pypdf').setLevel(logging.ERROR)
    start = time.monotonic()
    result, lines = TASKS[args.job]()
    body = '\n\n'.join(lines).replace(' |\n\n|', ' |\n|') + '\n'
    print(body, flush=True)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fp:
            fp.write(body)
    dest = Path('build') / args.job
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'summary.md').write_text(body, encoding='utf-8')
    (dest / 'results.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f'Finished in {time.monotonic() - start:.1f} s')


if __name__ == '__main__':
    main()
