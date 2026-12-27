"""Point-in-time benchmark for grid connectivity dates. Python 3.9+, offline."""
import argparse
import csv
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import mean

EVENTS = "application_id,block,station,mw,known_on,kind,event_date,source".split(",")
PREDICTIONS = "application_id,block,as_of,estimate".split(",")
SAMPLE = Path(__file__).resolve().parent / "examples" / "western_region.csv"


def day(value):
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError(f"Expected YYYY-MM-DD, got {value!r}")
    return result


def read_rows(path, fields):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != fields:
            raise ValueError(f"{path}: expected header {','.join(fields)}")
        for row in reader:
            if None in row or any(not v or v != v.strip() for v in row.values()):
                raise ValueError(f"{path}:{reader.line_num}: malformed or blank field")
            yield (row["application_id"], row["block"]), row


def load_history(path):
    """An application can have more than one independently scheduled tranche."""
    history = {}
    for key, row in read_rows(path, EVENTS):
        known = day(row["known_on"])
        target = day(row["event_date"])
        kind = row["kind"]
        if kind not in ("schedule", "effective", "withdrawn"):
            raise ValueError(f"{key}: unknown event {kind!r}")
        if kind != "schedule" and target > known:
            raise ValueError(f"{key}: cannot observe a future outcome")
        if not row["mw"].isascii() or not row["mw"].isdigit() or int(row["mw"]) <= 0:
            raise ValueError(f"{key}: mw must be a positive integer")
        if not row["source"].startswith("https://"):
            raise ValueError(f"{key}: source must be an HTTPS reference")
        entries = history.setdefault(key, [])
        if entries and any(entries[0][field] != row[field] for field in ("station", "mw")):
            raise ValueError(f"{key}: capacity or station changed, review block identity")
        entries.append(row)
    if not history:
        raise ValueError("Empty event file")
    for key, entries in history.items():
        entries.sort(key=lambda e: e["known_on"])
        if len({e["known_on"] for e in entries}) != len(entries):
            raise ValueError(f"{key}: ambiguous same-day events")
        if any(e["kind"] != "schedule" for e in entries[:-1]):
            raise ValueError(f"{key}: event after terminal outcome")
    return history


def snapshot(history, cutoff):
    """Freeze the last known schedule for each still-open block."""
    active = {}
    for key, entries in history.items():
        visible = [e for e in entries if day(e["known_on"]) <= cutoff]
        if visible and visible[-1]["kind"] == "schedule":
            active[key] = visible[-1]
    return active


def score(history, cutoff, through, forecasts=None):
    if through < cutoff:
        raise ValueError("Evaluation date precedes forecast date")
    active = snapshot(history, cutoff)
    if not active:
        raise ValueError("No scheduled blocks open at this cutoff")
    predictions = {}
    if forecasts is not None:
        for key, row in read_rows(forecasts, PREDICTIONS):
            if key in predictions or key not in active or day(row["as_of"]) != cutoff:
                raise ValueError(f"{key}: duplicate, unknown block or wrong forecast date")
            predictions[key] = day(row["estimate"])
        if predictions.keys() != active.keys():
            raise ValueError("Supply a prediction for every open block to compare like for like")

    rows = []
    for key, entry in sorted(active.items()):
        outcome = next((e for e in history[key] if e["kind"] != "schedule"
                        and day(e["known_on"]) <= through), None)
        record = {k: entry[k] for k in ("application_id", "block", "station", "mw")}
        record.update(schedule=entry["event_date"], schedule_known_on=entry["known_on"],
                      schedule_source=entry["source"], status="pending")
        if predictions:
            record["estimate"] = predictions[key].isoformat()
        updates = [e for e in history[key] if e["kind"] == "schedule"
                   and cutoff < day(e["known_on"]) <= through]
        if updates:
            latest = updates[-1]
            record.update(updated_schedule=latest["event_date"],
                          update_source=latest["source"], update_known_on=latest["known_on"])
        if outcome:
            actual = day(outcome["event_date"])
            record.update(outcome_date=outcome["event_date"], outcome_source=outcome["source"],
                          outcome_known_on=outcome["known_on"], status=outcome["kind"])
            if actual <= cutoff:
                record["status"] = "already_resolved"
            elif outcome["kind"] == "effective":
                record["status"] = "scored"
                record["slip_days"] = (actual - day(entry["event_date"])).days
                if predictions:
                    record["candidate_error_days"] = (actual - predictions[key]).days
        rows.append(record)

    scored = [r for r in rows if r["status"] == "scored"]
    def mae(field):
        return round(mean(abs(r[field]) for r in scored), 2) if scored else None

    report = dict(as_of=cutoff.isoformat(), through=through.isoformat(), blocks=len(rows),
                  counts=dict(Counter(r["status"] for r in rows)), scored=len(scored),
                  scored_stations=len({r["station"] for r in scored}),
                  official_mae_days=mae("slip_days"), rows=rows)
    if predictions:
        report["candidate_mae_days"] = mae("candidate_error_days")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, help="CSV history. Defaults to the bundled CTUIL example.")
    parser.add_argument("--as-of", type=day, help="Forecast date, inclusive")
    parser.add_argument("--through", type=day, help="Last observation date, inclusive")
    parser.add_argument("--predictions", type=Path, help="Optional dated candidate CSV")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true", help="Emit only open schedules as of cutoff, in CSV")
    mode.add_argument("--json", action="store_true", help="Include evidence links in JSON")
    args = parser.parse_args()
    if args.freeze and (args.through or args.predictions):
        parser.error("--freeze only accepts a cutoff and event history")
    if args.events and (not args.as_of or (not args.through and not args.freeze)):
        parser.error("User data requires --as-of and, for scoring, --through")
    try:
        history = load_history(args.events or SAMPLE)
        cutoff = args.as_of or day("2025-12-10")
        if args.freeze:
            writer = csv.DictWriter(sys.stdout, fieldnames=EVENTS, lineterminator="\n")
            writer.writeheader()
            for _, event in sorted(snapshot(history, cutoff).items()):
                writer.writerow(event)
            return
        report = score(history, cutoff,
                       args.through or day("2026-02-28"), args.predictions)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
        return
    if not args.events:
        print("CTUIL Western Region | selected examples only")
    print("Forecast as of {as_of}  /  evidence through {through}".format(**report))
    for r in report["rows"]:
        print(r["application_id"], r["block"], r["station"],
              r["schedule"], "->", r.get("outcome_date", "?"), r["status"],
              f"{r['slip_days']:+d} days" if "slip_days" in r else "")
        if "updated_schedule" in r:
            print("  Revised target:", r["updated_schedule"], "(kept out of the original forecast)")
    print("{scored}/{blocks} blocks scored across {scored_stations} stations".format(**report))
    for name in ("official", "candidate"):
        field = name + "_mae_days"
        if field in report:
            value = report[field]
            print(name.title(), "mean absolute error (days):", "n/a" if value is None else value)


if __name__ == "__main__":
    main()
