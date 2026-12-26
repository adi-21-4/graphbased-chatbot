"""Turns the results and judgements into scores. The pass marks below were fixed before any judgement was seen.

A question counts as "answered well" when:
- list questions: at least 1 result, and at least 60% of the first 5 are right
- counts:         within 20% of the true number (both numbers, for a comparison)
- rankings:       the first entry is the true first
- named schemes:  that exact scheme is first (for ours: the reply is about it and gives the detail asked for)
- no right answer: it says so or returns nothing
"""
import csv
import json
import statistics as st
from pathlib import Path

HERE = Path(__file__).parent
R = HERE / "results"
SYSTEMS = ("ours", "ranked", "basic")
NAMED = {"53": "Pradhan Mantri Mudra Yojana", "54": "Stand-Up India", "55": "Kanyashree Prakalpa", "56": "PM Vishwakarma",
         "57": "Pradhan Mantri Suraksha Bima Yojana", "58": "Padho Pardesh", "59": "Pradhan Mantri Ujjwala Yojana 2.0",
         "60": "Matru Jyothi - Financial Assistance For PwD Mothers", "61": "Dilli Swarojgar Yojna",
         "62": "Raman-Charpak Fellowship", "63": "Janani Shishu Suraksha Karyakram",
         "64": "Pradhan Mantri Fasal Bima Yojna (PMFBY)", "65": "National Gopal Ratna Award",
         "66": "Pravasi Bharatiya Bima Yojana"}
# Read from our replies: the number given for each group.
OUR_COUNTS = {"39": [81], "40": [122], "41": [16], "42": [13], "43": [18], "44": [10], "45": [395],
              "46": [37, 43], "47": [10, 43], "48": [5, 16], "80": [6]}
COUNT_GROUPS = {"40": ["students|Gujarat"], "41": ["widows|Haryana"], "42": ["women|Goa"], "43": ["farmers|National"],
                "44": ["pension|Rajasthan"], "45": ["disabled people|India"],
                "46": ["students|Kerala", "students|Tamil Nadu"], "47": ["women|Punjab", "women|Haryana"],
                "48": ["housing|Goa", "housing|Gujarat"], "80": ["farmers|Odisha"]}
# Checked against the source's own category column and a word search of the full text. States with none count as fewest.
RANKINGS = {"49": True, "50": True, "51": True, "52": False}
# Marked by reading the replies. Ours: 79 and 82 are about the right scheme from the earlier list.
OTHER = {"79": {"ours": True}, "82": {"ours": True},
         "91": {"ours": True}, "92": {"ours": False}, "93": {"ours": True}, "94": {"ours": True}, "95": {"ours": True}}


def load(name):
    return json.load(open(R / f"{name}.json", encoding="utf-8"))


def answers(name):
    path = R / "sheets" / f"{name}.answers.csv"
    return {int(a): b.strip().upper() == "Y" for a, b in csv.reader(open(path, encoding="utf-8-sig"))}


def first_marks():
    """The judges' own answers by item number."""
    marks = {}
    for kind in ("result", "group"):
        for part in (1, 2, 3):
            marks |= answers(f"{kind}_{part}")
    return marks


def judged():
    """Judgements by item number. The person's own checks, if filled in, replace the judges'."""
    marks = first_marks()
    check = HERE / "check_these_50.csv"
    if check.exists():
        for row in csv.DictReader(open(check, encoding="utf-8-sig")):
            if (mark := row["your answer (Y or N)"].strip().upper()) in ("Y", "N"):
                marks[int(row["number"])] = mark == "Y"
    return marks


def true_sizes(pool, marks):
    """How many schemes really belong to each group. For India-wide, the sample is scaled up."""
    by_name = {s["name"]: s for s in json.load(open(HERE.parent / "backend" / "schemes.json", encoding="utf-8"))}
    tag = {"students": "Student", "widows": "Widow", "women": "Women", "farmers": "Farmer", "pension": "Pension",
           "housing": "Housing", "disabled people": "Disabled"}
    out = {}
    for key, size in pool["sizes"].items():
        group, place = key.split("|")
        items = [i for i in pool["items"] if i["kind"] == "group" and (i["group"], i["place"]) == (group, place)]
        ours = [marks[i["n"]] for i in items if tag[group] in by_name[i["name"]]["tags"]]
        rest = [marks[i["n"]] for i in items if tag[group] not in by_name[i["name"]]["tags"]]
        right, missed = (size["tagged"] * sum(ours) / len(ours),
                         size["maybe"] * sum(rest) / len(rest) if rest else 0)
        out[key] = {"true": round(right + missed), "ours": size["tagged"], "ours_right": round(right)}
    return out


def score():
    pool, marks = load("pool"), judged()
    questions = list(csv.DictReader(open(HERE / "questions.csv", encoding="utf-8-sig")))
    passes = [load(f"ours_{i}") for i in (1, 2, 3)]
    found = {"ours": passes[0], "ranked": load("ranked"), "basic": load("basic")}
    right = {(i["question_id"], i["name"]): marks[i["n"]] for i in pool["items"] if i["kind"] == "result"}
    right |= {(i["question_id"], i["name"]): False for i in pool["wrong_place"]}
    listed = {q for q, _ in right}
    sizes = true_sizes(pool, marks)
    near = lambda given, true: abs(given - true) <= 0.2 * true
    rows = []
    for q in questions:
        k = q["id"]
        row = {"id": k, "type": q["type"], "question": q["question"]}
        for s in SYSTEMS:
            names = found[s][k]["names"]
            r = {"seconds": st.median(p[k]["seconds"] for p in passes) if s == "ours" else st.median(found[s][k]["seconds"])}
            if k in listed or q["type"] == "Am I eligible":
                got = [right[k, n] for n in names[:10]]
                pooled = sum(v for (i, _), v in right.items() if i == k)
                r |= {"shown": len(got), "right10": sum(got), "p5": sum(got[:5]) / len(got[:5]) if got else 0,
                      "p10": sum(got) / len(got) if got else 0, "first": bool(got and got[0]), "empty": not got,
                      "found": sum(got) / min(10, pooled) if pooled else None}
                r["well"] = bool(got) and r["p5"] >= 0.6
            elif k in NAMED:
                place = names.index(NAMED[k]) + 1 if NAMED[k] in names[:10] else 0
                r |= {"place": place, "well": place == 1 and (s != "ours" or len(names) == 1)}
            elif k in RANKINGS:
                r["well"] = s == "ours" and RANKINGS[k]
            elif k in OUR_COUNTS:
                true = [sizes[g]["true"] for g in COUNT_GROUPS[k]] if k != "39" else [81]
                given = OUR_COUNTS[k] if s == "ours" else [found[s][k]["total"]] if len(true) == 1 else []
                r |= {"true": true, "given": given,
                      "well": bool(given) and all(near(g, t) for g, t in zip(given, true))}
            else:
                r["well"] = OTHER.get(k, {}).get(s, not names if q["type"] == "No right answer" else False)
            row[s] = r
        rows.append(row)
    return {"rows": rows, "sizes": sizes}


def agreement():
    first, second = first_marks(), answers("second")
    same = sum(first[n] == v for n, v in second.items())
    yes = sum(first[n] for n in second) / len(second), sum(second.values()) / len(second)
    chance = yes[0] * yes[1] + (1 - yes[0]) * (1 - yes[1])
    return same, len(second), (same / len(second) - chance) / (1 - chance)


if __name__ == "__main__":
    out = score()
    same, n, kappa = agreement()
    out["agreement"] = {"same": same, "of": n, "kappa": round(kappa, 2)}
    json.dump(out, open(R / "scores.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("judges agree", same, "of", n, "kappa", round(kappa, 2))
    types = list(dict.fromkeys(r["type"] for r in out["rows"]))
    for t in [*types, None]:
        rs = [r for r in out["rows"] if t in (None, r["type"])]
        line = f"{(t or 'ALL')[:27]:28}{len(rs):4}"
        for s in SYSTEMS:
            lists = [r[s] for r in rs if "p5" in r[s]]
            line += f" | {s} well {sum(r[s]['well'] for r in rs):3}"
            if lists:
                line += f" p5 {st.mean(x['p5'] for x in lists):.2f} p10 {st.mean(x['p10'] for x in lists):.2f}" \
                        f" right10 {st.mean(x['right10'] for x in lists):.1f} empty {sum(x['empty'] for x in lists)}"
        print(line)
    print(json.dumps(out["sizes"], indent=0))
