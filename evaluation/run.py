"""Runs every locked question through the three systems and saves the results and timings.

Start the backend first, with PORT=5055.

    python run.py csv | ours 1            the first 100 questions, saved in results/
    python run.py csv | ours 1 fresh      the fresh questions, saved in results_fresh/
    python run.py ours 1 after            the first 100 again after the fixes, saved in results_after/
    python run.py csv | ours 1 meaning    the questions for search by meaning, saved in results_meaning/
"""
import csv
import json
import os
import sys
import time
from pathlib import Path

import requests

from csv_search import Basic, Ranked

HERE = Path(__file__).parent
URL = os.environ.get("BACKEND", "http://127.0.0.1:5055")
TEST = sys.argv[3] if len(sys.argv) > 3 else sys.argv[2] if sys.argv[1:2] == ["csv"] and len(sys.argv) > 2 else ""
FOLDER = HERE / (f"results_{TEST}" if TEST else "results")
PASSES = 3
# The form's answers for the "Am I eligible" questions, in order.
PEOPLE = [
    {"state": "Rajasthan", "age": 67, "gender": "Male", "category": "OBC", "income": 80000, "groups": ["Below poverty line"]},
    {"state": "Tamil Nadu", "age": 20, "gender": "Female", "category": "SC", "income": 150000, "groups": ["Student"]},
    {"state": "Madhya Pradesh", "age": 45, "gender": "Male", "category": "General", "income": 200000, "groups": ["Farmer"]},
    {"state": "Karnataka", "age": 35, "gender": "Female", "category": "ST", "income": 60000, "groups": ["Widow"]},
    {"state": "West Bengal", "age": 30, "gender": "Male", "category": "General", "income": 100000,
     "groups": ["Disabled", "Unemployed"]},
]
FRESH_PEOPLE = [
    {"state": "Bihar", "age": 24, "gender": "Male", "category": "SC", "income": 90000, "groups": ["Unemployed"]},
    {"state": "Kerala", "age": 62, "gender": "Female", "category": "General", "income": 70000, "groups": ["Widow"]},
    {"state": "Gujarat", "age": 38, "gender": "Male", "category": "OBC", "income": 180000, "groups": ["Farmer"]},
    {"state": "Odisha", "age": 28, "gender": "Female", "category": "ST", "income": 50000,
     "groups": ["Pregnant or new mother", "Below poverty line"]},
    {"state": "Uttar Pradesh", "age": 19, "gender": "Female", "category": "General", "income": 200000,
     "groups": ["Student", "Disabled"]},
]


dropped = []


def post(path, body):
    """The development server sometimes cuts a large reply short. Count that, and ask again."""
    for _ in range(5):
        start = time.perf_counter()
        try:
            res = requests.post(URL + path, json=body, timeout=15)
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as e:
            dropped.append([path, body.get("question") or body.get("state"), type(e).__name__])
            continue
        took = time.perf_counter() - start
        res.raise_for_status()
        return res.json(), took
    raise RuntimeError(f"No full reply after 5 tries: {body}")


def ours(row, person):
    if person:
        return post("/eligibility", person)
    history = []
    if row["asked_first"]:
        first, _ = post("/ask", {"question": row["asked_first"], "history": []})
        history = [{"question": row["asked_first"], "answer": first["answer"],
                    "schemes": [s["name"] for s in first["schemes"]]}]
    return post("/ask", {"question": row["question"], "history": history})


def questions():
    file = next((f"questions_{t}.csv" for t in ("fresh", "meaning") if TEST.startswith(t)), "questions.csv")
    return list(csv.DictReader(open(HERE / file, encoding="utf-8-sig")))


def run_ours(number):
    """One pass over every question. Each pass is saved on its own."""
    people, out = iter(FRESH_PEOPLE if TEST.startswith("fresh") else PEOPLE), {}
    for r in questions():
        data, took = ours(r, next(people) if r["type"] == "Am I eligible" else None)
        out[r["id"]] = {"seconds": took, "answer": data["answer"], "mode": data.get("mode", "form"),
                        "names": [s["name"] for s in data["schemes"]],
                        "fits": [s.get("fit", "") for s in data["schemes"]][:10]}
    save(f"ours_{number}", out)
    save(f"dropped_{number}", dropped)


def run_csv():
    for key, make in (("basic", Basic), ("ranked", Ranked)):
        start = time.perf_counter()
        engine = make()
        out = {"load_seconds": time.perf_counter() - start}
        for r in questions():
            times = []
            for _ in range(PASSES):
                start = time.perf_counter()
                names, total = engine.search(r["question"])
                times.append(time.perf_counter() - start)
            out[r["id"]] = {"seconds": times, "names": names[:200], "total": total}
        save(key, out)


def save(name, data):
    FOLDER.mkdir(exist_ok=True)
    json.dump(data, open(FOLDER / f"{name}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    run_csv() if sys.argv[1] == "csv" else run_ours(sys.argv[2])
