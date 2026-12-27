"""Reformatted factual examples from CTUIL's 49th and 50th WR minutes."""
import json
import unittest

from ingest.ctuil import parse


def table(*lines):
    return "\n".join("".join(cell.ljust(33) for cell in row) for row in lines)


def wide_row(*lines):
    # Synthetic layout resembling the seven-column Western Region appendix.
    return "\n".join(f"{who:28}{mw:45}{line:57}{milestone:26}{letter}"
                     for who, mw, line, milestone, letter in lines)


class ConnectivityTest(unittest.TestCase):
    def test_khavda_ii_dates_in_different_columns(self):
        # 49th row 63, 50th row 60. PDF page numbering includes the front matter.
        schedule = table(
            ("63. GSECL", "600MW [Solar]", "Khavda-II PS", "Start date of Connectivity"),
            ("Connectivity Appl. No.-", "31-10-2025", "400 kV", "30.11.2023"),
            ("1200003331", "600 MW", "KPS2", "Likely"),
            ("", "30.05.2025", "", "Operationalization date:"),
            ("", "", "", "31.12.2025"),
        )
        actual = table(
            ("60. GSECL", "600 MW [Solar]", "Khavda II PS", "Start date of Connectivity"),
            ("Connectivity Appl. No.", "31.12.2025", "Commissioned 25.04.2025", "30.11.2023"),
            ("1200003331", "", "", "Operationalization date:"),
            ("", "", "", "02.01.2026"),
        )
        expected = dict(page=92, application_id="1200003331", mw=600,
                        station="Khavda-II", kind="schedule", event_date="2025-12-31",
                        review=[])
        self.assertEqual(list(parse([(92, schedule)])), [expected])
        self.assertEqual(list(parse([(91, actual)])), [
            dict(expected, page=91, kind="effective", event_date="2026-01-02")])

    def test_split_row_preserves_leading_zero(self):
        rows = list(parse([(91, "61. GSECL 1000MW Khavda-II PS"),
                           (92, "Connectivity: 0230700005\nLikely Operationalization date: 15.02.2026")]))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["application_id"], "0230700005")
        self.assertEqual(rows[0]["page"], 92)
        self.assertTrue(rows[0]["review"])
        self.assertEqual(rows[0]["kind"], "schedule")

    def test_juniper_different_status_by_tranche(self):
        rows = list(parse([(33, """16. Juniper Green Energy
Connectivity Appl- 2200000190 (100MW) 2200000209 (200MW)
Jam Khambhaliya PS
Operationalization date: 100 MW: 31.12.2025
Likely operationalization date: 200MW: 30.06.2026""")]))
        self.assertEqual([(r['application_id'], r['mw'], r['kind']) for r in rows],
                         [('2200000190', 100, 'effective'), ('2200000209', 200, 'schedule')])

    def test_no_other_dates_or_contact_data(self):
        data = """Contact name <person@example.org>
18. Powerica Ltd. Connectivity Appl-230700018
Jam Khambhaliya PS 53MW wind
Generation Schedule: 31.12.2025
Start date of Connectivity: 30.11.2023
Operationalization date: 31.02.2026"""
        self.assertEqual(list(parse([(35, data)])), [])
        found = list(parse([(35, data.replace("31.02.2026", "31.12.2025"))]))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['mw'], 53)
        self.assertNotIn('@', json.dumps(found))

    def test_abstains_on_conflicting_ids_or_unlabelled_dates(self):
        for body in ("Connectivity: 1200003331 (600MW) 1200003371 (600MW)",
                     "Tel: 9999999999", "Connectivity: 1200003331 and 1200003371"):
            self.assertEqual(list(parse([(1, body + "\nOperationalization date: 600MW: 02.01.2026")])), [])

    def test_wrapped_qualifier_and_separate_rows(self):
        data = """63. Connectivity Appl. No. 1200003331
Khavda-II 600 MW
Likely Operationalization date:
31.12.2025
64. Connectivity: 0230700005
Khavda-II 1000 MW
Likely    Operationalization
date: 15.02.2026"""
        rows = list(parse([(92, data)]))
        self.assertEqual([(r["kind"], r["event_date"]) for r in rows],
                         [("schedule", "2025-12-31"), ("schedule", "2026-02-15")])

    def test_no_interim_observations(self):
        data = "Connectivity: 1200003331\nOperationalization date: 31.12.2025 (interim)"
        self.assertEqual(list(parse([(1, data)])), [])

    def test_wide_layout_needs_confirmation_and_ignores_line_reference(self):
        # 50th WR, row 18. The reference to a different line is not the grantee.
        data = wide_row(
            (" 18. Powerica", "53MW", "Dedicated line", "Operationalizatio", "effective"),
            ("    Connectivity", "", "Jam Khambhaliya PS", "n date:", "connectivity of"),
            ("    Appl- 230700018", "", "application no.", "31.12.2025", "53MW w.e.f."),
            ("", "", "1200001924", "", "31.12.2025."),
        )
        self.assertEqual(list(parse([(35, data)])), [
            dict(page=35, application_id="230700018", mw=53, station="Jam Khambhaliya",
                 kind="effective", event_date="2025-12-31", review=[])])
        self.assertEqual(list(parse([(35, data.replace("w.e.f.", "dated"))])), [])

    def test_wide_layout_preserves_revised_target_and_independent_tranches(self):
        data = wide_row(
            (" 16. Juniper", "100MW", "Jam", "Operationalizatio", "effective"),
            ("    Connectivity", "200MW", "Khambhaliya PS", "n date:", "connectivity of"),
            ("    Appl- 2200000190", "", "", "100MW: 31.12.2025", "100MW w.e.f."),
            ("    (100MW)", "", "", "Likely", "31.12.2025."),
            ("    2200000209", "", "", "Operationalizatio", ""),
            ("    (200MW)", "", "", "n date:", ""),
            ("", "", "", "200MW: 30.06.2026", ""),
        )
        rows = list(parse([(33, data)]))
        self.assertEqual([(r["application_id"], r["mw"], r["kind"]) for r in rows],
                         [("2200000190", 100, "effective"), ("2200000209", 200, "schedule")])
        self.assertTrue(all(r["station"] == "Jam Khambhaliya" for r in rows))

    def test_ntpc_only_assigns_explicit_capacity(self):
        data = """Connectivity Appl. No.- 1200003585 (265MW) 1200003733 (100MW)
1200003953 (500MW- Under Regulation 37.3; 390MW- Under Regulation 37.2)
Operationalization date:
265MW:09.11.2025
100MW:09.11.2025
500MW:02.01.2026
Likely Operationalization date: 300MW+390MW: 31.03.2027"""
        rows = list(parse([(95, data)]))
        self.assertEqual([(r['application_id'], r['mw']) for r in rows],
                         [('1200003585', 265), ('1200003733', 100), ('1200003953', 500)])
        self.assertTrue(all(r['review'] for r in rows))  # Station absent.


if __name__ == '__main__':
    unittest.main()
