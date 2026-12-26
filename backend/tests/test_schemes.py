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
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))

import assistant
import build_schemes as builder
import eligibility
import import_schemes as importer
import meaning
from places import find_places
from rules import read_age, read_income, read_rules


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

    def test_farmers_named_only_in_the_eligibility_text(self):
        tags = lambda text: builder.assign_tags("Seed Grant", "Grants for seeds.", ["Agriculture"], {}, text)
        self.assertIn("Farmer", tags("The applicant must be a farmer."))
        self.assertNotIn("Farmer", tags("Open to Farmer Producer Companies and fish farmers."))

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


def rules_for(text, **changes):
    scheme = {"name": "S", "location": "Bihar", "eligibility": text, "beneficiaries": ["Individual"], "tags": [], **changes}
    return read_rules(scheme)


class Rules(unittest.TestCase):
    def test_ages(self):
        for text, expected in {
            "The applicant should be between 18 and 60 years of age.": (18, 60),
            "The applicant should not be less than 60 years of age.": (60, None),
            "The applicant must not be more than 45 years old.": (None, 45),
            "The applicant should be below 40 years of age as on 1st July 2024.": (None, 39),
            "At least 21 years and not more than 50 years of age.": (21, 50),
            "35 years for Class 9 and 40 years for Class 11.": None,
        }.items():
            self.assertEqual(read_age(text), expected, text)

    def test_incomes(self):
        for text, expected in {
            "The annual family income should not exceed ₹2,50,000/-.": [250000],
            "Family income shall be less than ₹5.00 Lakhs per annum.": [500000],
            "The monthly income should not exceed ₹10,000.": [120000],
            "The annual income should be greater than 2 LPA": None,
        }.items():
            self.assertEqual(read_income(text), expected, text)

    def test_only_clear_rules_are_used(self):
        self.assertNotIn("age_max", rules_for("- The bride should be 18 years and the groom 21 years of age."))
        self.assertNotIn("gender", rules_for("- The applicant should be an ex-serviceman or his widow."))
        self.assertNotIn("categories", rules_for("- The applicant should be a woman or from a Scheduled Caste."))
        self.assertNotIn("groups", rules_for("- The applicant must be a student or youth."))
        self.assertNotIn("age_min", rules_for("- The goats should be between 12 and 18 months of age."))

    def test_unread_conditions_are_kept_word_for_word(self):
        rules = rules_for("- The applicant should be a resident of Bihar.\n- The applicant should be a farmer.\n"
                          "- The applicant should own a tractor.")
        self.assertEqual(rules["groups"], [["Farmer"]])
        self.assertEqual(rules["other"], ["The applicant should own a tractor."])


class Matching(unittest.TestCase):
    TEXT = ("- The applicant should be a widow.\n- The applicant should be 40 years of age or above.\n"
            "- The annual family income should not exceed ₹1,00,000/-.\n- The applicant should belong to the Scheduled Caste.")

    def judge(self, text=TEXT, **changes):
        rules = rules_for(text)
        links = importer.rule_links(rules)
        names = lambda rel: [link["name"] for link in links if link["rel"] == rel]
        row = {"rules": rules, "genders": names("FOR_GENDER"), "categories": names("FOR_CATEGORY"),
               "groups": [[link["condition"], link["name"]] for link in links if link["rel"] == "FOR_GROUP"],
               "aimed_at": names("AIMED_AT"), "aimed_at_categories": names("AIMED_AT_CATEGORY")}
        answers = {"age": 50, "state": "Bihar", "income": 90000, "gender": "Female", "category": "SC", "groups": ["Widow"]}
        return eligibility.judge(row, {**answers, **changes})

    def test_fits(self):
        fit, matches, to_check = self.judge()
        self.assertEqual((fit, to_check), ("likely", []))
        self.assertIn("yearly income up to ₹1,00,000", matches)

    def test_each_clear_rule_can_exclude(self):
        for change in ({"age": 39}, {"income": 100001}, {"gender": "Male"}, {"category": "OBC"}, {"groups": []}):
            self.assertEqual(self.judge(**change)[0], "no", change)

    def test_limits_are_included(self):
        self.assertEqual(self.judge(age=40, income=100000)[0], "likely")

    def test_a_skipped_question_never_excludes(self):
        for name in ("age", "income", "gender", "category", "groups"):
            self.assertEqual(self.judge(**{name: None})[0], "check", name)

    def test_age_alone_is_not_a_good_match(self):
        text = "- The applicant should be 18 years of age or above.\n- The applicant should be an AIDS patient."
        self.assertEqual(self.judge(text)[0], "check")

    def test_income_between_rural_and_urban_limits_is_checked(self):
        text = "- The annual family income should not exceed ₹98,000/- (rural) and ₹1,20,000/- (urban)."
        self.assertEqual([self.judge(text, income=i)[0] for i in (110000, 120001)], ["check", "no"])


class Read(unittest.TestCase):
    def read(self, schemes):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "schemes.json"
            path.write_text(json.dumps(schemes), encoding="utf-8")
            return importer.read_file(path)

    def test_json(self):
        rows, places = self.read(builder.build([row()], {})[0])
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


class Meaning(unittest.TestCase):
    """Schemes that say the same thing in other words. Similarities are made up, so no model or graph is needed."""

    def add(self, scores, listed=(), facts=None, matched=(), **plan):
        plan = {**assistant.EMPTY_PLAN, "meaning": "buy a cow", **plan}
        self.facts = facts if facts is not None else {"searched_for": {"tags": plan["tags"]}, "total_matching": len(listed)}

        def details(cypher, **params):
            return [{"name": n, "objective": "", "location": "National", "matched": list(matched)} for n in params["names"]]

        with patch.object(meaning, "similarities", return_value=(scores, scores)), \
                patch.object(assistant, "run_read_query", side_effect=details):
            schemes = assistant._add_similar(
                plan, self.facts, [{"name": n, "objective": "", "location": "National"} for n in listed])
        return [s["name"] for s in schemes]

    def test_adds_close_schemes_and_leaves_out_distant_ones(self):
        self.assertEqual(self.add({"Dairy Loan": 0.5, "Calf Grant": 0.4, "Road Grant": 0.34}), ["Dairy Loan", "Calf Grant"])
        self.assertEqual(self.facts["similar"], 2)

    def test_nonsense_finds_nothing(self):
        self.assertEqual(self.add({"Maths Wizard": 0.31}), [])

    def test_closest_come_first(self):
        self.assertEqual(self.add({"Cow Shelter": 0.36, "Dairy Loan": 0.5}, ["Cow Shelter"]), ["Dairy Loan", "Cow Shelter"])

    def test_wrong_guesses_are_dropped_but_said_tags_are_kept(self):
        guess = {"tags": ["Pension"], "said_tags": []}
        self.assertEqual(self.add({"Pilot Loan": 0.5}, ["Family Pension"], **guess), ["Pilot Loan"])
        self.assertIn("Family Pension", self.add({"Pilot Loan": 0.5}, ["Family Pension"], matched=["Pension"], **guess))
        said = {"tags": ["Pension"], "said_tags": ["Pension"]}
        self.assertIn("Family Pension", self.add({"Pilot Loan": 0.5}, ["Family Pension"], **said))

    def test_works_without_the_model(self):
        with patch.object(meaning, "similarities", side_effect=meaning.MeaningUnavailable("off")):
            found = assistant._add_similar({**assistant.EMPTY_PLAN, "meaning": "cow"}, {}, [{"name": "Cow Shelter"}])
        self.assertEqual(found, [{"name": "Cow Shelter"}])

    def test_topic(self):
        self.assertEqual(meaning.topic_of("schemes for barbers in Bihar?", ["bihar"]), "barbers")
        self.assertEqual(meaning.topic_of("I want to become a pilot, I live in Goa", ["goa"]), "I want to become a pilot")


class QuickPlans(unittest.TestCase):
    """Plain questions skip the LLM, but only when every word is understood."""

    def setUp(self):
        vocab = {"tags": ["Farmer", "Student", "Women", "Pension"], "locations": ["Bihar", "Goa"],
                 "departments": [], "run_by": ["Central", "State"]}
        schemes = assistant._index([
            {"name": name, "id": id_, "objective": "", "location": place} for name, id_, place in (
                ("Atal Pension Yojana", "apy", "National"), ("Pradhan Mantri Ujjwala Yojana", "pmuy", "National"),
                ("Pradhan Mantri Ujjwala Yojana 2.0", "pmuy2", "National"),
                ("Matru Jyothi - Financial Assistance For Mothers", "mj", "Kerala"),
                *((f"Pradhan Mantri {i} Yojana", str(i), "National") for i in range(20)))])
        for name, value in (("get_vocabulary", vocab), ("_all_schemes", schemes)):
            patcher = patch.object(assistant, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_plain_questions(self):
        plan = assistant.quick_plan("Show me schemes for female farmers in Patna", [])
        self.assertEqual((plan["action"], set(plan["tags"]), plan["locations"]), ("search", {"Farmer", "Women"}, ["Bihar"]))
        self.assertEqual(assistant.quick_plan("how many central schemes are there?", [])["run_by"], "Central")
        self.assertEqual(assistant.quick_plan("which state has the most schemes", [])["group_by"], "location")
        self.assertEqual(assistant.quick_plan("what is APY?", [])["scheme_name"], "APY")

    def test_anything_unclear_goes_to_the_llm(self):
        for question in ("schemes for farmers not in Bihar", "schemes for old farmers", "tractor schemes for farmers",
                         "schemes for farmers under 30", "schemes in Atlantis", "what is a pension", "schemes",
                         "documents for farmer schemes in Bihar", "बिहार schemes for farmers"):
            self.assertIsNone(assistant.quick_plan(question, []), question)

    def test_written_out_names(self):
        for question, name in (("documents for Pradhan Mantri Ujjwala Yojana 2.0", "Pradhan Mantri Ujjwala Yojana 2.0"),
                               ("documents for Pradhan Mantri Ujjwala Yojana?", "Pradhan Mantri Ujjwala Yojana"),
                               ("who can apply for Matru Jyothi in Kerala", "Matru Jyothi - Financial Assistance For Mothers")):
            plan = assistant.quick_plan(question, [])
            self.assertEqual((plan["action"], plan["names"]), ("details", [name]))

    def test_made_up_names_match_nothing(self):
        self.assertEqual(assistant._closest_schemes("Pradhan Mantri Chandrayaan Yojana"), [])
        self.assertEqual(assistant._closest_schemes("Pradhan Mantri Ujwala Yojana"), ["Pradhan Mantri Ujjwala Yojana"])

    def test_spelling(self):
        self.assertEqual(assistant.fix_spelling("shcemes for farmrs in Bihr"), "schemes for farmers in Bihr")
        self.assertEqual(assistant.fix_spelling("Pension for my Pune friend"), "Pension for my Pune friend")

    def test_eligibility_form_opens_with_the_state_filled_in(self):
        for question, known in (("which schemes am I eligible for", {}),
                                ("which schemes am I eligible for in Bihar?", {"state": "Bihar"}),
                                ("what schemes do I qualify for in Patna", {"state": "Bihar"}),
                                ("which schemes am I eligible for in Bihar or Goa", {}),
                                ("which farmer schemes am I eligible for in Bihar", None),
                                ("schemes in Bihar", None)):
            self.assertEqual(assistant._start_check(question), known, question)

    def test_follow_ups_go_to_the_llm(self):
        history = [{"question": "schemes for farmers in Bihar", "answer": "", "schemes": []}]
        self.assertIsNone(assistant.quick_plan("schemes for women", history))
        self.assertIsNotNone(assistant.quick_plan("schemes for women in Goa", history))

    def test_a_new_place_repeats_the_last_question_there(self):
        history = [{"question": "schemes for farmers in Bihar", "answer": "", "schemes": []},
                   {"question": "what about Punjab?", "answer": "", "schemes": []}]
        self.assertEqual(assistant._whole_question("and in Goa?", history), "schemes for farmers in Goa")
        for question, earlier in (("what about women in Goa", history), ("what about women", history), ("what about Goa", [])):
            self.assertEqual(assistant._whole_question(question, earlier), "")

    def test_questions_close_to_a_scheme_skip_the_llm(self):
        with patch.object(meaning, "is_sure", return_value=True) as sure, \
                patch.object(assistant, "_text_matches", return_value=["Some scheme"]):
            plan = assistant.meaning_plan("help to buy a solar pump in Bihar", [])
            self.assertEqual((plan["keywords"], plan["tags"], plan["locations"]), ("solar pump", [], ["Bihar"]))
            # A whole sentence is searched by its meaning, not by its words.
            plan = assistant.meaning_plan("my farmers pension was stopped", [])
            self.assertEqual((plan["keywords"], plan["tags"]), ("", []))
            self.assertEqual(assistant.meaning_plan("I am a farmer", [])["tags"], ["Farmer"])
            for question in ("tractor schemes in Atlantis", "tractor schemes for farmers under 30", "tractor schemes for old farmers",
                             "how many tractor schemes", "documents for a tractor", "which department has the most tractor schemes",
                             "tractors in Bihar and Goa"):
                self.assertIsNone(assistant.meaning_plan(question, []), question)
            self.assertIsNone(assistant.meaning_plan("tractor schemes", [{"question": "x", "answer": "", "schemes": []}]))
            sure.return_value = False
            self.assertIsNone(assistant.meaning_plan("tractor schemes", []))
            sure.side_effect = meaning.MeaningUnavailable("off")
            self.assertIsNone(assistant.meaning_plan("tractor schemes", []))


if __name__ == "__main__":
    unittest.main()
