"""Builds the blind judging sheets for the 50 fresh questions and the first 100 again. Results already judged keep their marks.

The fresh questions pool the top 10 from the version before the fixes, the version after them and both CSV searches.
60 results from the first 100 questions are judged again, to see whether the judges are consistent.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "backend"))
from make_sheets import FOLLOW_UPS, LISTS, TOP  # noqa: E402
from places import find_places  # noqa: E402

FRESH_FOLLOW_UPS = {"and in Punjab?": "schemes for disabled people in Punjab", "only for girls": "schemes for girl students in Assam"}
SHEETS = 3


def load(path):
    return json.load(open(HERE / path, encoding="utf-8"))


def main():
    import csv
    rng = random.Random(2027)
    schemes = {s["name"]: s for s in load("../backend/schemes.json")}
    first = load("results/pool.json")
    done = {(i["question_id"], i["name"]) for i in first["items"] if i["kind"] == "result"}
    done |= {(i["question_id"], i["name"]) for i in first["wrong_place"]}
    items, wrong_place = [], []
    for test, file, sources in (("after", "questions.csv", ["results_after/ours_1.json"]),
                                ("fresh", "questions_fresh.csv", [f"results_fresh/{n}.json" for n in ("old_1", "ours_1", "ranked", "basic")])):
        found = [load(s) for s in sources]
        for q in csv.DictReader(open(HERE / file, encoding="utf-8-sig")):
            ask = q["question"]
            if q["type"] == "Follow-up question":
                ask = FRESH_FOLLOW_UPS.get(ask, "") if test == "fresh" else FOLLOW_UPS.get(ask, [""])[0]
                if not ask:
                    continue
            elif q["type"] not in LISTS:
                continue
            places = find_places(ask.replace("Gujrat", "Gujarat"))[0]
            for name in sorted({n for f in found for n in f[q["id"]]["names"][:TOP]}):
                if (q["id"], name) in done:
                    continue
                if places and schemes[name]["location"] not in (places[0], "National"):
                    wrong_place.append({"question_id": q["id"], "name": name})
                else:
                    items.append({"question_id": q["id"], "ask": ask, "name": name})
    for i in rng.sample([i for i in first["items"] if i["kind"] == "result"], 60):
        items.append({"question_id": i["question_id"], "ask": i["ask"], "name": i["name"], "repeat": i["n"]})
    rng.shuffle(items)
    out = HERE / "results_after" / "sheets"
    out.mkdir(exist_ok=True)
    for n, item in enumerate(items):
        item["n"] = n
    asks = sorted({i["ask"] for i in items})
    rng.shuffle(asks)
    size, sheets, sheet = len(items) / SHEETS, [], []
    for ask in asks:
        sheet.append(ask)
        if sum(i["ask"] in sheet for i in items) >= size and len(sheets) < SHEETS - 1:
            sheets.append(sheet)
            sheet = []
    sheets.append(sheet)
    for number, sheet in enumerate(sheets, 1):
        lines = []
        for ask in sheet:
            lines.append(f"\n### QUESTION: {ask}")
            for i in (i for i in items if i["ask"] == ask):
                s = schemes[i["name"]]
                flat = lambda text, most: " ".join(text.split())[:most]
                lines.append(f"{i['n']} | {s['name']} [{s['location']}] || {flat(s['objective'], 400)} || WHO: {flat(s['eligibility'], 900)}")
        (out / f"result_{number}.txt").write_text("\n".join(lines), encoding="utf-8")
        print(number, sum(i["ask"] in sheet for i in items))
    json.dump({"items": items, "wrong_place": wrong_place}, open(HERE / "results_after" / "pool.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(len(items), "to judge;", len(wrong_place), "wrong state")


if __name__ == "__main__":
    main()
