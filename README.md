# Joulewise Grid

Track when Indian transmission infrastructure is expected to be ready and when developers actually receive grid connectivity. The importer collects two types of evidence and keeps them separate.

| Public source | Coverage | Extracted evidence |
| --- | --- | --- |
| [CTUIL joint coordination meetings](https://www.ctuil.in/ists-joint-coordination-meeting) | Western Region JCC minutes | Application identifier, MW block, station where identifiable, projected or effective connectivity date |
| [Central Electricity Authority](https://cea.nic.in/reports/dashboardView?headingId=107&lang=en&subHeadingId=1003&subSubHeadingId=10053&title=Transmission+Schemes) | Monthly TBCB transmission lines under construction | Original and revised target months, circuit length, foundations, towers erected and stringing progress |

**Every extracted row is a candidate.** A line's construction target cannot establish a plant's connection date. The two feeds have no automatic join. The separate [benchmark](BENCHMARK.md) scores dated forecasts against a reviewed ledger.

**[Replay five agent tool calls offline](demos/agent_replay/)** to see how a real citation can give away a future answer. Run `python3 -m demos.agent_replay.replay --trace` from the repository root with Python 3.9+ and no extra packages.

## Get started

Use Python 3.12 or later. Installation is isolated in a virtual environment.

```sh
git clone https://github.com/aakanshajagga14/joulewise-grid.git
cd joulewise-grid
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-live.txt
python -m playwright install chromium
python -m ingest --latest
```

On a minimal Linux host, use `python -m playwright install --with-deps chromium` to install missing browser libraries. Use `--feed ctuil` or `--feed cea` to run a single source. The default is both. Use `--out PATH` to change the storage root.

### Reproduce a fixed import

```sh
python -m pip install -r requirements.txt
python -m ingest
```

This fetches [CTUIL WR meeting 50](https://www.ctuil.in/uploads/ists_joint_coordination_meetings/minutes/177078949838MoM_50th%20JCC_WR.pdf) and [CEA November 2026](https://cea.nic.in/api/dashboardReports/download-pdf/en/f7e477ba-9327-42a9-a4ac-9c74a1aa3f80) directly. Chromium is only required for discovery. If the fixed CEA link expires, use `--latest` for the current report or supply the specified PDFs offline to reproduce this edition. For offline runs, put copies named `ctuil-wr-50.pdf` and `cea-2026-11.pdf` under a local `raw/` directory and use `python -m ingest --offline raw`.

## Inspect the results

The default output directory is `.grid-data/`. Look in `reports/` for one JSON manifest per edition. Its `records` field points to newline-delimited JSON relative to the output directory. Each record contains a source URL, a one-based PDF page, a document SHA-256 digest and a list of review flags. CEA can issue new download links for the same document. CEA rows cite the stable report index and the manifest stores the actual download URL. Use the edition, digest and page to find the original evidence if a link expires. To see one example per feed after a run, use

```sh
python - <<'PY'
import json
from pathlib import Path
root = Path(".grid-data")
for manifest in sorted((root / "reports").glob("*.json")):
    meta = json.loads(manifest.read_text())
    print(meta["edition"], meta["rows"], "candidates,", meta["flagged"], "flagged")
    with (root / meta["records"]).open() as rows:
        print(json.loads(next(rows)))
PY
```

- The importer keeps original PDF bytes under `raw/`, keyed by SHA-256. Repeating a run with the same input and output reuses the same record path. A changed PDF gets a new version under `history/`. The manifest changes only after a successful extraction.
- `first_seen_utc` records the first successful local observation for those bytes. The source's meeting or report month can predate its publication. Use verified availability dates when assembling a historical benchmark.
- Review flags identify ambiguous station names, split rows, missing fields or inconsistent figures. Other rows can still contain mistakes. The parsers skip ambiguous IDs, unsupported layouts and some incomplete rows. OCR, comprehensive coverage and delay prediction are outside this release.
- A failed source returns a nonzero exit code and leaves the last successful import intact. The other source still runs. Latest mode never silently substitutes an older pinned edition.

## Automation and tests

[Grid reports](https://github.com/aakanshajagga14/joulewise-grid/actions/workflows/grid.yml) runs on main pushes, manual dispatch and Mondays at 03:17 UTC. Pull requests run offline tests only. Each live job saves the derived records and manifest as a 30-day artifact. Hosted runs use fresh storage. Retain a local output directory for longer history. Raw PDFs, extracted page text and customer files stay out of the repository and artifacts.

```sh
python -m unittest discover -s tests -v
python gridbench.py
```

See [source notes](SOURCES.md) for the five manually checked examples. A useful first contribution is a regression test for a missed row, with the bulletin, PDF page, application number or asset and a minimal factual fixture. Omit contacts, full documents and private records.

## License

The code is licensed under [Apache 2.0](LICENSE). Source publications and third-party data retain their own terms.
