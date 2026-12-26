"""Checks the scheme data code without Neo4j, the LLM or the internet.

    cd backend
    venv\\Scripts\\python -m unittest discover tests
"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import assistant
import build_schemes as builder
import import_schemes as importer
from places import find_places


def row(**changes):
    return {
        "slug": "wps", "name": "Widow Pension Scheme", "description": "A pension for widows.", "ministry": "null",
        "department": "Department Of Social Welfare, Bihar", "state": "Bihar",
        "category": "Social welfare & Empowerment, Women and Child", "beneficiary_type": "Individual, Family",
        "benefits": "1. ₹400 a month", "eligibility_text": "1. Age 18 &amp;amp; above.1. The applicant is **a widow**.\n<br>",
        "application_process": "[Online]\nStep 1: Register.\n\n[Offline]\nStep 1: Visit the office.",
        "documents_required": "1.\tAadhaar\n2.\tIncome proof", "apply_url": "https://example.gov.in/a b.pdf ",
        "official_url": "https://www.myscheme.gov.in/schemes/wps", "eligibility_age_min": "18.0",
        "eligibility_age_max": "null", "eligibility_gender": "female", "eligibility_caste": "[]",
        "eligibility_income_max": "null", "eligibility_residence": "both", "eligibility_disability": "false",
        "eligibility_bpl": "false", "scraped_at": "2026-07-05 10:07:38", **changes}


class Build(unittest.TestCase):
    def test_fields(self):
        s = builder.convert(row())
        self.assertEqual(s["eligibility"], "- Age 18 & above.\n- The applicant is a widow.")
        self.assertEqual(s["documents"], ["Aadhaar", "Income proof"])
        self.assertEqual(s["department"], "Department of Social Welfare")
        self.assertEqual([way["mode"] for way in s["apply"]], ["Online", "Offline"])
        self.assertEqual(s["link"], "https://example.gov.in/a%20b.pdf")
        self.assertLessEqual({"Widow", "Women", "Pension"}, set(s["tags"]))
        self.assertEqual(s["machine_criteria"], {"age_min": 18, "gender": "female"})

    def test_nested_lists_stay_nested(self):
        self.assertEqual(builder.to_text("1. Any one of:\n   - Artisan"), "- Any one of:\n  - Artisan")

    def test_tags_ignore_office_names_and_abbreviations(self):
        tags = builder.assign_tags("St. Mary Award", "Run by the Department of Women and Child Development.", [], {})
        self.assertEqual(tags, [])

    def test_missing_eligibility_is_left_out(self):
        schemes, left_out = builder.build([row(eligibility_text="null")], {})
        self.assertEqual(schemes, [])
        self.assertIn("missing eligibility", left_out[0])

    def test_repeats_and_shared_names(self):
        schemes, left_out = builder.build([row(), row(slug="b"), row(slug="c", state="Kerala")], {})
        self.assertEqual([s["name"] for s in schemes],
                         ["Widow Pension Scheme (Bihar)", "Widow Pension Scheme (Kerala)"])
        self.assertEqual(len(left_out), 1)

    def test_corrections(self):
        schemes, _ = builder.build([row()], {"wps": {"benefits": "- ₹1,100"}})
        self.assertEqual(schemes[0]["benefits"], "- ₹1,100")
        with self.assertRaises(SystemExit):
            builder.build([row()], {"typo": {}})


class Read(unittest.TestCase):
    def read(self, schemes):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "schemes.json"
            path.write_text(json.dumps(schemes), encoding="utf-8")
            return importer.read_file(path)

    def test_json(self):
        rows, places = self.read([builder.convert(row())])
        self.assertEqual(rows[0]["props"]["documents"], ["Aadhaar", "Income proof"])
        self.assertNotIn("machine_criteria", rows[0]["props"])
        self.assertIn({"name": "Bihar", "kind": "state", "parent": "National"}, places)

    def test_rejects_unsourced_and_repeated(self):
        good = builder.convert(row())
        for field in ("source", "collected", "eligibility"):
            bad = copy.deepcopy(good)
            bad[field] = ""
            with self.assertRaises(SystemExit):
                self.read([bad])
        with self.assertRaises(SystemExit):
            self.read([good, good])


class Answer(unittest.TestCase):
    scheme = {"name": "S", "department": "D", "source": "https://a.gov.in", "collected": "2026-07-05",
              "eligibility": "- Widows", "documents": ["Aadhaar"]}

    def test_copies_documents_and_says_how_old(self):
        text = assistant._exact_answer("what documents do I need", self.scheme)
        self.assertIn("- Aadhaar", text)
        self.assertIn("Collected on 2026-07-05", text)
        self.assertNotIn("Widows", text)

    def test_admits_unknown_exclusions(self):
        self.assertIn("doesn't list who is excluded", assistant._exact_answer("am I eligible", self.scheme))

    def test_only_likely_departments_are_offered(self):
        vocab = {"departments": ["Labour Department", "Fisheries Department"]}
        self.assertEqual(assistant._likely_departments(vocab, "schemes for labour"), [])
        self.assertEqual(assistant._likely_departments(vocab, "labour department schemes"), ["Labour Department"])

    def test_guessed_states_are_ignored(self):
        plan = {"locations": ["Nagaland"]}
        assistant._use_places_said(plan, "scholarships in Nagpur", "scholarships in Nagpur")
        self.assertEqual(plan, {"locations": ["Maharashtra"]})
        plan = {"locations": ["Punjab"]}
        assistant._use_places_said(plan, "schemes in Xyzpur", "schemes in Xyzpur")
        self.assertEqual(plan, {"locations": [], "unknown_place": True})

    def test_follow_up_keeps_the_earlier_place(self):
        plan = {"locations": ["Bihar"]}
        assistant._use_places_said(plan, "and for women?", "and for women? ; farmers in Patna")
        self.assertEqual(plan["locations"], ["Bihar"])

    def test_places(self):
        self.assertEqual(find_places("Pune or Navi Mumbai, not UP")[0], ["Maharashtra", "Uttar Pradesh"])
        self.assertEqual(find_places("help to set up a shop")[0], [])


if __name__ == "__main__":
    unittest.main()
