"""The test of search by meaning: 40 questions locked before it was written, and the first 150 again.

    python meaning_test.py sheets    writes the blind judging sheets
    python meaning_test.py           scores them, with the same pass marks as the other tests (see score.py)
"""
import csv
import json
import random
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "backend"))
import score as s1  # noqa: E402
import score_after as s2  # noqa: E402
from make_sheets import FOLLOW_UPS, LISTS, TOP  # noqa: E402
from make_sheets_after import FRESH_FOLLOW_UPS  # noqa: E402
from places import find_places  # noqa: E402

OUT, SHEETS = HERE / "results_meaning", 4
load = s2.load
TESTS = {
    "new": ("questions_meaning.csv", {"before": "results_meaning/ours_before", "now": "results_meaning/ours_1",
                                      "ranked": "results_meaning/ranked", "basic": "results_meaning/basic"}),
    "first": ("questions.csv", {"before": "results_after/ours_1", "now": "results_again/ours_1"}),
    "second": ("questions_fresh.csv", {"before": "results_fresh/ours_1", "now": "results_fresh_again/ours_1"}),
}


def earlier():
    """{(question id, scheme): right?} from the first 150 questions, with the person's checks."""
    pools = load(HERE / "results/pool.json"), load(HERE / "results_after/pool.json")
    first, second = s1.judged(), s2.new_marks()
    marks = {(i["question_id"], i["name"]): first[i["n"]] for i in pools[0]["items"] if i["kind"] == "result"}
    marks |= {(i["question_id"], i["name"]): second[i["n"]] for i in pools[1]["items"] if "repeat" not in i}
    return marks | {(i["question_id"], i["name"]): False for p in pools for i in p["wrong_place"]}


def list_questions(file):
    """(row, the question as the judges should read it) for every question that asks for a list."""
    for q in csv.DictReader(open(HERE / file, encoding="utf-8-sig")):
        ask = q["question"]
        if q["type"] == "Follow-up question":
            ask = {**{k: v[0] for k, v in FOLLOW_UPS.items()}, **(FRESH_FOLLOW_UPS if "fresh" in file else {})}.get(ask)
        elif q["type"] not in LISTS:
            ask = None
        if ask:
            yield q, ask


def sheets():
    rng = random.Random(2028)
    schemes = {s["name"]: s for s in load(HERE / "../backend/schemes.json")}
    known, items, wrong_place = earlier(), [], []
    for file, sources in TESTS.values():
        found = [load(HERE / f"{s}.json") for s in sources.values()]
        for q, ask in list_questions(file):
            places = find_places(ask.replace("Gujrat", "Gujarat"))[0]
            for name in sorted({n for f in found for n in f[q["id"]]["names"][:TOP]}):
                if (q["id"], name) in known:
                    continue
                wrong = places and schemes[name]["location"] not in (places[0], "National")
                (wrong_place if wrong else items).append({"question_id": q["id"], "ask": ask, "name": name})
    asks = {i["question_id"]: i["ask"] for i in load(HERE / "results/pool.json")["items"] if i["kind"] == "result"}
    repeats = rng.sample([k for k in known if k[0] in asks], 40)
    items += [{"question_id": q, "ask": asks[q], "name": n, "repeat": known[q, n]} for q, n in repeats]
    rng.shuffle(items)
    for n, item in enumerate(items):
        item["n"] = n
    order = sorted({i["ask"] for i in items})
    rng.shuffle(order)
    parts = [[] for _ in range(SHEETS)]
    size = lambda part: sum(i["ask"] in part for i in items)
    for ask in order:
        min(parts, key=size).append(ask)
    (OUT / "sheets").mkdir(exist_ok=True)
    flat = lambda text, most: " ".join(text.split())[:most]
    for number, part in enumerate(parts, 1):
        lines = []
        for ask in part:
            lines.append(f"\n### QUESTION: {ask}")
            for i in (i for i in items if i["ask"] == ask):
                s = schemes[i["name"]]
                lines.append(f"{i['n']} | {s['name']} [{s['location']}] || {flat(s['objective'], 400)} || WHO: {flat(s['eligibility'], 900)}")
        (OUT / "sheets" / f"result_{number}.txt").write_text("\n".join(lines), encoding="utf-8")
        print(number, size(part))
    json.dump({"items": items, "wrong_place": wrong_place}, open(OUT / "pool.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(items), "to judge;", len(wrong_place), "wrong state")


def score():
    pool, marks = load(OUT / "pool.json"), {}
    for part in range(1, SHEETS + 1):
        for n, v in csv.reader(open(OUT / "sheets" / f"result_{part}.answers.csv", encoding="utf-8-sig")):
            marks[int(n)] = v.strip().upper() == "Y"
    right = earlier() | {(i["question_id"], i["name"]): marks[i["n"]] for i in pool["items"] if "repeat" not in i}
    right |= {(i["question_id"], i["name"]): False for i in pool["wrong_place"]}
    # Some repeats had been marked wrong for their state, not judged, so they say nothing about the judges.
    by_place = {(i["question_id"], i["name"]) for f in ("results", "results_after") for i in load(HERE / f / "pool.json")["wrong_place"]}
    repeats = [i["repeat"] == marks[i["n"]] for i in pool["items"]
               if "repeat" in i and (i["question_id"], i["name"]) not in by_place]
    out = {"repeats": [sum(repeats), len(repeats)]}
    print("same as earlier judges:", out["repeats"])
    for test, (file, sources) in TESTS.items():
        found = {s: load(HERE / f"{p}.json") for s, p in sources.items()}
        asks = {q["id"] for q, _ in list_questions(file)}
        rows = []
        for q in csv.DictReader(open(HERE / file, encoding="utf-8-sig")):
            row = {k: q[k] for k in ("id", "type", "question")}
            for s, f in found.items():
                names = f[q["id"]]["names"]
                if q["id"] in asks:
                    row[s] = s2.list_scores(names, right, q["id"])
                elif test == "new":
                    row[s] = {"well": not names}
            if "now" in row:
                rows.append(row)
        out[test] = rows
        print("\n", test)
        for t in [*dict.fromkeys(r["type"] for r in rows), None]:
            rs = [r for r in rows if t in (None, r["type"])]
            line = f"{(t or 'ALL')[:27]:28}{len(rs):4}"
            for s in found:
                lists = [r[s] for r in rs if "p5" in r[s]]
                line += f" | {s} {sum(r[s]['well'] for r in rs):3}" + (
                    f" p5 {st.mean(x['p5'] for x in lists):.2f} p10 {st.mean(x['p10'] for x in lists):.2f}"
                    f" right {st.mean(x['right10'] for x in lists):.1f}" if lists else "")
            print(line)
    json.dump(out, open(OUT / "scores.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sheets() if sys.argv[1:] == ["sheets"] else score()
