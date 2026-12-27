"""Small reconstructed layout fragments, not entire pages or PDF fixtures."""

import json
import unittest

from ingest.cea import parse


class CeaTests(unittest.TestCase):
    def test_component_not_parent_or_substation(self):
        # CEA report cecc39ad-ac58-496c-b0fb-81bb910d4a7f p.20
        text = """76  Transmission system for evacuation      Apraava     650   Aug-23  Feb-25  Jun - 26
     Fatehgarh 3- Bhadla-3 400kV D/C line   Apraava
     (Quad) line                            Energy  446      Aug-23  Feb-25  Jun - 26   584  485 389 112.14  0.00%   80 locations
77   Western Region Expansion Scheme        Apraava    1,181   Feb-24  Feb-26  Jun - 26                0.00
     765/400 kV ICT 1500 MVA                Energy   4000     Feb-24  Feb-26  Jun - 26   80% 50% 0%
     LILO of Satna-Gwalior 765 kV S/c line at Karera   Apraava Energy  85   Feb-24 Feb-26 Apr - 26 117 114 97 0.00"""
        result, lilo = parse([(20, text)])
        self.assertEqual(json.loads(json.dumps(result)), {
            "page": 20, "asset": "Fatehgarh 3- Bhadla-3 400kV D/C line (Quad) line",
            "original_month": "2025-02", "target_month": "2026-06", "length_ckm": 446,
            "towers_total": 584, "foundations": 485, "towers_erected": 389,
            "stringing_ckm": 112.14, "review": []
        })
        self.assertEqual(lilo["stringing_ckm"], 0)
        self.assertFalse(lilo["review"])

    def test_pipe_equivalent(self):
        # CEA e439c0df-dc8c-40ba-8b38-94d17faeccd2 p.18
        text = "| | Fatehgarh 3- Bhadla-3 400kV D/C line (Quad) line | Apraava Energy | 446 | | | Aug-23 | Feb-25 | Oct - 26 | 584 | 551 | 500 | 112.00 | 0.00% |"
        row, = parse([(18, text)])
        self.assertEqual(row["target_month"], "2026-10")
        self.assertEqual(row["foundations"], 551)
        self.assertEqual(row["asset"], "Fatehgarh 3- Bhadla-3 400kV D/C line (Quad) line")
        self.assertFalse(row["review"])

    def test_wrapped_suffix_and_notes(self):
        text = """   765 kV D/c line from Site A       Adani   1,005    Nov-2024 Aug-26 Sep – 27  1,300  330  220  46.40  1] ROW: clearance due Oct-27
   to Site B (Section-2)                                                           Forest 45 lines
"""
        row, = parse(iter([(4, ""), (8, text)]))
        self.assertEqual(row["page"], 8)
        self.assertEqual(row["asset"], "765 kV D/c line from Site A to Site B (Section-2)")
        self.assertEqual(row["length_ckm"], 1005)
        self.assertEqual(row["towers_total"], 1300)
        self.assertFalse(row["review"])

    def test_missing_and_implausible_fields_flagged(self):
        text = """A-B 765kV D/C line   Adani  12    Mar - 24   May-26  Jun - 26   17 14 13    0.00%
C-D 400kV D/C line   Adani  15    Mar-24  May-26 Jun-26   22 20 21 15.3
E-F 765kV D/C line   Adani  66    May-26 Jun-26   70 25 - 0.00
| G-H D/C line | Adani | 22 | | | Mar-24 | May-26 | Jun-26 | 30 | | 15 | 13.2 |"""
        a, b, c, d = parse([(7, text)])
        self.assertIsNone(a["stringing_ckm"])
        self.assertEqual(len(b["review"]), 2)
        self.assertIsNone(c["towers_erected"])
        self.assertIsNone(d["foundations"])
        self.assertEqual(d["towers_erected"], 15)
        self.assertTrue(all(row["review"] for row in (a, b, c, d)))

    def test_ignores_noncomponents(self):
        text = """11    Transmission system (SPV: A Ltd)  PowerGrid  5,100  Mar-24 May-26 Jun-26
     2 x 400kV line bays at X   PowerGrid  500  Mar-24 May-26 Jun-26   12 10 0 0.00
     400 kV line extension     PowerGrid  800  Mar-24 May-26 Jun-26        0.00
     This narrative mentions 2 line events Jan-24 and Jan-25."""
        self.assertEqual(list(parse([(1, text)])), [])

    def test_numeric_wraps_on_one_page(self):
        lines = ("Fatehgarh 3- Bhadla-3 400kV D/C line (Quad) line   Apraava Energy   446",
                 "Aug-23 Feb-25 Oct - 26", "584 551 500 112.00")
        row, = parse([(18, "\n".join(lines))])
        self.assertEqual(row["towers_erected"], 500)
        self.assertEqual(row["length_ckm"], 446)
        self.assertFalse(row["review"])
        self.assertFalse(list(parse([(17, lines[0]), (18, "\n".join(lines[1:]))])))

    def test_november_target_and_parent_continuation(self):
        # Reconstructed from CEA November 2026, p. 25. The length changed
        # since the earlier edition and should not be treated as an ID.
        text = """81 Transmission system        Apraava   650  Aug-23 Feb-25 Jan - 27
      Fatehgarh-III Transmission Ltd.)
      Fatehgarh 3- Bhadla-3 400kV D/C line      Apraava   456   Aug-23 Feb-25 Jan - 27    584  578  559  362.00   0.00%
      (Quad) line                               Energy"""
        row, = parse([(25, text)])
        self.assertEqual(row["asset"], "Fatehgarh 3- Bhadla-3 400kV D/C line (Quad) line")
        self.assertEqual(row["target_month"], "2027-01")
        self.assertEqual(row["length_ckm"], 456)
        self.assertEqual(row["stringing_ckm"], 362.0)
        self.assertFalse(row["review"])

    def test_blank_total_and_middle_progress_columns(self):
        def line(name, length, total, bases, towers, stringing):
            return (f"{name} 400 kV D/c line  PGCIL  {length}  Feb-24  Feb-26  Aug - 27"
                    f"{total:>12}{bases:>11}{towers:>9}{stringing:>10}")
        text = "\n".join([
            line("A-B", 50, 70, 69, 64, 22.3),
            line("B-C", 80, 99, 87, 50, 17.5),
            line("C-D", 378, "", 248, 104, "0.00"),
            line("D-E", "", 179, "", "", "137.00"),
        ])
        _, _, c, d = parse([(1, text)])
        self.assertIsNone(c["towers_total"])
        self.assertEqual((c["foundations"], c["towers_erected"]), (248, 104))
        self.assertIsNone(d["length_ckm"])
        self.assertIsNone(d["foundations"])
        self.assertIsNone(d["towers_erected"])
        self.assertEqual(d["stringing_ckm"], 137)
        self.assertTrue(c["review"] and d["review"])
