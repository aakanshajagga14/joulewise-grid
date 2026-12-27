# Connectivity benchmark

How much earlier can a solar developer spot a slipping grid connection? This small offline tool establishes the official schedule a forecast would have to beat. It can also score estimates supplied by another model. Run the scorer independently of the report import. Every benchmark row needs a reviewed effective date or explicit unresolved status.

## Try the example

Use Python 3.9 or later from this directory. No install, account or network access is needed.

```sh
python3 gridbench.py
python3 gridbench.py --json
python3 -m unittest discover -s tests -v
```

For a view limited to the forecast date, export the latest schedule for each open capacity block.

```sh
python3 gridbench.py --as-of 2025-12-10 --freeze > frozen.csv
```

By default the example freezes estimates on 10 December 2025 and checks the two included bulletins through 28 February 2026. Of five selected blocks, four have effective dates across two stations. Their absolute errors are 0, 0, 2 and 2 days. The fifth has only a revised estimate. It stays in the denominator for coverage and out of the error calculation.

**These are handpicked examples with common dependencies.** The one-day mean here describes four official estimates only. It tells us nothing reliable about overall grid delays, model performance or customer savings.

## Reproduce a comparison

1. Build a dated ledger using the exact CSV header in [the example](examples/western_region.csv). Keep identifiers as text, including leading zeros. Use stable block identifiers for distinct capacity tranches. Give every row an HTTPS evidence link. Dates are ISO calendar dates and cutoffs are inclusive.
2. Set `known_on` to when the information became available to the forecaster. Use `schedule` for a projected date, `effective` for observed connectivity, or `withdrawn` for a withdrawal. The date being described goes in `event_date`. Append revisions. The parser rejects conflicting same-day rows, changed capacity or station within a block, and events after an outcome.
3. Freeze the input. Keep later evidence separate from the model. For a fair comparison, timestamp your prediction file before seeing outcomes. This tool checks dates and coverage but cannot verify when a prediction was made.
4. Supply a CSV with header `application_id,block,as_of,estimate` and exactly one row per frozen block. For a quick check, use the frozen schedule as your candidate. Its error should match the official baseline.

```sh
python3 - <<'PY' > candidate.csv
import csv, sys
writer = csv.writer(sys.stdout)
writer.writerow(["application_id", "block", "as_of", "estimate"])
with open("frozen.csv", newline="") as source:
    for r in csv.DictReader(source):
        writer.writerow([r["application_id"], r["block"], "2025-12-10", r["event_date"]])
PY
python3 gridbench.py --events examples/western_region.csv --as-of 2025-12-10 --through 2026-02-28 --predictions candidate.csv --json
```

A positive signed error means the connection became effective later than forecast. Mean absolute error weights each scored block equally. Pending means no outcome in the supplied evidence by the evaluation cutoff. A withdrawal is reported separately. A late notice of an outcome that already happened by the forecast date is marked `already_resolved`. These three cases get no error score. Zero observations yield a null error.

## What to validate next

Choose a complete set of applications before examining results, including open and withdrawn cases. Compare at real supplier decision dates. Split by time and keep every project sharing a transmission constraint together. Report coverage, warning time and costly false alarms. Ask a developer to compare the warnings with their own dated plan and the last day they could change delivery. Assess delayed revenue and deferral fees alongside avoided interest and storage costs.
