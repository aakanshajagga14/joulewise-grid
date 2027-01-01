"""Synthetic, offline checks for the reviewed connectivity cohort."""
import unittest

from benchmarks.review import score


def pair(number="1"):
    common = dict(application_id=number.zfill(10), mw="12.5", station="Example",
                  row=number, id_page="3", date_page="4")
    block = dict(common, event_date="2026-02-11", parser_detected="1", remarks="Test")
    update = dict(common, kind="effective", event_date="2026-02-13",
                  letter_date="2026-02-16", review="Test")
    return block, update


class ReviewTests(unittest.TestCase):
    def test_absolute_error_and_decimal_capacity(self):
        first, late = pair()
        second, early = pair("2")
        second.update(event_date="2026-03-31", mw="5")
        early.update(event_date="2026-03-30", letter_date="2026-04-30", mw="5")
        result = score([first, second], [early, late])
        self.assertEqual((result["blocks"], result["scored"], result["late"]), (2, 2, 1))
        self.assertEqual(result["mae_days"], 1.5)
        self.assertEqual(result["scored_mw"], 17.5)
        self.assertEqual({r["application_id"] for r in result["rows"]},
                         {"0000000001", "0000000002"})

    def test_only_changed_targets_count_as_revisions(self):
        blocks, updates = zip(*(pair(n) for n in "123"))
        updates[0].update(kind="schedule", event_date="2026-06-30", letter_date="")
        updates[1].update(kind="schedule", event_date=blocks[1]["event_date"], letter_date="")
        updates[2].update(kind="conditional", event_date="", letter_date="")
        result = score(list(blocks), list(updates))
        self.assertEqual((result["revised"], result["conditional"]), (1, 1))
        self.assertEqual((result["scored"], result["late"], result["scored_mw"]), (0, 0, 0))
        self.assertIsNone(result["mae_days"])

    def test_one_matching_update_per_block(self):
        b, u = pair()
        _, unknown = pair("2")
        for blocks, updates in [
            ([b, b], [u]), ([b], [u, u]), ([b], []), ([b], [u, unknown]),
            ([b], [dict(u, application_id="1")]), ([b], [dict(u, station="Other")]),
            ([b], [dict(u, mw="12")]),
        ]:
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                score(blocks, updates)

    def test_outside_window_or_impossible_dates(self):
        b, u = pair()
        for target in ("2026-02-10", "2026-04-01", "2026-02-29"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                score([dict(b, event_date=target)], [u])
        for change in (dict(event_date=""), dict(event_date="2026-02-30"),
                       dict(letter_date=""), dict(letter_date="2026-05-01")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                score([b], [dict(u, **change)])
