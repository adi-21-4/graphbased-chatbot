"""The two text searches our system is compared with. Both search one CSV file holding the same 4,687 schemes.

Basic:  keeps the rows that contain every word asked for, in file order. Like filtering a spreadsheet.
Ranked: BM25, the standard way to rank text by how well the words match, with word endings removed
        so that "farmers" also finds "farmer".
"""
import csv
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import snowballstemmer
from rank_bm25 import BM25Okapi

HERE = Path(__file__).parent
CSV_FILE = HERE / "schemes.csv"
# Words that say nothing about what is wanted. "scheme" is in nearly every row.
STOP = set("""a about all also am an and any are as at be been by can could did do does for from get give gives had has
have he help her his how i if in into is it its last list many me more most much my need needs no not number of on one
only or our out please she show so some such tell than that the their them then there these they this those to under
up want was we were what when where which who will with you your scheme schemes""".split())


def export():
    """The scheme data as a plain CSV. Our own tags and rules are left out: a CSV search wouldn't have them."""
    schemes = json.load(open(HERE.parent / "backend" / "schemes.json", encoding="utf-8"))
    with open(CSV_FILE, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["id", "name", "state", "level", "department", "category", "for", "description", "benefits",
                      "eligibility", "documents", "how_to_apply", "link"])
        for s in schemes:
            out.writerow([s["id"], s["name"], s["location"], s["level"], s["department"], ", ".join(s["categories"]),
                          ", ".join(s["beneficiaries"]), s["objective"], s["benefits"], s["eligibility"],
                          "\n".join(s["documents"]), "\n".join(f"{a['mode']}\n{a['steps']}" for a in s["apply"]),
                          s["link"]])


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower().replace("'", "").replace("’", ""))


def asked(question):
    return [w for w in words(question) if w not in STOP]


def load():
    csv.field_size_limit(10 ** 9)
    with open(CSV_FILE, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class Basic:
    def __init__(self):
        self.rows = load()
        self.names = [r["name"] for r in self.rows]
        self.text = [" ".join(r.values()).lower() for r in self.rows]

    def search(self, question):
        """Returns (names in order, how many matched)."""
        wanted = asked(question)
        found = [n for n, t in zip(self.names, self.text) if wanted and all(w in t for w in wanted)]
        return found, len(found)


class Ranked:
    def __init__(self):
        self.rows = load()
        self.names = [r["name"] for r in self.rows]
        stem_one = lru_cache(maxsize=None)(snowballstemmer.stemmer("english").stemWord)
        self.stem = lambda text: [stem_one(w) for w in text]
        docs = [self.stem(words(" ".join(r.values()))) for r in self.rows]
        self.sets = [set(d) for d in docs]
        self.index = BM25Okapi(docs)

    def search(self, question):
        wanted = self.stem(asked(question))
        if not wanted:
            return [], 0
        scores = self.index.get_scores(wanted)
        order = [i for i in np.argsort(-scores, kind="stable") if scores[i] > 0]
        # It ranks everything that shares a word, so its count is the rows with all of them.
        return [self.names[i] for i in order[:200]], sum(set(wanted) <= s for s in self.sets)


if __name__ == "__main__":
    export()
    for engine in (Basic(), Ranked()):
        for q in ("farmers Bihar", "schemes for boat motor"):
            names, total = engine.search(q)
            print(type(engine).__name__, q, total, names[:3])
