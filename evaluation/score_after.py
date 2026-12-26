"""Scores the version after the fixes, with the pass marks in score.py.

"after": the first 100 questions again. "fresh": 50 questions locked before the fixes, never used while fixing.
"""
import csv
import json
import statistics as st

import score as s1
from score import HERE, NAMED

A, F = HERE / "results_after", HERE / "results_fresh"
# Read from the fixed version's replies.
OUR_COUNTS = {**s1.OUR_COUNTS, "43": [52], "80": [8]}
OTHER = {**s1.OTHER, "92": {"ours": True}}
RANKINGS = {"49": True, "50": True, "51": True, "52": True}
# Fresh questions with no right answer, marked by reading each reply: does it say so, without inventing anything?
FRESH_OTHER = json.load(open(F / "no_right_answer.json", encoding="utf-8")) if (F / "no_right_answer.json").exists() else {}


def load(path):
    return json.load(open(path, encoding="utf-8"))


def new_marks():
    marks = {}
    for part in (1, 2, 3):
        for n, v in csv.reader(open(A / "sheets" / f"result_{part}.answers.csv", encoding="utf-8-sig")):
            marks[int(n)] = v.strip().upper() == "Y"
    return marks


def list_scores(names, right, qid):
    got = [right[qid, n] for n in names[:10]]
    pooled = sum(v for (i, _), v in right.items() if i == qid)
    p5 = sum(got[:5]) / len(got[:5]) if got else 0
    return {"shown": len(got), "right10": sum(got), "p5": p5, "p10": sum(got) / len(got) if got else 0,
            "first": bool(got and got[0]), "empty": not got, "found": sum(got) / min(10, pooled) if pooled else None,
            "well": bool(got) and p5 >= 0.6}


def score():
    pool, marks = load(A / "pool.json"), new_marks()
    first_pool, first = load(HERE / "results" / "pool.json"), s1.judged()
    right = {(i["question_id"], i["name"]): first[i["n"]] for i in first_pool["items"] if i["kind"] == "result"}
    right |= {(i["question_id"], i["name"]): marks[i["n"]] for i in pool["items"] if "repeat" not in i}
    right |= {(i["question_id"], i["name"]): False for i in [*first_pool["wrong_place"], *pool["wrong_place"]]}
    listed = {q for q, _ in right}
    judges = s1.first_marks()
    repeats = [(judges[i["repeat"]], marks[i["n"]]) for i in pool["items"] if "repeat" in i]

    # The same schemes were judged for each group, so the true numbers are the ones in results/.
    sizes = {k: v["true"] for k, v in load(HERE / "results" / "scores.json")["sizes"].items()}
    old_rows = {r["id"]: r for r in load(HERE / "results" / "scores.json")["rows"]}
    after = [load(A / f"ours_{i}.json") for i in (1, 2, 3)]
    rows = []
    for q in csv.DictReader(open(HERE / "questions.csv", encoding="utf-8-sig")):
        k, names = q["id"], after[0][q["id"]]["names"]
        r = {"seconds": st.median(p[k]["seconds"] for p in after)}
        if k in listed or q["type"] == "Am I eligible":
            r |= list_scores(names, right, k)
        elif k in NAMED:
            r |= {"well": names == [NAMED[k]]}
        elif k in RANKINGS:
            r |= {"well": RANKINGS[k]}
        elif k in OUR_COUNTS:
            true = [sizes[g] for g in s1.COUNT_GROUPS[k]] if k != "39" else [81]
            r |= {"true": true, "given": OUR_COUNTS[k],
                  "well": all(abs(g - t) <= 0.2 * t for g, t in zip(OUR_COUNTS[k], true))}
        else:
            r |= {"well": OTHER[k]["ours"]}
        row = {"id": k, "type": q["type"], "question": q["question"], "ours": r}
        for s, old, file in (("before", "ours", "ours_1"), ("ranked", "ranked", "ranked"), ("basic", "basic", "basic")):
            row[s] = dict(old_rows[k][old])
            if "found" in row[s]:  # The new results can add right schemes to find.
                row[s] |= list_scores(load(HERE / "results" / f"{file}.json")[k]["names"], right, k)
        rows.append(row)

    systems = {"before": load(F / "old_1.json"), "ours": load(F / "ours_1.json"),
               "ranked": load(F / "ranked.json"), "basic": load(F / "basic.json")}
    passes = [load(F / f"ours_{i}.json") for i in (1, 2, 3)]
    fresh = []
    for q in csv.DictReader(open(HERE / "questions_fresh.csv", encoding="utf-8-sig")):
        k, row = q["id"], {"id": q["id"], "type": q["type"], "question": q["question"], "asked_first": q["asked_first"]}
        for s, found in systems.items():
            names = found[k]["names"]
            took = (st.median(p[k]["seconds"] for p in passes) if s == "ours" else
                    found[k]["seconds"] if s == "before" else st.median(found[k]["seconds"]))
            r = {"seconds": took}
            if q["type"] == "One scheme by name":
                # The graph adds the state to names that two states share.
                hit = lambda n: n == q["right_answer"] or n.startswith(q["right_answer"] + " (")
                r |= {"well": bool(names) and hit(names[0]) and (s in ("ranked", "basic") or len(names) == 1)}
            elif q["type"] == "No right answer":
                r |= {"well": FRESH_OTHER.get(k, {}).get(s, not names)}
            else:
                r |= list_scores(names, right, k)
            row[s] = r
        fresh.append(row)
    same = sum(a == b for a, b in repeats)
    return {"after": rows, "fresh": fresh, "repeats": {"same": same, "of": len(repeats)},
            "steady": [sum(p[k]["names"] == g[0][k]["names"] for k in p) for g in (after, passes) for p in g[1:]]}


if __name__ == "__main__":
    out = score()
    json.dump(out, open(A / "scores.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("same as first judges:", out["repeats"], "identical questions in passes 2 and 3:", out["steady"])
    for test in ("after", "fresh"):
        rows = out[test]
        print("\n", test)
        for t in [*dict.fromkeys(r["type"] for r in rows), None]:
            rs = [r for r in rows if t in (None, r["type"])]
            line = f"{(t or 'ALL')[:27]:28}{len(rs):4}"
            for s in ("before", "ours", "ranked", "basic"):
                lists = [r[s] for r in rs if "p5" in r[s]]
                line += f" | {s} {sum(r[s]['well'] for r in rs):3}" + (f" p5 {st.mean(x['p5'] for x in lists):.2f} p10 {st.mean(x['p10'] for x in lists):.2f}" if lists else "")
            print(line)
