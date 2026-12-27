import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import gridbench as gb

AS_OF = gb.day("2025-12-10")
END = gb.day("2026-02-28")
OPEN = ("0230700005", "1000MW")


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.history = gb.load_history(gb.SAMPLE)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "data.csv"

    def test_reference(self):
        result = gb.score(self.history, AS_OF, END)
        self.assertEqual(result["counts"], {"scored": 4, "pending": 1})
        self.assertEqual(result["scored_stations"], 2)
        self.assertEqual(result["official_mae_days"], 1)
        self.assertEqual(sorted(r["slip_days"] for r in result["rows"] if "slip_days" in r), [0, 0, 2, 2])

    def test_no_report_yet(self):
        result = gb.score(self.history, AS_OF, gb.day("2026-02-09"))
        self.assertEqual(result["counts"], {"pending": 5})
        self.assertIsNone(result["official_mae_days"])
        self.assertNotIn("updated_schedule", result["rows"][0])

    def test_revision_never_becomes_an_outcome(self):
        report = gb.score(self.history, AS_OF, END)
        block = next(r for r in report["rows"] if r["application_id"] == OPEN[0])
        self.assertEqual(block["schedule"], "2025-12-31")
        self.assertEqual(block["updated_schedule"], "2026-02-15")
        self.assertNotIn("outcome_date", block)
        fresh = gb.snapshot(self.history, gb.day("2026-02-10"))
        self.assertEqual(list(fresh), [OPEN])
        self.assertEqual(fresh[OPEN]["event_date"], "2026-02-15")

    def test_preexisting_and_withdrawn(self):
        for kind, effective, expected in [("effective", "2025-12-09", "already_resolved"),
                                          ("withdrawn", "2026-01-01", "withdrawn")]:
            self.history[OPEN][-1].update(kind=kind, event_date=effective)
            result = gb.score(self.history, AS_OF, END)
            self.assertEqual(result["counts"], {"scored": 4, expected: 1})

    def test_empty_or_reversed_window(self):
        for start in ("2025-12-02", "2026-03-01"):
            with self.assertRaises(ValueError):
                gb.score(self.history, gb.day(start), END)

    def test_negative_slip_absolute_loss(self):
        self.history[OPEN][-1].update(kind="effective", event_date="2025-12-20")
        self.assertEqual(gb.score(self.history, AS_OF, END)["official_mae_days"], 3)

    def test_bad_events(self):
        base = self.history[OPEN][0]
        for change in [dict(), dict(mw="2", known_on="2025-12-05"), dict(kind="invented"),
                       dict(known_on="2025-12-04", kind="effective"), dict(mw="0"),
                       dict(known_on="2025-12-04", source="")]:
            with self.subTest(change=change):
                with self.file.open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=gb.EVENTS)
                    writer.writeheader()
                    writer.writerows([base, dict(base, **change)])
                with self.assertRaises(ValueError):
                    gb.load_history(self.file)

    def test_candidate_same_cohort(self):
        rows = [",".join([*key, "2025-12-10", "2025-12-31"]) for key in self.history]
        def run(items):
            self.file.write_text(",".join(gb.PREDICTIONS) + "\n" + "\n".join(items))
            return gb.score(self.history, AS_OF, END, self.file)
        self.assertEqual(run(rows)["candidate_mae_days"], 1)
        for bad in (rows[:-1], rows + rows[0:1], [s.replace("12-10", "12-11") for s in rows]):
            with self.assertRaises(ValueError):
                run(bad)

    def test_cli_freeze(self):
        output = subprocess.check_output([sys.executable, gb.__file__, "--freeze"], text=True)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output)))), 5)
        self.assertNotIn("2026-", output)
        self.assertNotIn("effective", output)

    def test_cli_json(self):
        report = json.loads(subprocess.check_output([sys.executable, gb.__file__, "--json"]))
        self.assertEqual(len(report["rows"]), 5)
        self.assertIn("#page=", report["rows"][0]["schedule_source"])


if __name__ == "__main__":
    unittest.main()
