# Dated connections study

[Run or inspect the hosted replay](https://github.com/aakanshajagga14/joulewise-grid/actions/workflows/history.yml). GitHub runners do the downloading and parsing. The JSON files are derived records with evidence links. No local environment is required.

## Evaluation rules

* One application, one prediction. Freeze the first [CTUIL expected connectivity](https://www.ctuil.in/regenerators) date issued with 7 to 180 days of lead and due by 31 August 2026. Allow three more months for outcomes, through 30 November. Use the leading timestamp in the publisher's file name in Indian time as a proxy for availability. It does not prove the exact publication time.
* Separate [register status](https://www.ctuil.in/gna2022updates) from actual dates. Neither a grant's firm start nor the commissioning of a generator establishes effective connectivity. Require a dated effectiveness statement in a [compliance table](https://www.ctuil.in/Revocation) or [coordination minutes](https://www.ctuil.in/ists-joint-coordination-meeting), plus a matching effective register entry. Check the evidence pages before using these automatic matches in decisions. The compliance sample alone overrepresents projects at risk.
* Compare the original official schedule with a fixed 30-day contingency on the same confirmed cases. This is an inexpensive first challenger with no fitted parameters. The primary evaluation uses forecasts issued from 1 January 2026 onward. Exclude the previously examined WR50 sample, Fatehgarh and Gadag sites, and previously inspected applications listed in scoring.py from this test. Keep earlier predictions separate. Do not use a revision or an eventual outcome as a model input.
* Measure absolute calendar-day error, equally weighted per application. Relative improvement is 100 times one minus challenger MAE divided by official MAE. No percentage when the reference error is zero. The gates are at least 100 dated outcomes and a 20% reduction. Also show the number of stations, shared effective dates and missing outcomes. Related projects can move together. Conditional results may understate long delays.
* A later status without an exact date can help verify coverage, but it cannot enter the error comparison. Never infer a date from the month the status changed or from a missing record. Treat the replay as retrospective, with no claim of live forecast performance.

## Read the evidence

The hosted run stores a small derived ledger for 30 days. The source PDFs stay in runner memory.

* `status_changes.csv` lists application IDs observed as Not effective and later Effective in two different register documents. The region, station and MW must stay consistent across the observed register history. Reversals and months after the upload date are excluded. Dates in this file mark register periods. They cannot establish the day a connection became effective. Coverage includes the broader register, which can contain projects without an eligible prior forecast.
* `cases.csv` keeps one forecast per application, the status evidence, and any exact date evidence. Count only matched rows for errors. Rows marked station_review need a station check in the cited minutes. Rows missing later evidence remain unresolved. Do not add the two file totals because some applications appear in both.
* `metrics.json` and the run summary separate the held-out comparison from earlier forecasts and examples previously inspected. All matches are automatic and should be checked against the linked pages. An application is a record of connectivity, which can precede generation commissioning or physical operation.

When the register explicitly maps a legacy Connectivity ID to a Deemed GNA ID, accept only one-to-one links. Keep leading zeroes in all positive matches. Ignore padding only to exclude possible repeats of the earlier pilot. The linkage uses records through the study cutoff, so this is a historical reconstruction. No later information changes the fixed forecast rule.

## Recover a partial run

From the Connection history workflow, choose Run workflow on main. Leave the earlier run ID blank for a fresh run. To retry failed sources, supply the numeric ID of a successful run of this workflow on main with an unexpired, compatible outcome-ledger artifact. Recovery uses the previous source list and retries only failed documents. Use a fresh run after changing extraction rules or when you need new publications. A report that downloaded but yielded zero usable rows is a coverage gap and stays visible in sources.json.
