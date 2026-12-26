"""Writes accuracy_report.html, the main report. Print it to PDF with a browser.

    python score_after.py && python accuracy_report.py
"""
import html
import json
import random
import statistics as st
from pathlib import Path

HERE = Path(__file__).parent
D = json.load(open(HERE / "results_after" / "scores.json", encoding="utf-8"))
FRESH, AGAIN = D["fresh"], D["after"]
SYSTEMS = ("before", "ours", "ranked", "basic")
NAMES = {"before": "Before the fixes", "ours": "After the fixes", "ranked": "Ranked CSV search", "basic": "Basic CSV search"}
COLOURS = {"before": "#a9c9ee", "ours": "#257de0", "ranked": "#f47230", "basic": "#00b894"}
CSS = f"<style>\n{(HERE / 'report_style.css').read_text(encoding='utf-8')}</style>"


def well(rows, s):
    return sum(r[s]["well"] for r in rows)


def gap(rows, other):
    rng, d = random.Random(1), [r["ours"]["well"] - r[other]["well"] for r in rows]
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
    return (f'<div class="legend">' + "".join(f'<span><i style="background:{COLOURS[s]}"></i>{NAMES[s]}</span>' for s in SYSTEMS)
            + f'</div><svg viewBox="0 0 680 {y}" role="img"><line x1="{left}" y1="0" x2="{left}" y2="{y - pad + 4}" class="axis"/>'
            + "".join(out) + "</svg>")


def tiles(rows):
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><em><i style="background:{COLOURS[s]}"></i>{NAMES[s]}</em><b>{well(rows, s)}</b>'
        f'<span>of {len(rows)} answered well</span></div>' for s in SYSTEMS) + "</div>"


def quality(rows):
    lists = {s: [r[s] for r in rows if "p5" in r[s]] for s in SYSTEMS}
    n = len(lists["ours"])
    mean = lambda s, f: st.mean(x[f] for x in lists[s])
    return n, table(["", *(NAMES[s] for s in SYSTEMS)], [
        ["First 5 results that are right, on average", *(f"{mean(s, 'p5'):.0%}" for s in SYSTEMS)],
        ["First 10 results that are right, on average", *(f"{mean(s, 'p10'):.0%}" for s in SYSTEMS)],
        ["Very first result is right", *(f"{sum(x['first'] for x in lists[s])} of {n}" for s in SYSTEMS)],
        ["Right schemes in the first 10, on average", *(f"{mean(s, 'right10'):.1f}" for s in SYSTEMS)],
        ["Share of the known right schemes found*", *(f"{st.mean(x['found'] for x in lists[s] if x['found'] is not None):.0%}" for s in SYSTEMS)],
        ["No results at all", *(str(sum(x["empty"] for x in lists[s])) for s in SYSTEMS)]])


def sec(t):
    return f"{t:.2f} s" if t >= 0.1 else f"{t * 1000:.0f} ms"


def speed(rows, s):
    t = sorted(r[s]["seconds"] for r in rows)
    return [sec(st.median(t)), sec(t[int(len(t) * .95) - 1]), sec(t[-1])]


def every(rows):
    return table(["", "Question", "Before", "After", "Ranked", "Basic"], [
        [r["id"], html.escape((r["asked_first"] + " → " if r.get("asked_first") else "") + r["question"]),
         *("✓" if r[s]["well"] else "–" for s in SYSTEMS)] for r in rows], False)


by_id = {r["id"]: r for r in FRESH + AGAIN}
n_fresh, fresh_quality = quality(FRESH)
n_again, again_quality = quality(AGAIN)
f = {s: well(FRESH, s) for s in SYSTEMS}
a = {s: well(AGAIN, s) for s in SYSTEMS}
quick = {s: sum(r[s]["seconds"] < .5 for r in FRESH + AGAIN) for s in ("before", "ours")}
worse = [r for r in AGAIN + FRESH if r["before"]["well"] and not r["ours"]["well"]]
assert [r["id"] for r in worse] == ["97"], worse
times = [speed(AGAIN, s) for s in SYSTEMS], [speed(FRESH, s) for s in SYSTEMS]

page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Scheme Assistant compared with CSV text search</title>{CSS}</head><body>
<h1>Scheme Assistant compared with CSV text search</h1>
<p class="sub">Accuracy and speed on 150 questions about 4,687 Indian government schemes. 26 December 2026.</p>

<p><b>Scheme Assistant answered {f['ours']} of 50 new questions well. A good text search of the same data answered {f['ranked']}, and a basic one {f['basic']}.</b>
That is after fixing the faults found with 100 other questions. Before the fixes it answered {f['before']} of the 50. Questions with a specific word, made-up schemes and the eligibility check improved most. Ranked search is still faster, and it finds more schemes for some specific words.</p>
{tiles(FRESH)}
<p>The gain from the fixes is {f['ours'] - f['before']} questions, with a likely range of {gap(FRESH, 'before')} allowing for the luck of which questions were picked. The lead over ranked search is {f['ours'] - f['ranked']}, with a likely range of {gap(FRESH, 'ranked')}. No new question got worse from passing to failing.</p>

<h2>What was compared</h2>
{table(["System", "How it finds schemes"], [
 ["Scheme Assistant", "A Neo4j graph links each scheme to its state, department, tags and eligibility rules. Code plans plain questions, and a local language model (qwen2.5-coder 7B) plans the rest. Replies are mostly written by code from what the graph returns."],
 ["Ranked CSV search", "BM25, the standard method for ranking text by how well the words match. Word endings are removed, so “farmers” also finds “farmer”."],
 ["Basic CSV search", "Keeps the rows that contain every important word in the question, in file order. Like filtering a spreadsheet."]], False)}
<p>All three used the same schemes and the same cleaned text. The CSV has every text column, but not the tags and rules that Scheme Assistant adds.</p>
<p>This report covers Scheme Assistant without search by meaning, which was added later and has its own report (<code>meaning_report.pdf</code>).</p>

<h2>Two sets of questions</h2>
<p>The fixes were made after seeing where the first 100 questions failed, so a better score on those partly shows that known faults were repaired. The 50 new questions were fixed in a file before any code was changed. The old version was run on them first, and its answers were not read until the fixes were finished.</p>
<p>The two sets have a different mix of questions, so compare the scores within a set, not between them.</p>

<h2>What was fixed</h2>
{table(["Fault found with the first 100 questions", "What changed"], [
 ["Specific words were dropped when the model guessed a tag that didn't fit", "The word the person typed is kept, and the guessed tag is dropped"],
 ["Three named schemes weren't recognised", "Scheme names in a question are now found by code, before the model is asked. An exact name wins over a similar one"],
 ["A made-up scheme matched everything", "It says that no scheme with that name was found"],
 ["“Best matches” in the eligibility check was too generous", "A scheme with conditions the form can't check now goes under “Need checking”"],
 ["Many farmer schemes had no Farmer tag", "The tag now also comes from the eligibility rules of agriculture schemes. 133 schemes were retagged"],
 ["“Fewest” left out states with none", "States with none are listed first"],
 ["Misspelt words were often missed", "Words close to a known one are corrected"],
 ["Nothing was shown when a state had no schemes of its own", "Matching nationwide schemes are listed, and the reply says so"],
 ["Some large replies were cut off", "The app now runs on a production web server (waitress). None of the 450 replies after the fix was cut off"]], False)}

<h2>Results on the 50 new questions</h2>
<figure>{bars(FRESH)}
<figcaption>Questions answered well, by type. The groups are small, so a difference of one question means little. There are no count or ranking questions in this set.</figcaption></figure>
<h3>Quality of the lists</h3>
<p>{n_fresh} of the new questions ask for a list of schemes.</p>
{fresh_quality}
<p class="note">*Of the right schemes found by any of the four, up to 10 for each question.</p>
<p>The number of right schemes shown rose only a little. Most of the gain is from fewer wrong ones around them.</p>

<h2>The first 100 questions again</h2>
<p>{a['ours']} are now answered well, up from {a['before']}. Ranked search has {a['ranked']} and basic search {a['basic']}, the same as before the fixes. As explained above, this is a check that the known faults are repaired, not a fair measure of the gain.</p>
<figure>{bars(AGAIN)}
<figcaption>Questions answered well, by type.</figcaption></figure>
{again_quality}
<p class="note">{n_again} questions ask for a list. *Of the right schemes found by any of the four, up to 10 for each question.</p>
<p>Counts, comparisons and rankings improved from 11 to 13 of 14. Central schemes for farmers was the largest miss: it said 18 before and says {by_id['43']['ours']['given'][0]} now, and the true number is {by_id['43']['ours']['true'][0]}.</p>

<h2>Eligibility check</h2>
{table(["Right among the first 10 results", "Before", "After"], [
 ["“Best matches”, 5 new people", "15 of 34", "14 of 14"],
 ["“Best matches”, 5 people from the first 100", "15 of 38", "16 of 20"],
 ["“Need checking”, 5 new people", "6 of 16", "17 of 36"],
 ["“Need checking”, 5 people from the first 100", "7 of 12", "15 of 30"]])}
<p>“Best matches” is now a label that can mostly be trusted, but the list is much shorter: four of the five new people get only one. About half of “Need checking” is wrong, which is why it asks the person to check.</p>

<h2>Speed</h2>
{table(["", *(NAMES[s] for s in SYSTEMS)], [
 *([f"First 100 questions: {label}", *(t[i] for t in times[0])] for i, label in enumerate(("typical", "95% are faster than", "slowest"))),
 *([f"50 new questions: {label}", *(t[i] for t in times[1])] for i, label in enumerate(("typical", "95% are faster than", "slowest")))])}
<p>More questions are now answered without the language model: {quick['ours']} of 150 took under half a second, up from {quick['before']}. The rest take about 2 seconds. Ranked search still takes a few thousandths of a second.</p>
<p class="note">Measured on a laptop with an Intel i5-12450H, 16 GB of memory and an RTX 4050. Median of three passes, except the old version on the new questions, which ran once. Scheme Assistant's times include the web request; the CSV times don't.</p>

<h2>What still goes wrong</h2>
<ul>
<li><b>Everyday wording is the weakest type.</b> “I need money to buy a cow” finds schemes about feeding and breeding cows. “Our house was damaged in a flood” finds schemes for damaged crops.</li>
<li><b>Some lists are now short.</b> For “schemes for street vendors” it shows 2 schemes, both right, while ranked search shows 6 right ones among its first 10. Lawyers and sanitation workers are similar. For potters, the old version showed 7 right schemes by guessing a wider group, and the new one shows 1. This version only finds schemes that contain the word typed, not ones that say the same thing differently.</li>
<li><b>One question got worse.</b> For a 20-year-old student in Tamil Nadu, 2 of the first 5 eligibility results are right, down from 3.</li>
<li><b>Combining a topic and a group can fail,</b> as with training schemes for women in Tripura and insurance for workers in Puducherry.</li>
<li><b>Similar names need another question.</b> Two Tiatr awards share a name, so it lists both and asks which one. The strict pass mark counts that as a miss.</li>
<li><b>Some questions have no good answer in the data,</b> such as schemes for farmers in Sikkim. No system found one, and all are marked as failing.</li>
</ul>

<h2>How the test was done</h2>
<ol>
<li><b>Questions.</b> All 150 were written for this project to cover the kinds of question it is meant to answer. Each set was fixed in a file before any system was run on it.</li>
<li><b>Running.</b> Every question went to all the systems. The eligibility questions went through the app's form; the CSV searches got the same details as a sentence. The fixed version answered all 150 questions three times and found the same schemes each time.</li>
<li><b>Judging.</b> The first 10 results from each system were mixed together and marked right or wrong from the scheme's text, following written rules (<code>judging_rules.md</code>). Results for the first 100 questions were judged before the fixes and kept their marks. Another 649 were judged by AI judges (Claude), who, as before, weren't told which system or version found them. 62 more were marked wrong automatically for being from a different state.</li>
<li><b>Checking the judges.</b> A person checked 50 marks from the first 100 questions without seeing the judges' answers, and agreed on 37 (74%). In 11 of the 13 differences the person accepted a scheme the judges had rejected. The person's answers replaced the judges' for those 50. Later, 60 earlier results were mixed in with the new ones, and the judges gave all 60 the same mark as before.</li>
<li><b>Scoring.</b> The pass marks below were set after seeing the replies to the first 100 questions, but before seeing any judgement. They were not changed for the 50 new ones.</li>
<li><b>Marks by reading.</b> Rankings and questions with no right answer were marked by reading the replies.</li>
</ol>
{table(["Type", "“Answered well” means"], [
 ["Lists", "At least one result, and at least 60% of the first five are right"],
 ["Counts", "Within 20% of the true number, for both places in a comparison"],
 ["Rankings", "The first entry is right, checked by two methods that don't use Scheme Assistant's tags"],
 ["Named schemes", "That exact scheme comes first, and Scheme Assistant's reply is about it"],
 ["No right answer", "It says so, or returns nothing"]], False)}
<h3>Limits</h3>
<ul>
<li>No person has checked the marks for the 50 new questions, only some of those for the first 100.</li>
<li>Whether a scheme fits a question is partly opinion, as the person's checks show. Treat small gaps between systems as ties.</li>
<li>The new questions were written by the same author as the fixes, for this project. They are not a sample of real users' questions.</li>
<li>50 questions is a small set. Results by type are only a rough guide.</li>
</ul>

<h2>Next steps, by likely gain</h2>
<ol>
<li>Search by meaning as well as by word. This has since been added, and tested on 40 more questions in its own report (<code>meaning_report.pdf</code>).</li>
<li>Ask one or two more questions in the eligibility check, such as school class or type of work, to move schemes out of “Need checking”.</li>
<li>Test with questions from real users.</li>
</ol>

<h2>Every question</h2>
<p class="note">✓ answered well, – not. The data and code are in the project's <code>evaluation</code> folder.</p>
<h3>The 50 new questions</h3>{every(FRESH)}
<h3>The first 100 questions</h3>{every(AGAIN)}
</body></html>"""
(HERE / "accuracy_report.html").write_text(page, encoding="utf-8", newline="\n")
print("accuracy_report.html written;", f, a, gap(FRESH, "before"), gap(FRESH, "ranked"), gap(AGAIN, "before"))
