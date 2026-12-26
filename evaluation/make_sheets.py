"""Builds the blind judging sheets: every result any system put in its top 10, shuffled, with no sign of who found it."""
import json
import random
import re
from pathlib import Path

HERE = Path(__file__).parent
TOP = 10
TEXT = ("name", "objective", "eligibility")
LISTS = {"Person or topic in a state", "City instead of state", "Everyday wording", "Specific word", "Am I eligible"}
CITIES = {"nashik": "Maharashtra", "kolkata": "West Bengal", "indore": "Madhya Pradesh", "coimbatore": "Tamil Nadu",
          "ahmedabad": "Gujarat", "varanasi": "Uttar Pradesh", "kochi": "Kerala", "gurugram": "Haryana",
          "hyderabad": "Telangana", "bhubaneswar": "Odisha", "gujrat": "Gujarat"}
# What a follow-up means once the earlier question is taken into account.
FOLLOW_UPS = {"what about Kerala?": ("schemes for widows in Kerala", "Kerala"),
              "only for girls": ("schemes for girl students in Assam", "Assam"),
              "and for disabled people?": ("schemes for disabled people in Delhi (pension or other)", "Delhi")}
# Groups whose true size is needed to mark the counting questions: (group, place, words that might mean it).
DISABLED = r"disab|divyang|pwd|handicap|blind|deaf|impair|differently"
STUDENT = r"student|scholar|fellowship|school|college|matric|education|intern|degree|coaching|hostel"
WOMEN = r"wom[ae]n|girl|female|mahila|widow|mother|pregnan|matern|daughter|kanya|balika|nari|bride"
HOUSING = r"hous|awas|dwelling|home|shelter"
FARMER = r"farm|kisan|krish|agricul|crop|cultivat|horticult|grower|irrigat"
GROUPS = [("students", "Gujarat", STUDENT, "Student"), ("students", "Kerala", STUDENT, "Student"),
          ("students", "Tamil Nadu", STUDENT, "Student"), ("widows", "Haryana", r"widow|vidhwa", "Widow"),
          ("women", "Goa", WOMEN, "Women"), ("women", "Punjab", WOMEN, "Women"), ("women", "Haryana", WOMEN, "Women"),
          ("farmers", "National", FARMER, "Farmer"), ("farmers", "Odisha", FARMER, "Farmer"),
          ("pension", "Rajasthan", r"pension", "Pension"), ("housing", "Goa", HOUSING, "Housing"),
          ("housing", "Gujarat", HOUSING, "Housing"), ("disabled people", None, DISABLED, "Disabled")]
SAMPLE = 80  # For the all-India group, judge this many tagged and this many untagged schemes and scale up.


def place_of(question, states):
    text = question.lower()
    return next((s for s in states if s.lower() in text), None) or next((s for c, s in CITIES.items() if c in text), None)


def main():
    rng = random.Random(2026)
    schemes = json.load(open(HERE.parent / "backend" / "schemes.json", encoding="utf-8"))
    by_name = {s["name"]: s for s in schemes}
    states = sorted({s["location"] for s in schemes} - {"National"})
    from run import questions
    found = {k: json.load(open(HERE / "results" / f"{f}.json", encoding="utf-8"))
             for k, f in (("ours", "ours_1"), ("basic", "basic"), ("ranked", "ranked"))}
    items, wrong_place = [], []
    for q in questions():
        ask, place = q["question"], place_of(q["question"], states)
        if q["type"] == "Follow-up question":
            if ask not in FOLLOW_UPS:
                continue
            ask, place = FOLLOW_UPS[ask]
        elif q["type"] not in LISTS:
            continue
        for name in sorted({n for k in found for n in found[k][q["id"]]["names"][:TOP]}):
            if place and by_name[name]["location"] not in (place, "National"):
                wrong_place.append({"question_id": q["id"], "name": name})
            else:
                items.append({"kind": "result", "question_id": q["id"], "ask": ask, "place": place or "", "name": name})
    sizes = {}
    for group, place, words, tag in GROUPS:
        here = [s for s in schemes if place in (None, s["location"])]
        tagged = [s["name"] for s in here if tag in s["tags"]]
        maybe = [s["name"] for s in here if tag not in s["tags"]
                 and re.search(words, " ".join(s[f] for f in TEXT), re.I)]
        sizes[f"{group}|{place or 'India'}"] = {"tagged": len(tagged), "maybe": len(maybe)}
        if place is None:
            tagged, maybe = rng.sample(tagged, SAMPLE), rng.sample(maybe, SAMPLE)
        items += [{"kind": "group", "group": group, "place": place or "India", "name": n} for n in tagged + maybe]
    rng.shuffle(items)
    for i, item in enumerate(items):
        item["n"] = i
    out = HERE / "results"
    json.dump({"items": items, "wrong_place": wrong_place, "sizes": sizes},
              open(out / "pool.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(items), "to judge;", len(wrong_place), "wrong state;", json.dumps(sizes))


if __name__ == "__main__":
    main()
