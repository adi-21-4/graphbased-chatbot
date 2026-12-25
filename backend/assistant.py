"""Answers a question in three steps:

1. The LLM turns the question and recent conversation into a search plan (JSON).
2. Code turns the plan into a read-only Cypher query, so the LLM never writes Cypher.
3. The LLM writes the reply using only the rows that came back.
"""
import json
import re

import llm
from graph_query import get_vocabulary, run_read_query

MAX_SCHEMES = 200
SCHEMES_SHOWN_TO_LLM = 8
COUNTRY = "National"

GROUPS = {
    "department": ("LIES_UNDER", "Department"),
    "location": ("HAS_LOCATION", "Location"),
    "run_by": ("IS_UNDER", "SchemeBy"),
    "founder": ("FOUNDED_BY", "Founder"),
}

TAG_MATCH = "EXISTS { (s)-[:HAS_TAG]->(:Tag {name: tag}) }"

# Which schemes a place matches. Locations form a tree: Patna -> Bihar -> National.
WITHIN_PLACE = "EXISTS { (s)-[:HAS_LOCATION]->(:Location)-[:PART_OF*0..2]->(p:Location) WHERE p.name IN $places }"
STATEWIDE = ("EXISTS { (s)-[:HAS_LOCATION]->(:Location {kind: 'state'})<-[:PART_OF]-(p:Location) "
             "WHERE p.name IN $places }")
NATIONWIDE = "EXISTS { (s)-[:HAS_LOCATION]->(:Location {kind: 'country'}) }"
PLACE_FILTERS = {
    "within": WITHIN_PLACE,
    "statewide": STATEWIDE,
    "covering": f"({WITHIN_PLACE} OR {STATEWIDE})",
    "nationwide": NATIONWIDE,
}

# Best matches first: the plan lists the most important tag first, and each tag outweighs
# all the ones after it. Then schemes for the exact place come before statewide ones.
SCHEME_DETAILS = f"""
WITH s, [tag IN $tags WHERE {TAG_MATCH}] AS matched,
     CASE WHEN {WITHIN_PLACE} THEN 0 ELSE 1 END AS distance
WITH s, matched, distance, reduce(score = 0.0, tag IN matched | score + $weights[tag]) AS score
MATCH (s)-[:LIES_UNDER]->(d:Department), (s)-[:HAS_LOCATION]->(l:Location),
      (s)-[:IS_UNDER]->(sb:SchemeBy), (s)-[:FOUNDED_BY]->(f:Founder)
OPTIONAL MATCH (l)-[:PART_OF]->(state:Location {{kind: 'state'}})
RETURN s.name AS name, s.objective AS objective, d.name AS department,
       l.name + coalesce(', ' + state.name, '') AS location, sb.name AS run_by,
       f.name AS founder, matched
ORDER BY score DESC, distance, name LIMIT $limit"""


# ---------- Step 1: plan ----------

PLAN_PROMPT = """You turn questions about Indian government schemes into a search plan.

action:
- search: find schemes for a person, topic or place
- count: how many schemes match
- group: rank or break down schemes by a category (which department has the most...)
- details: about ONE specific scheme, named by the user or picked from an earlier list
- chat: greetings, thanks, or questions about you
- off_topic: nothing to do with schemes or welfare support (sport, weather, general knowledge).
  Questions about documents, eligibility or applying are NOT off_topic: use search or details.

Filters (leave empty when not mentioned):
- tags: who the person is and what they need. Pick only what the user said. "elderly" is
  Senior Citizen, "crops" is Agriculture. Usually one or two tags.
  Put the most defining one first: Widow before Poor, Farmer before Senior Citizen.
- locations: places the user named. For a comparison include both.
- department: only if the user names a department.
- run_by: only if the user says central, state, municipal, district, taluka or private schemes.
- scheme_name: only for details. Copy the full name from the earlier list when the user says
  "the first one", "that scheme" and so on.
- group_by: only for group.
- keywords: one or two words for something specific that no tag covers, e.g. "boat motor",
  "soil health", "startup". Otherwise leave it empty.

If the new question is a follow-up ("what about Gujarat?"), keep the earlier filters that still apply.
If it is a new topic, ignore the earlier ones.

Examples:
"schemes for farmers in Patna" -> {"action":"search","tags":["Farmer"],"locations":["Patna"],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"I'm a widow and need money" -> {"action":"search","tags":["Widow"],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"health schemes for women" -> {"action":"search","tags":["Women","Health"],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"what documents do I need for a pension scheme" -> {"action":"search","tags":["Pension"],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"help to buy a boat motor in Gujarat" -> {"action":"search","tags":["Fishing"],"locations":["Gujarat"],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":"boat motor"}
"number of central schemes" -> {"action":"count","tags":[],"locations":[],"department":"","run_by":"Central","scheme_name":"","group_by":"","keywords":""}
"which department has the most schemes" -> {"action":"group","tags":[],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"department","keywords":""}
"who won the cricket match" -> {"action":"off_topic","tags":[],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"hello" -> {"action":"chat","tags":[],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}"""


def _plan_schema(vocab):
    def one_of(values):
        return {"type": "string", "enum": ["", *values]}

    properties = {
        "action": {"type": "string", "enum": ["search", "count", "group", "details", "chat", "off_topic"]},
        "tags": {"type": "array", "items": {"type": "string", "enum": vocab["tags"]}, "maxItems": 3},
        "locations": {"type": "array", "items": {"type": "string", "enum": vocab["locations"]}, "maxItems": 3},
        "department": one_of(vocab["departments"]),
        "run_by": one_of(vocab["run_by"]),
        "scheme_name": {"type": "string"},
        "group_by": one_of(GROUPS),
        "keywords": {"type": "string"},
    }
    return {"type": "object", "properties": properties, "required": list(properties)}


def _history_text(history):
    lines = []
    for turn in history[-3:]:
        lines.append(f"User: {turn['question']}")
        names = turn["schemes"][:5]
        if names:
            lines.append("Schemes listed: " + "; ".join(f"{i}. {n}" for i, n in enumerate(names, 1)))
        else:
            lines.append(f"Assistant: {turn['answer'][:200]}")
    return "\n".join(lines)


ORDINALS = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2,
            "fourth": 3, "4th": 3, "fifth": 4, "5th": 4}


def _scheme_by_position(question, history):
    """Resolve "the second one" against the last list shown. Exact, unlike asking the LLM."""
    match = re.search(r"\b(" + "|".join(ORDINALS) + r")\s+(one|scheme|option|program)\b", question.lower())
    shown = next((t["schemes"] for t in reversed(history) if len(t["schemes"]) > 1), [])
    if match and ORDINALS[match.group(1)] < len(shown):
        return shown[ORDINALS[match.group(1)]]
    return None


def make_plan(question, history):
    vocab = get_vocabulary()
    system = (
        f"{PLAN_PROMPT}\n\nAllowed tags: {', '.join(vocab['tags'])}"
        f"\nAllowed locations: {', '.join(vocab['locations'])}"
        f"\nAllowed departments: {', '.join(vocab['departments'])}"
    )
    user = f"New question: {question}"
    if history:
        user = f"Earlier conversation:\n{_history_text(history)}\n\n{user}"
    plan = llm.ask_json(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        _plan_schema(vocab),
    )
    plan["tags"] = list(dict.fromkeys(plan["tags"]))
    plan["locations"] = list(dict.fromkeys(plan["locations"]))
    # Small models like to guess a department from the topic, which hides good results.
    said = " ".join([question, *(t["question"] for t in history[-3:])]).lower()
    if not re.search(r"\b(department|dept|ministry)", said):
        plan["department"] = ""
    # Keep only words the user really said and that a tag or place doesn't already cover.
    covered = _words(" ".join([*plan["tags"], *plan["locations"], plan["department"]]))
    plan["keywords"] = " ".join(
        w for w in re.findall(r"[a-z]{3,}", plan["keywords"].lower())
        if w in said and _singular(w) not in covered and w not in FILLER_WORDS)
    return plan


# ---------- Step 1 without the LLM ----------

FILLER_WORDS = set("""
a about all also am an and any are available be best by can compare count describe details do does
find for from get give good has have help her him his how i in india indian info information is it know list
looking many me more most much my name names need number of on one or our please run scheme schemes
show some tell that the their them there these they this to under want was we what where which who
will with yes you your money government govt support benefit benefits people person old poor year years
""".split())

# Everyday words -> tag, for keyword search only. The LLM works these out itself.
SYNONYMS = {
    "elderly": "Senior Citizen", "senior": "Senior Citizen", "woman": "Women", "female": "Women",
    "handicapped": "Disabled", "disability": "Disabled", "farming": "Farmer", "crop": "Agriculture",
    "fishing": "Fisherman", "fishermen": "Fisherman", "house": "Housing", "home": "Housing",
    "medical": "Health", "education": "Student", "job": "Employment", "business": "Entrepreneurship",
    "kid": "Child", "children": "Child", "pregnant": "Pregnant Women",
}


def _singular(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 3 else word


def keyword_plan(question):
    """A search plan from plain word matching, for when the LLM isn't available."""
    vocab = get_vocabulary()
    text = question.lower()
    words = [_singular(w) for w in re.findall(r"[a-z]+", text)]
    joined = f" {' '.join(words)} "

    def said(value):
        value_words = " ".join(_singular(w) for w in re.findall(r"[a-z]+", value.lower()))
        return f" {value_words} " in joined

    # "St" and "Sc" would match ordinary words, so those two must be in capitals.
    tags = [t for t in vocab["tags"] if (re.search(rf"\b{t}s?\b", question) if len(t) == 2 else said(t))]
    tags += [tag for word, tag in SYNONYMS.items() if word in words and tag in vocab["tags"]]
    tags = [t for t in dict.fromkeys(tags) if not any(t != other and t in other for other in tags)]
    locations = [p for p in vocab["locations"] if said(p)]
    department = next((d for d in vocab["departments"] if said(d)), "")
    run_by = next((b for b in vocab["run_by"] if re.search(rf"\b{b}\s+(government\s+)?schemes?\b", text, re.I)), "")

    used = _words(" ".join([*tags, *locations, department, run_by])) | SYNONYMS.keys()
    keywords = [w for w in words if len(w) > 2 and w not in FILLER_WORDS and w not in used]

    group_by = ""
    ranking = re.search(r"\bwhich (department|state|place|location|ministry)\b.*\b(most|highest|least)\b", text)
    if ranking:
        group_by = {"department": "department", "ministry": "founder"}.get(ranking.group(1), "location")
    action = ("group" if group_by else
              "count" if re.search(r"\b(how many|number of|count)\b", text) else "search")
    if action == "search" and not (tags or locations or department or run_by or keywords):
        action = "search" if re.search(r"\bschemes?\b", text) else "chat"
    return {"action": action, "tags": tags[:3], "locations": locations[:3], "department": department,
            "run_by": run_by, "scheme_name": "", "group_by": group_by,
            "keywords": "" if tags or group_by else " ".join(keywords[:3])}


# ---------- Step 2: query ----------

def _text_matches(keywords):
    """Names of schemes whose text contains every keyword, using the full-text index."""
    query = " AND ".join(re.findall(r"[a-z]+", keywords.lower()))
    return [r["name"] for r in run_read_query(
        "CALL db.index.fulltext.queryNodes('scheme_text', $query) YIELD node RETURN node.name AS name",
        query=query)] if query else []


def _filters(plan, tag_mode="all", place="covering"):
    # Every query gets the same parameters, because SCHEME_DETAILS uses them for ranking.
    params = {
        "tags": plan["tags"],
        "weights": {tag: 0.5 ** i for i, tag in enumerate(plan["tags"])},
        "places": plan["locations"],
    }
    where = []
    if plan["tags"]:
        where.append(f"{tag_mode}(tag IN $tags WHERE {TAG_MATCH})")
    if plan["locations"]:
        where.append(PLACE_FILTERS[place])
    if plan["department"]:
        where.append("EXISTS { (s)-[:LIES_UNDER]->(:Department {name: $department}) }")
        params["department"] = plan["department"]
    if plan["run_by"]:
        where.append("EXISTS { (s)-[:IS_UNDER]->(:SchemeBy {name: $run_by}) }")
        params["run_by"] = plan["run_by"]
    if plan.get("names"):
        where.append("s.name IN $names")
        params["names"] = plan["names"]
    clause = "MATCH (s:Scheme)" + ("\nWHERE " + "\n  AND ".join(where) if where else "")
    return clause, params


def _count(plan, **kwargs):
    clause, params = _filters(plan, **kwargs)
    return run_read_query(f"{clause}\nRETURN count(s) AS total", **params)[0]["total"]


def _words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - {"the", "scheme", "program", "of", "for", "a"}


def _closest_schemes(name):
    """The schemes whose names share the most words with what the user typed. Ties return several."""
    wanted = _words(name)
    if not wanted:
        return []
    names = [r["name"] for r in run_read_query("MATCH (s:Scheme) RETURN s.name AS name")]
    exact = [n for n in names if n.lower() == name.strip().lower()]
    if exact:
        return exact

    def score(candidate):
        words = _words(candidate)
        return len(wanted & words) / len(wanted | words)

    best = max(map(score, names), default=0)
    return [n for n in names if score(n) == best] if best >= 0.5 else []


def run_plan(plan):
    """Returns (facts for the reply, schemes to display, cypher that was run)."""
    plan = dict(plan)
    if plan["action"] == "details":
        plan["names"] = _closest_schemes(plan["scheme_name"])
        if plan["names"]:
            plan.update(tags=[], locations=[], department="", run_by="", keywords="")
        elif not plan["tags"] and not plan["locations"] and not plan["keywords"]:
            return {"problem": f"No scheme called '{plan['scheme_name']}' was found."}, [], ""

    unmatched = ""
    if plan["keywords"]:
        plan["names"] = _text_matches(plan["keywords"])
        if not plan["names"] or not _count(plan):
            plan["names"] = []
            unmatched = plan["keywords"]
            if not (plan["tags"] or plan["locations"] or plan["department"] or plan["run_by"]):
                return {"problem": f"Nothing in my data mentions '{unmatched}'."}, [], ""

    if plan["action"] == "group" and plan["group_by"]:
        rel, label = GROUPS[plan["group_by"]]
        clause, params = _filters(plan)
        cypher = (f"{clause}\nMATCH (s)-[:{rel}]->(g:{label})\n"
                  "RETURN g.name AS name, count(DISTINCT s) AS schemes ORDER BY schemes DESC, name LIMIT 10")
        return {"ranking_by": plan["group_by"], "highest_first": run_read_query(cypher, **params)}, [], cypher

    facts = {"searched_for": {k: plan[k] for k in ("tags", "locations", "department", "run_by", "keywords") if plan[k]}}
    if unmatched:
        facts["unmatched"] = unmatched
        facts["searched_for"].pop("keywords")
    # A comparison counts each place on its own, so leave out schemes shared by a whole state.
    place = "within" if len(plan["locations"]) > 1 else "covering"
    tag_mode = "all"
    total = _count(plan, place=place)
    if total == 0 and len(plan["tags"]) > 1:
        tag_mode = "any"
        total = _count(plan, tag_mode=tag_mode, place=place)
        facts["partial_matches"] = {tag: _count({**plan, "tags": [tag]}, place=place) for tag in plan["tags"]}
    facts["total_matching"] = total
    if len(plan["locations"]) > 1:
        facts["total_by_location"] = {
            name: _count({**plan, "locations": [name]}, tag_mode=tag_mode, place="within")
            for name in plan["locations"]
        }
    elif plan["locations"]:
        statewide = _count(plan, tag_mode=tag_mode, place="statewide")
        if statewide:
            facts["only_for_" + plan["locations"][0]] = total - statewide
            facts["covering_the_whole_state"] = statewide
    if plan["locations"]:
        facts["nationwide_schemes_also_available"] = _count(plan, tag_mode=tag_mode, place="nationwide")

    clause, params = _filters(plan, tag_mode=tag_mode, place=place)
    if plan["action"] == "count":
        return facts, [], f"{clause}\nRETURN count(s) AS total"
    cypher = clause + SCHEME_DETAILS
    schemes = run_read_query(cypher, limit=MAX_SCHEMES, **params)
    if plan["action"] == "details" and len(schemes) == 1:
        return {"scheme": schemes[0]}, schemes, cypher
    facts["examples"] = [
        {k: s[k] for k in ("name", "objective", "location")} for s in schemes[:SCHEMES_SHOWN_TO_LLM]
    ]
    return facts, schemes, cypher


# ---------- Step 3: answer ----------

ANSWER_PROMPT = """You are Scheme Assistant, a friendly helper for Indian government schemes.
Answer the user's question in 2 to 4 short sentences of plain text, using ONLY the facts given.
- Copy numbers and scheme names exactly. Never invent schemes, amounts, dates or websites.
- For a search, say how many were found and name the one or two best fits and what they aim to do.
  The full list is shown under your reply, so don't list them all.
- Write sentences, not lists or headings. The user cannot see these facts, so never refer to them."""

CHAT_PROMPT = """You are Scheme Assistant, a friendly helper for Indian government schemes.
Reply in one or two short sentences. You can find schemes by person (farmers, widows, students...),
topic, place or department, count and compare them, and describe one scheme."""

OFF_TOPIC_REPLY = ("I can only help with Indian government schemes. "
                   "Try something like \"schemes for students in Karnataka\".")

# Details the data doesn't have. "Which schemes apply to me" is a normal search, so it must not match.
MISSING_DATA = re.compile(
    r"eligib|criteria|documents?\b|paperwork|application|how (do|can|to|should)\b.*\bapply|where\b.*\bapply"
    r"|how much|amount|deadline|last date|website|phone|helpline", re.I)


def _missing_data_answer(facts, schemes):
    """Written by code: asked about documents, small models list plausible ones that aren't in the data."""
    text = "I don't have eligibility rules, amounts, documents, deadlines or application steps for any scheme."
    if len(schemes) == 1:
        return f"{text} For {schemes[0]['name']}, please ask the {schemes[0]['department']}."
    total = facts["total_matching"]
    return (f"{text} The {total} schemes that match are listed below with their departments, "
            "which can tell you.")


def _write_answer(question, facts):
    system = ANSWER_PROMPT
    if facts.get("covering_the_whole_state"):
        system += "\n- Say how many are only for that place and how many cover the whole state."
    if facts.get("nationwide_schemes_also_available"):
        system += "\n- Mention how many nationwide schemes also apply."
    reply = llm.ask_text([
        {"role": "system", "content": system},
        {"role": "user", "content": f"Facts: {json.dumps(facts, ensure_ascii=False)}\n\nQuestion: {question}"},
    ])
    return reply.replace("**", "")


def _nothing_found(facts):
    if "problem" in facts:
        return f"{facts['problem']} Try describing who it is for, e.g. \"pension schemes for widows\"."
    nationwide = facts.get("nationwide_schemes_also_available")
    if nationwide:
        places = " or ".join(facts["searched_for"]["locations"])
        return (f"I found no matching schemes specific to {places}, but {nationwide} nationwide schemes match. "
                "Ask again without the place name to see them.")
    return "I couldn't find any schemes matching that. Try a broader question, or fewer conditions."


def _partial_answer(facts, schemes):
    """Written by code: small models claim partial matches fit everything that was asked."""
    counts = [f"{n} for {tag}" for tag, n in facts["partial_matches"].items() if n]
    text = (f"No single scheme covers {', '.join(facts['partial_matches'])} together. "
            f"Separately, I found {', '.join(counts)}.")
    if schemes:
        best = schemes[0]
        text += (f" The closest is {best['name']}, which matches {' and '.join(best['matched'])}. "
                 f"Its aim: {best['objective'][0].lower()}{best['objective'][1:]}.")
    return text


def _plain_answer(facts):
    """A reply without the LLM."""
    if "scheme" in facts:
        s = facts["scheme"]
        return f"{s['name']}: {s['objective']}. Run by the {s['department']} ({s['location']}), founded by {s['founder']}."
    if "highest_first" in facts:
        return "\n".join(f"{r['name']}: {r['schemes']}" for r in facts["highest_first"])
    text = f"I found {facts['total_matching']} matching schemes."
    if "total_by_location" in facts:
        text += " " + ", ".join(f"{place}: {n}" for place, n in facts["total_by_location"].items()) + "."
    if facts.get("covering_the_whole_state"):
        text += f" {facts['covering_the_whole_state']} of them cover the whole state."
    if facts.get("nationwide_schemes_also_available"):
        text += f" Another {facts['nationwide_schemes_also_available']} are nationwide."
    return text


HELLO = "Hello! Ask me about government schemes, e.g. \"schemes for farmers in Bihar\"."


def _reply(question, facts, schemes, use_llm):
    if "problem" in facts or facts.get("total_matching") == 0 or facts.get("highest_first") == []:
        # With no rows to work from, a small model invents schemes, so don't ask it.
        return _nothing_found(facts)
    if schemes and MISSING_DATA.search(question):
        return _missing_data_answer(facts, schemes)
    if "partial_matches" in facts:
        return _partial_answer(facts, schemes)
    if use_llm:
        try:
            return _write_answer(question, {k: v for k, v in facts.items() if k != "unmatched"})
        except llm.LLMUnavailable as e:
            print("LLM could not write the answer:", e)
    return _plain_answer(facts)


def answer_question(question, history, use_llm=True):
    """With use_llm=True, raises llm.LLMUnavailable if the model can't be used for planning."""
    picked = _scheme_by_position(question, history)
    llm_question = question
    if picked:
        plan = {"action": "details", "tags": [], "locations": [], "department": "", "run_by": "",
                "scheme_name": picked, "group_by": "", "keywords": ""}
        llm_question = f'{question} (the user means the scheme "{picked}")'
    else:
        plan = make_plan(question, history) if use_llm else keyword_plan(question)
    print("Plan:", plan)

    if plan["action"] == "off_topic":
        return {"answer": OFF_TOPIC_REPLY, "schemes": [], "cypher": ""}
    if plan["action"] == "chat":
        reply = HELLO if not use_llm else llm.ask_text(
            [{"role": "system", "content": CHAT_PROMPT}, {"role": "user", "content": question}])
        return {"answer": reply, "schemes": [], "cypher": ""}

    facts, schemes, cypher = run_plan(plan)
    # Checked against the original question: a scheme's own name may contain words like "application".
    reply = _reply(question if MISSING_DATA.search(question) else llm_question, facts, schemes, use_llm)
    if facts.get("unmatched"):
        reply = f"Nothing in my data mentions '{facts['unmatched']}', so this is a broader search. {reply}"
    return {"answer": reply, "schemes": schemes, "cypher": cypher}
