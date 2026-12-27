import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from ingest import pipeline
from ingest.__main__ import main
from ingest.sources import INDEX, MINUTES, PINNED, Source, choose, validate


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cea = PINNED["cea"]
        self.ctu = PINNED["ctuil"]

    def test_notice_is_not_minutes(self):
        rows = [
            ("54th Meeting", ["/uploads/notice.pdf"]),
            ("53rd Meeting", [MINUTES + "A Meeting_53rd JCC_WR.PDF"]),
            ("52nd Meeting", [MINUTES + "old.pdf"]),
        ]
        choice = choose("ctuil", rows)
        self.assertEqual(choice.edition, "wr-53")
        self.assertIn("A%20Meeting", choice.url)
        with self.assertRaises(ValueError):
            choose("ctuil", rows[:1])

    def test_cea_exact_series(self):
        name = "Tariff Based Competitive Bidding Route (Under Construction Projects)"
        rows = [(name + " 2026-10", [self.cea.url]),
                ("Regulated Tariff Mechanism (Under Construction Projects) Dec-2026", [self.cea.url]),
                ("Tariff Based Competitive Bidding Route (Completed Projects) Dec-2026", [self.cea.url]),
                (name + " Nov-2026", [self.cea.url])]
        self.assertEqual(choose("cea", rows), self.cea)
        with self.assertRaises(ValueError):
            choose("cea", rows[1:3])

    def test_url_constraints(self):
        for url in ["https://example.org/" + MINUTES + "bad.pdf",
                    "http://ctuil.in" + MINUTES + "bad.pdf",
                    "https://ctuil.in" + MINUTES + "%2e%2e/x.pdf", self.cea.url]:
            with self.assertRaises(ValueError):
                validate("ctuil", url)

    def test_wrong_edition_or_empty(self):
        for source in (self.ctu, self.cea):
            with self.assertRaises(ValueError):
                pipeline.verify_edition(source, [(1, "Wrong series")])
        with self.assertRaises(ValueError):
            pipeline.check_pdf(b"<html>try later</html>")

    def test_transient_and_permanent_errors(self):
        response = io.BytesIO(b"%PDF-1.7")
        response.geturl = lambda: self.cea.url
        with patch("ingest.pipeline.urllib.request.build_opener") as build, patch("ingest.pipeline.time.sleep"):
            get = build.return_value.open
            get.side_effect = [TimeoutError(), response]
            self.assertEqual(pipeline.download(self.cea), b"%PDF-1.7")
            self.assertEqual(get.call_count, 2)
            get.side_effect = HTTPError(self.cea.url, 403, "Denied", {}, None)
            with self.assertRaises(HTTPError):
                pipeline.download(self.cea)
            self.assertEqual(get.call_count, 3)

    def test_replay_revision_and_failed_parse(self):
        source = self.cea
        cover = "Under Construction Tariff Based Competitive Bidding November, 2026"
        record = "S-K 765kV D/C line    Adani   95    May-24 Jun-26 Sep-26   80 66 40 0.00"
        sample = self.root / "cea-2026-11.pdf"
        sample.write_bytes(b"%PDF-1.7 example 1")
        with patch("ingest.pipeline.extract", return_value=("test", [(1, cover), (2, record)])):
            first = pipeline.ingest(source, self.root, self.root)
            self.assertEqual(first, pipeline.ingest(source, self.root, self.root))
            self.assertEqual(first["rows"], 1)
            self.assertEqual(len(list((self.root / "raw").glob("*.pdf"))), 1)
            sample.write_bytes(b"%PDF-1.7 example 2")
            second = pipeline.ingest(source, self.root, self.root)
            self.assertNotEqual(first["sha256"], second["sha256"])
            self.assertTrue((self.root / first["records"]).exists())
        with patch("ingest.pipeline.extract", return_value=("test", [(1, cover)])):
            with self.assertRaises(ValueError):
                pipeline.ingest(source, self.root, self.root)
        current = json.loads((self.root / "reports" / "cea-2026-11.json").read_text())
        self.assertEqual(current, second)
        row = json.loads((self.root / second["records"]).read_text())
        self.assertEqual((row["source"], row["page"]), (INDEX["cea"], 2))

    def test_cea_rotating_links_do_not_duplicate_records(self):
        updated = Source("cea", self.cea.edition, self.cea.url.rsplit("/", 1)[0]
                         + "/00000000-1111-2222-3333-444444444444")
        cover = "Under Construction Tariff Based Competitive Bidding November, 2026"
        line = "S-K 765kV D/C line    Adani   95    May-24 Jun-26 Sep-26   80 66 40 0.00"
        with patch("ingest.pipeline.download", return_value=b"%PDF-1.7 example"), \
             patch("ingest.pipeline.extract", return_value=("test", [(1, cover), (2, line)])):
            first = pipeline.ingest(self.cea, self.root)
            second = pipeline.ingest(updated, self.root)
        self.assertEqual(first["records"], second["records"])
        self.assertEqual(first["first_seen_utc"], second["first_seen_utc"])
        self.assertEqual(second["url"], updated.url)
        self.assertEqual(len(list(self.root.rglob("*.jsonl"))), 1)

    def test_independent_failures(self):
        with patch("ingest.__main__.ingest", side_effect=ValueError("No rows")) as run, \
             patch("sys.stderr", new_callable=io.StringIO), patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(main([]), 1)
            self.assertEqual(run.call_count, 2)
