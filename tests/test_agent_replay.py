"""Offline regression tests for the tool-call replay."""
import io
import unittest
from contextlib import redirect_stdout
from datetime import date
from unittest.mock import patch

import gridbench
from demos.agent_replay.replay import CUTOFF, EXAMPLE, PENDING, main, make_call, make_tool, replay


class TestReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = gridbench.load_history(gridbench.SAMPLE)

    def test_mutant_detected(self):
        rows = replay(self.history, CUTOFF, leaky=True)
        self.assertEqual(len(rows), 5)
        changed = [new for _, old, new in rows if old != new]
        self.assertEqual(len(changed), 4)
        self.assertTrue(all(r["status"] == "confirmed" and
                            r["known_on"] > CUTOFF.isoformat() for r in changed))

    def test_future_evidence_cannot_change_a_past_response(self):
        rows = replay(self.history, CUTOFF)
        self.assertEqual(len(rows), 5)
        for call, before, after in rows:
            with self.subTest(call=call):
                self.assertEqual(before, after)
                self.assertEqual(after["status"], "scheduled")
                self.assertLessEqual(after["known_on"], CUTOFF.isoformat())

    def test_boundary_and_late_confirmation(self):
        def at(day):
            return make_tool(self.history, date.fromisoformat(day))(make_call(EXAMPLE))
        self.assertEqual(at("2025-12-02"), {"status": "unknown"})
        self.assertEqual(at("2025-12-03")["event_date"], "2025-12-31")
        self.assertEqual(at("2026-02-09")["status"], "scheduled")
        self.assertEqual(at("2026-02-10")["status"], "confirmed")
        self.assertEqual(at("2026-02-10")["event_date"], "2026-01-02")

    def test_revised_forecast_remains_a_forecast(self):
        later = make_tool(self.history, date(2026, 2, 28))(make_call(PENDING))
        self.assertEqual(later["status"], "scheduled")
        self.assertEqual(later["event_date"], "2026-02-15")

    def test_clock_control_is_outside_agent(self):
        call = make_call(EXAMPLE)
        call["arguments"]["as_of"] = "2099-12-31"
        with self.assertRaises(ValueError):
            make_tool(self.history, CUTOFF)(call)

    def check_mode(self, mode):
        with patch("sys.argv", ["replay", "--check", mode]), redirect_stdout(io.StringIO()):
            return main()

    def test_check_exit_codes(self):
        self.assertEqual(self.check_mode("leaky"), 1)
        self.assertEqual(self.check_mode("fixed"), 0)

    def test_always_unknown_fails_even_with_zero_changes(self):
        with patch("demos.agent_replay.replay.make_tool", return_value=lambda call: {"status": "unknown"}):
            self.assertEqual(self.check_mode("fixed"), 1)

    def test_future_only_block_does_not_add_a_request(self):
        history = dict(self.history)
        history[("new", "10MW")] = [dict(self.history[PENDING][-1], application_id="new",
                                          block="10MW", mw="10")]
        self.assertEqual(replay(history, CUTOFF), replay(self.history, CUTOFF))


if __name__ == "__main__":
    unittest.main()

