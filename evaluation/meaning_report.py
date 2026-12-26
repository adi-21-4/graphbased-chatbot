"""Writes meaning_report.html, the test of search by meaning. Print it to PDF with a browser.

    python meaning_test.py && python meaning_report.py
"""
import html
import json
import random
import statistics as st
from pathlib import Path

HERE = Path(__file__).parent
load = lambda name: json.load(open(HERE / name, encoding="utf-8"))
D, EARLIER = load("results_meaning/scores.json"), load("results_after/scores.json")
NEW = D["new"]
SYSTEMS = ("before", "now", "ranked", "basic")
NAMES = {"before": "Without meaning", "now": "With meaning", "ranked": "Ranked CSV search", "basic": "Basic CSV search"}
COLOURS = {"before": "#a9c9ee", "now": "#257de0", "ranked": "#f47230", "basic": "#00b894"}
RUNS = {"before": load("results_meaning/ours_before.json"), "now": load("results_meaning/ours_1.json"),
        "ranked": load("results_meaning/ranked.json"), "basic": load("results_meaning/basic.json")}
CSS = f"<style>\n{(HERE / 'report_style.css').read_text(encoding='utf-8')}</style>"
by_id = {r["id"]: r for rows in (NEW, D["first"], D["second"]) for r in rows}


def well(rows, s):
    return sum(r[s]["well"] for r in rows)


def gap(other):
    rng, d = random.Random(1), [r["now"]["well"] - r[other]["well"] for r in NEW]
    sums = sorted(sum(rng.choices(d, k=len(d))) for _ in range(10000))
    return f"{sums[250]} to {sums[9749]}"


def table(head, rows, numbers=True):
    cells = lambda tag, row: "".join(f"<{tag}>{c}</{tag}>" for c in row)
    return (f'<table class="{"num" if numbers else ""}"><thead><tr>{cells("th", head)}</tr></thead><tbody>'
            + "".join(f"<tr>{cells('td', r)}</tr>" for r in rows) + "</tbody></table>")


def bars(rows):
    left, width, bar, space, pad, y, out = 215, 400, 10, 2, 12, 6, []
    for t in dict.fromkeys(r["type"] for r in rows):
        rs = [r for r in rows if r["type"] == t]
        mid = y + 2 * (bar + space)
        out.append(f'<text x="{left - 12}" y="{mid - 1}" text-anchor="end" class="name">{html.escape(t)}</text>'
                   f'<text x="{left - 12}" y="{mid + 12}" text-anchor="end" class="note">{len(rs)} questions</text>')
        for s in SYSTEMS:
            v = well(rs, s)
            w = width * v / len(rs)
            if w:
                out.append(f'<path d="M{left} {y}h{w - 4:.1f}q4 0 4 4v{bar - 8}q0 4 -4 4H{left}z" fill="{COLOURS[s]}"/>')
            out.append(f'<text x="{left + w + 6:.1f}" y="{y + 9}" class="value">{v}</text>')
            y += bar + space
        y += pad
    return ('<div class="legend">' + "".join(f'<span><i style="background:{COLOURS[s]}"></i>{NAMES[s]}</span>' for s in SYSTEMS)
            + f'</div><svg viewBox="0 0 680 {y}" role="img"><line x1="{left}" y1="0" x2="{left}" y2="{y - pad + 4}" class="axis"/>'
            + "".join(out) + "</svg>")


def quality():
    lists = {s: [r[s] for r in NEW if "p5" in r[s]] for s in SYSTEMS}
    mean = lambda s, f: st.mean(x[f] for x in lists[s])
    return len(lists["now"]), table(["", *(NAMES[s] for s in SYSTEMS)], [
        ["First 5 results that are right, on average", *(f"{mean(s, 'p5'):.0%}" for s in SYSTEMS)],
        ["First 10 results that are right, on average", *(f"{mean(s, 'p10'):.0%}" for s in SYSTEMS)],
        ["Right schemes in the first 10, on average", *(f"{mean(s, 'right10'):.1f}" for s in SYSTEMS)],
        ["Wrong schemes in the first 10, on average", *(f"{st.mean(x['shown'] - x['right10'] for x in lists[s]):.1f}" for s in SYSTEMS)],
        ["No results at all", *(str(sum(not x["shown"] for x in lists[s])) for s in SYSTEMS)]])


def score_of(r, s):
    return f"{r[s]['right10']} of {r[s]['shown']}" if r[s]["shown"] else "nothing found"


def compare(ids):
    return table(["Question", "Without meaning", "With meaning", "Ranked CSV search"], [
        [html.escape(by_id[i]["question"]), *(score_of(by_id[i], s) for s in ("before", "now", "ranked"))] for i in ids])


def sec(t):
    return f"{t:.2f} s" if t >= 0.1 else f"{t * 1000:.0f} ms"


def times(answers):
    # The CSV searches were timed several times for each question. Scheme Assistant was timed once.
    seconds = (a["seconds"] for a in answers.values() if isinstance(a, dict))
    t = sorted(st.median(s) if isinstance(s, list) else s for s in seconds)
    return [sec(st.median(t)), sec(t[int(len(t) * .95) - 1]), sec(t[-1])]


n = {s: well(NEW, s) for s in SYSTEMS}
lists_n, quality_table = quality()
better = [r["id"] for r in NEW if r["now"]["well"] > r["before"]["well"]]
worse = [r["id"] for r in NEW if r["now"]["well"] < r["before"]["well"]]
assert worse == ["M26", "M31"] and len(better) == 12, (better, worse)

# The first 150 questions. Only list questions were scored again; every other answer has to be the same as before.
old = {"first": ("after", "results_after", "results_again"), "second": ("fresh", "results_fresh", "results_fresh_again")}
total, gained, old_times = {}, [], {}
for part, (key, was, now) in old.items():
    a, b = load(f"{was}/ours_1.json"), load(f"{now}/ours_1.json")
    scored = {r["id"]: r for r in D[part]}
    for r in EARLIER[key]:
        i = r["id"]
        if i in scored:
            assert scored[i]["before"]["well"] == r["ours"]["well"], i
            assert scored[i]["now"]["well"] >= scored[i]["before"]["well"], i
        else:
            assert i == "91" or (a[i]["answer"], a[i]["names"][:10]) == (b[i]["answer"], b[i]["names"][:10]), i
    gained += [i for i, r in scored.items() if r["now"]["well"] and not r["before"]["well"]]
    total[part] = [sum(r["ours"]["well"] for r in EARLIER[key]), len(EARLIER[key])]
    total[part].insert(1, total[part][0] + sum(r["now"]["well"] - r["before"]["well"] for r in scored.values()))
    old_times[part] = times(a), times(b)
assert sorted(gained) == sorted(["12", "67", "71", "72", "F19"]), gained
twice = load("results_meaning/ours_2.json")
assert all(twice[i]["names"] == a["names"] for i, a in RUNS["now"].items())
pool = load("results_meaning/pool.json")
judged = sum("repeat" not in i for i in pool["items"])
same, repeats = D["repeats"]
new_times = {s: times(RUNS[s]) for s in SYSTEMS}

# An example of a question that search by meaning leaves alone.
plain = next(r for r in EARLIER["after"] if r["question"] == "schemes for widows in Rajasthan")
was, now = load("results_after/ours_1.json")[plain["id"]], load("results_again/ours_1.json")[plain["id"]]
assert was["answer"] == now["answer"] and now["seconds"] < 0.5 and "similar" not in now["answer"]

tiles = '<div class="tiles">' + "".join(
    f'<div class="tile"><em><i style="background:{COLOURS[s]}"></i>{NAMES[s]}</em><b>{n[s]}</b>'
    f'<span>of {len(NEW)} answered well</span></div>' for s in SYSTEMS) + "</div>"

page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Scheme Assistant with search by meaning</title>{CSS}</head><body>
<h1>Scheme Assistant with search by meaning</h1>
<p class="sub">40 new questions, and the 150 from the main accuracy report (<code>accuracy_report.pdf</code>) again. 26 December 2026.</p>

<p><b>On 40 new questions, Scheme Assistant went from {n['before']} answered well to {n['now']} once it could search by meaning. Ranked and basic CSV search answered {n['ranked']} each.</b>
Nearly all of the gain is in questions asked in everyday words, the weakest type in the main report. Some unusual jobs still get wrong results.</p>
{tiles}
<p>The gain is {n['now'] - n['before']} questions, with a likely range of {gap('before')} allowing for the luck of which questions were picked: {len(better)} got better and {len(worse)} got worse. The lead over ranked search is {n['now'] - n['ranked']}, with a likely range of {gap('ranked')}.</p>

<h2>What was added</h2>
<p>Until now, Scheme Assistant matched words and tags. “I want to go abroad to study” found nothing, although the data has many loans for foreign study. Now it also compares meanings:</p>
<ol>
<li>When the data is imported, a small language model (embeddinggemma) turns each scheme's name and description into a list of 768 numbers. Texts with similar meanings get similar numbers. They are stored in the Neo4j graph.</li>
<li>The question is turned into numbers the same way, and Neo4j finds the closest schemes.</li>
<li>Close schemes are added to those found by words and tags, and the closest are listed first. The reply says how many were added.</li>
<li>If nothing is close enough, nothing is added. If the model guessed a group that none of the closest schemes belongs to, the guess is dropped.</li>
</ol>
<p>It runs on the same computer, so questions are still not sent to a cloud service. Plain questions such as “{html.escape(plain["question"])}” are still answered from the graph's tags when those find enough.</p>

<h2>Results on the 40 new questions</h2>
<figure>{bars(NEW)}
<figcaption>Questions answered well, by type. The groups are small, so a difference of one question means little. This set has more everyday wording than the main report's, so the totals can't be compared.</figcaption></figure>
<h3>Quality of the lists</h3>
<p>{lists_n} of the questions ask for a list of schemes.</p>
{quality_table}
<p>People now see more than twice as many right schemes. The number of wrong ones is about the same, but it is still nearly 3 in the first 10.</p>

<h3>Where it helped most</h3>
{compare(["M10", "M15", "M20", "M13", "M34"])}
<p class="note">Right schemes among the first 10 shown.</p>

<h3>Where it still fails</h3>
{compare(["M24", "M30", "M26", "M31", "M18", "M7", "M8"])}
<p class="note">Right schemes among the first 10 shown.</p>
<ul>
<li><b>Unusual jobs.</b> Actors and musicians are treated as artisans, and toddy tappers as fishermen. Ranked search answers both well, because it looks for the words themselves.</li>
<li><b>Two questions got worse.</b> For tea garden workers it now adds schemes for tea growers and factories. For girls going to college in Punjab it adds one wrong scheme to one right one, which is enough to fail.</li>
<li><b>A serious question is turned away.</b> “My husband drinks and beats me” gets the reply that it can only help with government schemes. It should point to help for women facing violence.</li>
<li><b>Narrow schemes.</b> For glasses it finds schemes that do give glasses, but only to certain workers or disabled people, so the judge marked them wrong.</li>
</ul>

<h2>The main report's 150 questions again</h2>
{table(["", "Without meaning", "With meaning"], [
 ["The 100 questions used to find faults", total["first"][0], total["first"][1]],
 ["The 50 questions used to test the fixes", total["second"][0], total["second"][1]]])}
<p>Five questions went from failing to passing, and none went the other way. Three of the five are in everyday words. These questions were used to set how close a scheme has to be, so this shows that nothing broke. It isn't a fair measure of the gain.</p>
{table(["Question", "Without meaning", "With meaning"], [[html.escape(by_id[i]["question"]), score_of(by_id[i], "before"), score_of(by_id[i], "now")] for i in ["67", "71", "72", "12", "F19", "F38", "F35"]])}
<p class="note">Right schemes among the first 10 shown. The first five now pass. The last two are the examples that led to this work: they improved but still don't pass.</p>
<p>Answers to counts, rankings, named schemes, follow-up questions and the eligibility check didn't change. “Schemes for farmers in Wakanda”, a made-up place, now gets 5 extra schemes, but the reply still says it doesn't know the state.</p>

<h2>Speed</h2>
{table(["", *(NAMES[s] for s in SYSTEMS)], [
 *([f"40 new questions: {label}", *(new_times[s][i] for s in SYSTEMS)] for i, label in enumerate(("typical", "95% are faster than", "slowest"))),
 *([f"Main report's 100: {label}", *(t[i] for t in old_times["first"]), "", ""] for i, label in enumerate(("typical", "95% are faster than", "slowest")))])}
<p>Searching by meaning adds little time, and typical answers to these questions still take about 2 seconds. Most of that is the larger language model working out the question. Ranked search is still far faster.</p>
<p>The cost is in setting up: a 621 MB download, and about 8 more minutes the first time the data is imported. Later imports only redo schemes that changed.</p>
<p class="note">Same laptop as in the main report. Scheme Assistant was timed once for each question, and the CSV searches several times. Scheme Assistant's times include the web request; the CSV times don't.</p>

<h2>How the test was done</h2>
<ol>
<li><b>Questions first.</b> The 40 questions were fixed in a file before any of the code was written. The old version and both CSV searches were run on them, and those answers weren't read until the new version was finished.</li>
<li><b>Setting it up.</b> The cut-offs were chosen with other practice questions and the main report's 150, never with these 40.</li>
<li><b>Running.</b> The finished code was recorded, then run on the 40 questions twice. It found the same schemes both times.</li>
<li><b>Judging.</b> The pass marks and judging rules are the same as in the main report. {judged} results were judged by AI judges (Claude), who weren't told which system found them. {len(pool['wrong_place'])} more were marked wrong automatically for being from a different state. Results already judged for the main report kept their marks.</li>
<li><b>Checking the judges.</b> Earlier results were mixed in, and the judges gave {same} of {repeats} the same mark as before.</li>
</ol>
<h3>Limits</h3>
<ul>
<li>No person has checked these judgements. For the main report, a person checked 50 of the marks and agreed with 37.</li>
<li>The four judges didn't treat every borderline case the same way, mainly schemes that are only for registered workers.</li>
<li>The questions were written by the same author as the code. A few are on the same subject as earlier or practice questions, such as hearing aids and cancer treatment. They are not a sample of real users' questions.</li>
<li>40 questions is a small set. Results by type are only a rough guide.</li>
</ul>

<h2>Next steps, by likely gain</h2>
<ol>
<li>Keep the job a person names, so actors and toddy tappers aren't swapped for a wider group.</li>
<li>Answer questions about violence and other emergencies with the right kind of help.</li>
<li>Drop the weaker matches from long lists.</li>
<li>Test with questions from real users, and have a person check a sample of the marks.</li>
</ol>

<h2>Every new question</h2>
<p class="note">✓ answered well, – not. The data and code are in the project's <code>evaluation</code> folder.</p>
{table(["", "Question", "Without", "With", "Ranked", "Basic"], [[r["id"], html.escape(r["question"]), *("✓" if r[s]["well"] else "–" for s in SYSTEMS)] for r in NEW], False)}
</body></html>"""
(HERE / "meaning_report.html").write_text(page, encoding="utf-8", newline="\n")
print("meaning_report.html written;", n, total, gap("before"), gap("ranked"), new_times, old_times, judged)
