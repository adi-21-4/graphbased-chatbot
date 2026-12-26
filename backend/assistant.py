"""Answers a question in three steps:

1. Code turns a question into a search plan if it understands every word, or if some scheme is clearly close
   in meaning. The LLM does it for the rest.
2. Code turns the plan into a read-only Cypher query, so the LLM never writes Cypher.
3. Code writes the reply. The LLM only does so for a specific question about one scheme.
"""
import json
import math
import re
from collections import Counter
from difflib import get_close_matches
from functools import lru_cache

import llm
import meaning
from graph_query import get_vocabulary, run_read_query
from places import STATE_OF, find_places

MAX_SCHEMES = 200
COUNTRY = "National"

GROUPS = {
    "department": ("LIES_UNDER", "Department"),
    "location": ("HAS_LOCATION", "Location"),
    "run_by": ("IS_UNDER", "SchemeBy"),
    "founder": ("FOUNDED_BY", "Founder"),
}

TAG_MATCH = "EXISTS { (s)-[:HAS_TAG]->(:Tag {name: tag}) }"

# Which schemes a place matches. Locations form a tree: Bihar -> National.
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
- locations: places the user named. For a comparison include both. For a city or
  district, use its state: Pune is Maharashtra.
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
"schemes for farmers in Bihar" -> {"action":"search","tags":["Farmer"],"locations":["Bihar"],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"I'm a widow and need money" -> {"action":"search","tags":["Widow"],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"health schemes for women" -> {"action":"search","tags":["Women","Health"],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"what documents do I need for a pension scheme" -> {"action":"search","tags":["Pension"],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"help to buy a boat motor in Gujarat" -> {"action":"search","tags":["Fisherman"],"locations":["Gujarat"],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":"boat motor"}
"how much does Atal Pension Yojana pay" -> {"action":"details","tags":[],"locations":[],"department":"","run_by":"","scheme_name":"Atal Pension Yojana","group_by":"","keywords":""}
"number of central schemes" -> {"action":"count","tags":[],"locations":[],"department":"","run_by":"Central","scheme_name":"","group_by":"","keywords":""}
"which department has the most schemes" -> {"action":"group","tags":[],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"department","keywords":""}
"who won the cricket match" -> {"action":"off_topic","tags":[],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}
"hello" -> {"action":"chat","tags":[],"locations":[],"department":"","run_by":"","scheme_name":"","group_by":"","keywords":""}"""


def _likely_departments(vocab, said):
    """There are hundreds, too many for the prompt, so offer only those sharing a word with the question."""
    if not re.search(r"\b(department|dept|ministry)", said):
        return []
    common = {"department", "dept", "ministry", "and", "government", "india"}
    asked = {_singular(w) for w in _words(said)} - common

    def shared(name):
        return len(asked & {_singular(w) for w in _words(name)})

    return sorted((d for d in vocab["departments"] if shared(d)), key=shared, reverse=True)[:30]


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


RANK_BY = {"department": "department", "ministry": "founder", "state": "location", "place": "location",
           "location": "location"}
RANKING = re.compile(rf"\bwhich ({'|'.join(RANK_BY)})\b.*\b(most|highest|least)\b", re.I)


def _names_in(question):
    """Schemes whose name, or the main part of it, is written out in the question. The longest name wins."""
    said = f" {' '.join(re.findall(r'[a-z0-9]+', question.lower()))} "
    found = [(len(alias), s["name"]) for s in _all_schemes() for alias in s["aliases"] if f" {alias} " in said]
    longest = max(found, default=(0, ""))[0]
    return list(dict.fromkeys(name for length, name in found if length == longest))


def _asks_about_one(question):
    return bool(EXACT_DATA.search(question) or ABOUT.match(question)) and not re.search(r"\bschemes\b", question, re.I)


# In so many names that they don't say which scheme is meant.
COMMON_IN_NAMES = set("""pradhan mantri mukhya mukhyamantri pm cm chief minister minister's prime yojana yojna national
state central scheme program programme mission award fund assistance""".split())


def _name_words(name, plan):
    """The words that make a name different from a plain topic such as "pension scheme in Bihar"."""
    topics = {_singular(w) for w in _words(" ".join([*plan["tags"], *plan["locations"]]))} | SYNONYMS.keys()
    return {w for w in _words(name) - COMMON_IN_NAMES - FILLER_WORDS if _singular(w) not in topics}


SCHEMES_FOR = re.compile(r"\bschemes?\s+(?:for|about|on)\s+([a-z -]+?)(?:\s+(?:in|from|near)\s.*)?\W*$", re.I)


def _named_scheme(question, plan):
    """"who is eligible for PM Kisan" names a scheme, but small models sometimes search for farmers instead."""
    asked_about = EXACT_DATA.sub(" ", question.lower())
    words = [w for w in re.findall(r"[a-z]{2,}", asked_about) if w not in FILLER_WORDS]
    topics = {_singular(w) for w in _words(" ".join([*plan["tags"], *plan["locations"]]))} | SYNONYMS.keys()
    if not words or all(_singular(w) in topics for w in words):
        return ""
    names = _closest_schemes(" ".join(words))
    return names[0] if len(names) == 1 else ""


def _use_places_said(plan, question, conversation):
    """Small models guess a state with a similar name: Nagaland for Nagpur. Returns the words used for places."""
    named, _ = find_places(question)
    mentioned, words = find_places(conversation)
    kept = [p for p in plan["locations"] if p in mentioned or (p == COUNTRY and not named)]
    if plan["locations"] and not (kept or named) and re.search(r"\b(in|near|from|at)\b", question, re.I):
        plan["unknown_place"] = True
    plan["locations"] = list(dict.fromkeys([*kept, *named]))[:3]
    return words


EMPTY_PLAN = {"action": "search", "tags": [], "locations": [], "department": "", "run_by": "", "scheme_name": "",
              "group_by": "", "keywords": ""}


def make_plan(question, history):
    conversation = " ; ".join([question, *(t["question"] for t in history[-3:])])
    said = conversation.lower()
    vocab = get_vocabulary()
    vocab = {**vocab, "departments": _likely_departments(vocab, said)}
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
    place_words = _use_places_said(plan, question, conversation)
    # A made-up name often gets swapped for a real one. Use the name only if part of it was said or listed.
    if plan["scheme_name"]:
        known = _words(said + " " + _history_text(history))
        ours = _name_words(plan["scheme_name"], plan)
        if ours and not ours & known:
            plan["scheme_name"] = ""
    if plan["action"] == "search" and EXACT_DATA.search(question) and (name := _named_scheme(question, plan)):
        plan.update(action="details", scheme_name=name)
    elif plan["action"] == "search" and _asks_about_one(question) and _name_words(plan["scheme_name"], plan):
        plan["action"] = "details"
    # Small models also mix up what to rank by, so use the word the user said.
    if plan["action"] == "group" and (ranking := RANKING.search(question)):
        plan["group_by"] = RANK_BY[ranking.group(1).lower()]
    # Keep only words the user really said and that a tag or place doesn't already cover.
    covered = _words(" ".join([*plan["tags"], *plan["locations"], *place_words, plan["department"]]))
    plan["keywords"] = " ".join(
        w for w in re.findall(r"[a-z]{3,}", plan["keywords"].lower())
        if w in said and _singular(w) not in covered and w not in FILLER_WORDS)
    # "schemes for cobblers": the model picks the nearest tag, so search for the word itself if the data has it.
    if plan["action"] == "search" and not plan["keywords"] and (asked := SCHEMES_FOR.search(question)):
        left = [w for w in re.findall(r"[a-z]{4,}", asked[1].lower())
                if _singular(w) not in {_singular(c) for c in covered} | SYNONYMS.keys() and w not in FILLER_WORDS]
        if left and _text_matches(" ".join(left)):
            plan["keywords"] = " ".join(left)
    plan["said_tags"] = [t for t in plan["tags"] if t in keyword_plan(question)["tags"]]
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
    "tribal": "ST", "labourer": "Worker", "jobless": "Unemployed",
}


def _singular(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 3 else word


@lru_cache(maxsize=1)
def _spellings():
    """(every word in the data, the words worth correcting to)"""
    vocab = get_vocabulary()
    known = {w for s in _all_schemes() for w in s["text_words"]} | _words(" ".join(STATE_OF)) | FILLER_WORDS | SYNONYMS.keys()
    targets = {"scheme", "schemes"} | SYNONYMS.keys()
    for name in [*vocab["tags"], *vocab["locations"]]:
        targets |= {w for word in re.findall(r"[a-z]{4,}", name.lower()) for w in (word, word + "s")}
    return known | targets, sorted(targets)


def fix_spelling(question):
    """"farmrs in Gujrat" -> "farmers in gujarat". Only words that appear nowhere in the data are changed."""
    known, targets = _spellings()

    def fix(match):
        word = match.group().lower()
        if word in known or _singular(word) in known:
            return match.group()
        return next(iter(get_close_matches(word, targets, 1, 0.82)), match.group())

    return re.sub(r"\b[^\W\d_]{5,}\b", fix, question)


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
    locations, place_words = find_places(question)
    department = next((d for d in vocab["departments"] if said(d)), "")
    run_by = next((b for b in vocab["run_by"] if re.search(rf"\b{b}\s+(government\s+)?schemes?\b", text, re.I)), "")

    used = _words(" ".join([*tags, *locations, *place_words, department, run_by])) | SYNONYMS.keys()
    keywords = [w for w in words if len(w) > 2 and w not in FILLER_WORDS and w not in used]

    ranking = RANKING.search(text)
    group_by = RANK_BY[ranking.group(1)] if ranking else ""
    action = ("group" if group_by else
              "count" if re.search(r"\b(how many|number of|count)\b", text) else "search")
    if action == "search" and not (tags or locations or department or run_by or keywords):
        action = "search" if re.search(r"\bschemes?\b", text) else "chat"
    return {"action": action, "tags": tags[:3], "locations": locations[:3], "department": department,
            "run_by": run_by, "scheme_name": "", "group_by": group_by,
            "keywords": "" if tags or group_by else " ".join(keywords[:3])}


# ---------- Step 1 for plain questions ----------

ABOUT = re.compile(r"^\W*(?:tell me (?:more )?about|what is|what's|details (?:of|for|about)|explain)\s+(?:the\s+)?(.+?)[\s?.!]*$", re.I)
GREETING = re.compile(r"^\W*(?:hi|hello|hey|namaste|good (?:morning|afternoon|evening))\W*$", re.I)
# Skipped by the keyword search, but they can change what is being asked.
MEANINGFUL = {"old", "poor", "year", "years", "best", "under", "person", "money"}


PLACE_ONLY = {"what", "how", "about", "and", "in", "for", "now", "ok", "okay", "same", "the"}


def _place_only(question):
    """The state in "what about Kerala?", or "" if the question says anything more."""
    places, place_words = find_places(question)
    rest = set(re.findall(r"\w+", question.lower())) - set(" ".join(place_words).split()) - PLACE_ONLY
    return places[0] if len(places) == 1 and not rest else ""


def _whole_question(question, history):
    """"what about Kerala?" after "schemes for widows in Punjab" -> "schemes for widows in Kerala"."""
    place = _place_only(question)
    before = next((t["question"] for t in reversed(history) if not _place_only(t["question"])), "") if place else ""
    words = find_places(before)[1]
    return re.sub(rf"\b{re.escape(words[0])}\b", place, before, flags=re.I) if len(words) == 1 else ""


def quick_plan(question, history):
    """A plan without the LLM, or None unless every word of the question is understood."""
    if GREETING.match(question):
        return {**EMPTY_PLAN, "action": "chat"}
    if _asks_about_one(question) and (names := _names_in(question)):
        places = find_places(question)[0]
        if len(names) > 1 and places:
            here = {s["name"] for s in _all_schemes() if s["location"] in places}
            names = [n for n in names if n in here] or names
        return {**EMPTY_PLAN, "action": "details", "scheme_name": names[0], "names": names}
    if about := ABOUT.match(question):
        name = about.group(1).strip().lower()
        if any(name in (s["name"].lower(), s["id"]) for s in _all_schemes()):
            return {**EMPTY_PLAN, "action": "details", "scheme_name": about.group(1).strip()}
        return None

    plan = keyword_plan(question)
    if EXACT_DATA.search(question) and not history and (name := _named_scheme(question, plan)):
        return {**EMPTY_PLAN, "action": "details", "scheme_name": name}
    # Numbers, such as an age, and words in other scripts need the LLM.
    if re.search(r"[^\W_a-z]", question, re.I) or plan["action"] == "chat":
        return None
    understood = _words(" ".join([*plan["tags"], *plan["locations"], *find_places(question)[1], plan["run_by"]]))
    understood |= {word for word, tag in SYNONYMS.items() if tag in plan["tags"]}
    if plan["group_by"]:
        understood |= RANK_BY.keys() | {"highest", "least"}
    understood = {_singular(w) for w in understood}
    for word in re.findall(r"[a-z]{2,}", question.lower()):
        if word in MEANINGFUL or (word not in FILLER_WORDS and _singular(word) not in understood):
            return None
    # A follow-up such as "and for women?" depends on what came before.
    if history and not (plan["tags"] and plan["locations"]):
        return None
    asks_for_schemes = re.search(r"\bschemes?\b", question, re.I)
    if not asks_for_schemes or not (plan["tags"] or plan["locations"] or plan["run_by"] or plan["action"] != "search"):
        return None
    return {**plan, "keywords": ""}


# ---------- Step 1 for questions close to a scheme in meaning ----------

FIRST_PERSON = re.compile(r"\b(?:i|me|my|we|us|our)\b", re.I)
# What the person wants to do with the thing they named: "help to buy a solar pump".
ACTION_WORDS = {"buy", "buying", "build", "building", "purchase", "start", "starting", "set", "make", "pay", "paying"}
# Counting, ranking and departments need more than a list of similar schemes.
NEEDS_LLM = re.compile(r"\b(?:most|least|fewest|highest|lowest|rank\w*|department|dept|ministry|versus|vs|not|except|without)\b", re.I)


def meaning_plan(question, history):
    """A plan without the LLM, or None unless some scheme is clearly about the same thing."""
    # Numbers, such as an age, and words in other scripts need the LLM. So does a follow-up.
    if history or EXACT_DATA.search(question) or ABOUT.match(question) or NEEDS_LLM.search(question) or re.search(
            r"[^\W_a-z]", question, re.I):
        return None
    plan = keyword_plan(question)
    places, place_words = find_places(question)
    if plan["action"] not in ("search", "chat") or len(places) > 1 or plan["run_by"]:
        return None
    if not places and re.search(r"\b(in|near|from|at)\b", question, re.I):
        return None  # It may be a place that isn't known.
    covered = {_singular(w) for w in _words(" ".join([*plan["tags"], *places, *place_words]))}
    covered |= {word for word, tag in SYNONYMS.items() if tag in plan["tags"]}
    left = [w for w in re.findall(r"[a-z]{3,}", question.lower())
            if w not in FILLER_WORDS | ACTION_WORDS and _singular(w) not in covered]
    plan.update(action="search", keywords="")
    if left and FIRST_PERSON.search(question):
        # "My husband died" says more than any one of its words, so only the meaning counts.
        plan["tags"] = []
    elif left:
        if MEANINGFUL & set(re.findall(r"[a-z]+", question.lower())) or not _text_matches(" ".join(left)):
            return None
        plan["keywords"] = " ".join(left)
    elif not plan["tags"]:
        return None
    try:
        return plan if meaning.is_sure(meaning.topic_of(question, place_words)) else None
    except meaning.MeaningUnavailable as e:
        print("Searching without meaning:", e)
        return None


# ---------- Step 2: query ----------

def _text_matches(keywords):
    """Names of schemes whose text contains every keyword, using the full-text index."""
    query = " AND ".join(re.findall(r"[a-z]+", keywords.lower()))
    return [r["name"] for r in run_read_query(
        "CALL db.index.fulltext.queryNodes('scheme_text', $query) YIELD node RETURN node.name AS name",
        query=query)] if query else []


def _keyword_matches(keywords):
    """(words, names) for all the words together, or else for the one found in the fewest schemes. None if none is."""
    if names := _text_matches(keywords):
        return keywords, names
    single = [(w, _text_matches(w)) for w in keywords.split()]
    return min(((w, names) for w, names in single if names), key=lambda found: len(found[1]), default=None)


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
    # Starting from the tag's own node avoids looking at every scheme.
    start = "MATCH (s:Scheme)"
    if plan["tags"] and tag_mode == "all":
        start = "MATCH (:Tag {name: $tags[0]})<-[:HAS_TAG]-(s:Scheme)"
        where = where if len(plan["tags"]) > 1 else where[1:]
    clause = start + ("\nWHERE " + "\n  AND ".join(where) if where else "")
    return clause, params


def _count(plan, **kwargs):
    clause, params = _filters(plan, **kwargs)
    return run_read_query(f"{clause}\nRETURN count(s) AS total", **params)[0]["total"]


def _words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - {"the", "scheme", "program", "of", "for", "a"}


RARE_NAME_WORD = 15  # in at most this many names


@lru_cache(maxsize=1)
def _all_schemes():
    """Every name and id with the words in the name. Like the vocabulary, kept until the app restarts."""
    return _index(run_read_query("MATCH (s:Scheme)-[:HAS_LOCATION]->(l:Location) "
                                 "RETURN s.name AS name, s.id AS id, s.objective AS objective, l.name AS location"))


def _index(rows):
    schemes = [{**s, "words": _words(s["name"]),
                "text_words": set(re.findall(r"[^\W\d_]+", f"{s['name']} {s.pop('objective')}".lower()))} for s in rows]
    used = Counter(w for s in schemes for w in s["words"])
    for s in schemes:
        # "Kanyashree Prakalpa (West Bengal)" and "PM-DAKSH: Skilling" are also known by the first part.
        parts = [s["name"], re.split(r"\s*[:(]|\s[-–]\s", s["name"].lstrip("\"“'"))[0]]
        parts = [re.findall(r"[a-z0-9]+", part.lower()) for part in parts]
        s["aliases"] = {" ".join(words) for words in parts
                        if len(words) > 1 and any(used[w] <= RARE_NAME_WORD and w not in FILLER_WORDS for w in words)}
    return schemes


@lru_cache(maxsize=1)
def _word_weights():
    """Rare words say more about which scheme is meant than "Pradhan Mantri" does."""
    schemes = _all_schemes()
    used = Counter(w for s in schemes for w in s["words"])
    return {w: math.log(len(schemes) / n) + 0.1 for w, n in used.items()}


def _closest_schemes(name):
    """The schemes whose names share the most words with what the user typed. Ties return several."""
    wanted = _words(name)
    if not wanted:
        return []
    schemes = _all_schemes()
    # Ids are mostly the usual abbreviation, such as "pmjjby".
    exact = [s["name"] for s in schemes if name.strip().lower() in (s["name"].lower(), s["id"])]
    if exact:
        return exact

    weights = _word_weights()
    unknown = max(weights.values(), default=1)
    # A word in no name is a spelling mistake or a sign that the scheme isn't here.
    wanted = {w if w in weights or len(w) < 5 else next(iter(get_close_matches(w, weights, 1, 0.85)), w) for w in wanted}

    def weigh(words):
        return sum(weights.get(w, unknown) for w in words)

    def score(words):
        shared = weigh(wanted & words)
        if shared < 0.6 * weigh(wanted):
            return 0
        # People shorten names: "PM Kisan" for "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)".
        shortened = 0.5 if len(wanted) > 1 and wanted <= words else 0
        return shortened + shared / weigh(wanted | words)

    scores = [score(s["words"]) for s in schemes]
    best = max(scores, default=0)
    return [s["name"] for s, n in zip(schemes, scores) if n == best] if best >= 0.5 else []


def run_plan(plan):
    """Returns (facts for the reply, schemes to display, cypher that was run)."""
    plan = dict(plan)
    if plan["action"] == "details":
        plan["names"] = plan.get("names") or _closest_schemes(plan["scheme_name"])
        if plan["names"]:
            plan.update(tags=[], locations=[], department="", run_by="", keywords="")
        elif _name_words(plan["scheme_name"], plan) or not (plan["tags"] or plan["locations"] or plan["keywords"]):
            return {"problem": f"No scheme called '{plan['scheme_name']}' was found."}, [], ""

    unmatched = ""
    if plan["keywords"]:
        said_tags = plan.get("said_tags", plan["tags"])
        matches = _keyword_matches(plan["keywords"])
        if matches:
            plan["keywords"], plan["names"] = matches
            # The word is what the person said, but some tags are guesses. When they clash, the guesses go first.
            anywhere = {**plan, "locations": []}
            if not _count(anywhere):
                plan["tags"] = said_tags if _count({**anywhere, "tags": said_tags}) else []
        else:
            unmatched = plan["keywords"]
            plan["tags"] = said_tags
            if not (plan["tags"] or plan["department"] or plan["run_by"]):
                return {"problem": f"Nothing in my data mentions '{unmatched}'."}, [], ""
    if plan["action"] == "search" and not any(
            plan.get(f) for f in ("tags", "locations", "department", "run_by", "names")) and not plan.get("everything"):
        return {"problem": "I couldn't tell which scheme or topic you mean."}, [], ""

    if plan["action"] == "group" and plan["group_by"]:
        rel, label = GROUPS[plan["group_by"]]
        clause, params = _filters(plan)
        # "National" isn't a state or place anyone would compare.
        only = "WHERE g.kind <> 'country'\n" if label == "Location" else ""
        order = "" if plan.get("least") else "DESC"
        cypher = (f"{clause}\nMATCH (s)-[:{rel}]->(g:{label})\n{only}"
                  f"RETURN g.name AS name, count(DISTINCT s) AS schemes ORDER BY schemes {order}, name LIMIT 10")
        ranking = run_read_query(cypher, **params)
        facts = {"ranking_by": plan["group_by"], "least": bool(plan.get("least")), "ranking": ranking}
        if facts["least"] and label == "Location":
            # A state with no such schemes isn't in the count, but it does have the fewest.
            some = run_read_query(cypher.replace(" LIMIT 10", ""), **params)
            states = run_read_query("MATCH (l:Location {kind: 'state'}) RETURN l.name AS name ORDER BY name")
            facts["none"] = [s["name"] for s in states if s["name"] not in {r["name"] for r in some}]
        return facts, [], cypher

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

    if not total and len(plan["locations"]) == 1 and plan["action"] == "search" and facts["nationwide_schemes_also_available"]:
        place = "nationwide"
        facts["nationwide_instead"] = True
    clause, params = _filters(plan, tag_mode=tag_mode, place=place)
    if plan["action"] == "count":
        return facts, [], f"{clause}\nRETURN count(s) AS total"
    cypher = clause + SCHEME_DETAILS
    schemes = run_read_query(cypher, limit=MAX_SCHEMES, **params)
    if plan["keywords"]:
        # The full-text index puts the closest match first.
        place_in_index = {name: i for i, name in enumerate(plan["names"])} if plan.get("names") else {}
        schemes.sort(key=lambda s: place_in_index.get(s["name"], 0))
    if plan["action"] == "details" and len(schemes) == 1:
        return {"scheme": {**schemes[0], **_full_text(schemes[0]["name"])}}, schemes, cypher
    facts["examples"] = [{k: s[k] for k in ("name", "objective", "location")} for s in schemes[:1]]
    return facts, schemes, cypher


# How much a scheme gains in the order for matching the words or tags too, not only the meaning.
WORD_BONUS, TAG_BONUS = 0.05, 0.05


def _add_similar(plan, facts, schemes):
    """Adds schemes that mean the same as the question in other words, and puts the closest first."""
    if "scheme" in facts or "ranking" in facts or len(plan["locations"]) > 1:
        return schemes
    where, params = [], {"places": plan["locations"]}
    if plan["locations"]:
        where.append(f"({PLACE_FILTERS['covering']} OR {NATIONWIDE})")
    if plan["run_by"]:
        where.append("EXISTS { (s)-[:IS_UNDER]->(:SchemeBy {name: $run_by}) }")
        params["run_by"] = plan["run_by"]
    try:
        anywhere, scores = meaning.similarities(plan["meaning"], " AND ".join(where), **params)
    except meaning.MeaningUnavailable as e:
        print("Searching without meaning:", e)
        return schemes
    def details_of(names):
        clause, params = _filters({**plan, "names": names, "tags": [], "department": "", "run_by": "", "locations": []})
        params.update(places=plan["locations"], tags=plan["tags"], weights={tag: 1.0 for tag in plan["tags"]})
        return run_read_query(clause + SCHEME_DETAILS, limit=MAX_SCHEMES, **params) if names else []

    asked = facts.get("searched_for", {})
    # Tags the person didn't say are guesses. If none of the closest schemes has them, they were wrong.
    guessed = set(plan["tags"]) - set(plan.get("said_tags", plan["tags"]))
    if guessed and not asked.get("keywords") and (near := details_of(meaning.closest(anywhere))) and not any(
            s["matched"] for s in near):
        schemes, asked["tags"], facts["total_matching"] = [], [], 0
        for about_the_guess in ("partial_matches", "nationwide_instead", "nationwide_schemes_also_available", "examples"):
            facts.pop(about_the_guess, None)
    listed = {s["name"] for s in schemes}
    similar = details_of(meaning.closest(scores))
    if plan["locations"]:
        here = [s for s in similar if s["location"].split(",")[0] in plan["locations"]]
        # Nationwide schemes are shown only when the place has nothing of its own.
        only_nationwide = not here and (not schemes or facts.get("nationwide_instead"))
        facts["similar_nationwide"] = only_nationwide
        similar = similar if only_nationwide else here
    similar = [s for s in similar if s["name"] not in listed]
    facts["similar"] = len(similar)
    bonus = 0 if "partial_matches" in facts else WORD_BONUS if asked.get("keywords") else TAG_BONUS
    schemes = sorted([*schemes, *similar], key=lambda s: -(scores.get(s["name"], 0) + bonus * (s["name"] in listed)))
    if schemes:
        facts["examples"] = [{k: s[k] for k in ("name", "objective", "location")} for s in schemes[:1]]
    return schemes[:MAX_SCHEMES]


def _full_text(name):
    """What the scheme list leaves out."""
    fields = ("benefits", "eligibility", "exclusions", "documents", "apply_modes", "apply_steps", "link",
              "source", "collected", "note", "verified", "verified_source")
    found = run_read_query("MATCH (s:Scheme {name: $name}) RETURN s {.*, vector: null} AS props", name=name)[0]["props"]
    return {field: found[field] for field in fields if found.get(field)}


# ---------- Step 3: answer ----------

ANSWER_PROMPT = """You are Scheme Assistant, a friendly helper for Indian government schemes.
Answer the user's question in 2 to 4 short sentences of plain text, using ONLY the facts given.
- Copy numbers and scheme names exactly. Never invent schemes, amounts, dates or websites.
- Write sentences, not lists or headings. The user cannot see these facts, so never refer to them."""

CHAT_PROMPT = """You are Scheme Assistant, a friendly helper for Indian government schemes.
Reply in one or two short sentences. You can find schemes by person (farmers, widows, students...),
topic, place or department, count and compare them, and describe one scheme."""

OFF_TOPIC_REPLY = ("I can only help with Indian government schemes. "
                   "Try something like \"schemes for students in Karnataka\".")

# Questions answered by copying the scheme's own text. "Which schemes apply to me" is a normal search,
# so it must not match.
EXACT_DATA = re.compile(
    r"eligib\w*|criteria|documents?\b|paperwork|application|how (do|can|to|should)\b.*\bapply|where\b.*\bapply"
    r"|how much|amount|deadline|last date|website|phone|helpline|qualify|who can"
    r"|benefits? of\b|what (?:does|do|will)\b.*\b(?:give|gives|offer|provide|pay)\b", re.I)
SECTIONS = [
    ("Who can apply", "eligibility", r"eligib|criteria|qualify|who can"),
    ("Who can't apply", "exclusions", r"eligib|criteria|qualify|who can"),
    ("Documents", "documents", r"document|paperwork"),
    ("Benefits", "benefits", r"how much|amount|benefits? of\b|\b(?:give|gives|offer|provide|pay)\b"),
    ("How to apply", "apply", r"application|\bapply"),
]
SECTION_LENGTH = 1500
SUMMARY_LENGTH = 500


def _cut(text, length=SECTION_LENGTH):
    if len(text) <= length:
        return text
    start = text[:length]
    return start.rsplit("\n" if "\n" in start else " ", 1)[0] + "\n(More on the official page.)"


def _where_to_check(scheme):
    """Every answer about one scheme says how old the facts are and where to confirm them."""
    lines = [f"Note: {scheme['note']}"] if scheme.get("note") else []
    if scheme.get("verified"):
        lines.append(f"Checked on {scheme['verified']} against {scheme['verified_source']}")
    else:
        lines.append(f"Collected on {scheme['collected']}, so please confirm before applying: {scheme['source']}")
    if scheme.get("link"):
        lines.append(f"Official link: {scheme['link']}")
    return "\n".join(lines)


def _exact_answer(question, scheme):
    """Written by code: asked about documents or amounts, small models add plausible ones that aren't there."""
    text = {field: scheme.get(field, "") for field in ("eligibility", "exclusions", "benefits")}
    text["documents"] = "\n".join(f"- {d}" for d in scheme.get("documents", []))
    text["apply"] = "\n".join(f"{mode}:\n{steps}" if mode else steps for mode, steps in
                              zip(scheme.get("apply_modes", []), scheme.get("apply_steps", [])))
    parts = [scheme["name"]]
    for title, field, asked in SECTIONS:
        if re.search(asked, question, re.I):
            if text[field]:
                parts.append(f"{title}:\n{_cut(text[field])}")
            elif field == "exclusions":
                parts.append("My data doesn't list who is excluded, so check the official page.")
            else:
                parts.append(f"{title}: not in my data.")
    if len(parts) == 1:
        parts.append("I don't have deadlines or phone numbers. The official page is the best place to check.")
    return "\n\n".join([*parts, _where_to_check(scheme)])


def _which_scheme(facts):
    return (f"That depends on the scheme, and {facts['total_matching']} match. "
            "Ask about one of the schemes below, e.g. \"documents for the first one\".")


def _for_llm(facts):
    facts = {k: v for k, v in facts.items() if k != "unmatched"}
    if "scheme" in facts:
        keep = ("name", "objective", "department", "location", "founder", "benefits", "eligibility")
        facts["scheme"] = {k: str(facts["scheme"][k])[:900] for k in keep if facts["scheme"].get(k)}
    return facts


def _write_answer(question, facts):
    system = ANSWER_PROMPT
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


# How to say the tags that describe people. The rest are topics.
PEOPLE = {
    "Artisan": "artisans", "Child": "children", "Construction Worker": "construction workers",
    "Disabled": "disabled people", "Ex-Serviceman": "ex-servicemen", "Farmer": "farmers", "Fisherman": "fishermen",
    "Girl": "girls", "Minority": "minorities", "OBC": "OBCs", "Orphan": "orphans", "Poor": "poor families",
    "Pregnant Women": "pregnant women", "Rural": "rural areas", "SC": "SCs", "ST": "STs",
    "Senior Citizen": "senior citizens", "Student": "students", "Transgender": "transgender people",
    "Unemployed": "unemployed people", "Weaver": "weavers", "Widow": "widows", "Women": "women",
    "Worker": "workers", "Youth": "young people",
}


def _similar_answer(facts, schemes):
    """For when no scheme matches the words, but some mean much the same."""
    count, place = facts["similar"], (facts.get("searched_for") or {}).get("locations")
    some = f"{count:,} {'scheme' if count == 1 else 'schemes'}"
    if facts.get("similar_nationwide"):
        text = f"I found nothing specific to {_list(place)}, but {some} for all of India {'is' if count == 1 else 'are'} close to what you asked."
    else:
        text = f"I found {some}{f' in {_list(place)}' if place else ''} close to what you asked."
    return f"{text} Check that they fit.\n\nFor example, {schemes[0]['name']}: {schemes[0]['objective']}"


def _list(names):
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _about(scheme):
    """What a scheme is, gives and asks for, in its own words."""
    parts = [scheme["name"], scheme["objective"]]
    parts += [f"{title}:\n{_cut(scheme[field], SUMMARY_LENGTH)}" for title, field in (("Benefits", "benefits"), ("Who can apply", "eligibility"))
              if scheme.get(field)]
    return "\n\n".join([*parts, _where_to_check(scheme)])


def _plain_answer(facts):
    """Written by code: instant, and it can't get a number or a name wrong."""
    if "scheme" in facts:
        s = facts["scheme"]
        text = f"{s['name']}: {s['objective'].rstrip('.')}. Run by the {s['department']} ({s['location']})."
        return f"{text}\n\n{_where_to_check(s)}"
    if "ranking" in facts:
        top = facts["ranking"]
        rest = "\n".join(f"{i}. {r['name']}: {r['schemes']:,}" for i, r in enumerate(top, 1))
        if facts.get("none"):
            some = f"\n\nAfter those, the fewest are:\n\n{rest}" if top else ""
            count = len(facts["none"])
            return f"{_list(facts['none'])} {'has' if count == 1 else 'have'} no matching schemes in my data.{some}"
        if facts["least"]:
            return f"These have the fewest schemes:\n\n{rest}"
        return f"{top[0]['name']} has the most schemes, with {top[0]['schemes']:,}.\n\n{rest}"
    asked, total = facts["searched_for"], facts["total_matching"]
    if facts.get("nationwide_instead"):
        count = facts["nationwide_schemes_also_available"]
        first = facts["examples"][0]
        return (f"I found no matching schemes specific to {asked['locations'][0]}, but "
                f"{f'{count:,} nationwide schemes match' if count > 1 else '1 nationwide scheme matches'}."
                f"\n\nFor example, {first['name']}: {first['objective']}")
    text = f"I found {total:,} {asked['run_by'].lower() + ' ' if asked.get('run_by') else ''}{'scheme' if total == 1 else 'schemes'}"
    people = [PEOPLE[tag] for tag in asked.get("tags", []) if tag in PEOPLE]
    topics = [tag.lower() for tag in asked.get("tags", []) if tag not in PEOPLE]
    if topics:
        text += f" about {_list(topics)}"
    if people:
        text += f" for {_list(people)}"
    if asked.get("locations"):
        text += f" in {_list(asked['locations'])}"
    if asked.get("department"):
        text += f" under {asked['department']}"
    if asked.get("keywords"):
        text += f" that {'mentions' if total == 1 else 'mention'} \"{asked['keywords']}\""
    text += "."
    if "total_by_location" in facts:
        text += " " + ", ".join(f"{place}: {n}" for place, n in facts["total_by_location"].items()) + "."
    if facts.get("covering_the_whole_state"):
        text += f" {facts['covering_the_whole_state']} of them cover the whole state."
    if facts.get("nationwide_schemes_also_available"):
        count = facts["nationwide_schemes_also_available"]
        text += f" Another {count:,} {'is' if count == 1 else 'are'} for all of India."
    if facts.get("similar"):
        text += f" I also added {facts['similar']:,} that {'means' if facts['similar'] == 1 else 'mean'} something similar."
    if facts.get("examples"):
        first = facts["examples"][0]
        text += f"\n\nFor example, {first['name']}: {first['objective']}"
    return text


# "Which schemes am I eligible for?" on its own can't be searched, so the app asks the person some questions.
FOR_ME = re.compile(r"(?=.*\bschemes\b|.*\bwhich scheme\b)(?=.*\b(?:i|me|my)\b)(?=.*\b(?:eligib\w*|qualify|entitled)\b)", re.I)
START_CHECK = "I can check that. Answer a few questions and I'll list the schemes that fit. You can skip any except your state."


def _start_check(question):
    """The answers to fill the form in with, or None if the question should be searched instead."""
    if not FOR_ME.search(question):
        return None
    plan = keyword_plan(question)
    if plan["tags"] or plan["department"]:
        return None
    return {"state": plan["locations"][0]} if len(plan["locations"]) == 1 else {}


HELLO = "Hello! Ask me about government schemes, e.g. \"schemes for farmers in Bihar\"."


def _reply(question, facts, schemes, use_llm):
    if facts.get("similar") and (not facts.get("total_matching") or "partial_matches" in facts or facts.get("nationwide_instead")):
        return _similar_answer(facts, schemes)
    if facts.get("nationwide_instead") and schemes and not EXACT_DATA.search(question):
        return _plain_answer(facts)
    if "problem" in facts or facts.get("total_matching") == 0 or (facts.get("ranking") == [] and not facts.get("none")):
        # With no rows to work from, a small model invents schemes, so don't ask it.
        return _nothing_found(facts)
    if schemes and EXACT_DATA.search(question):
        if "scheme" not in facts and len(schemes) == 1:
            facts["scheme"] = {**schemes[0], **_full_text(schemes[0]["name"])}
        return _exact_answer(question, facts["scheme"]) if "scheme" in facts else _which_scheme(facts)
    if "partial_matches" in facts:
        return _partial_answer(facts, schemes)
    if "scheme" in facts and ABOUT.match(question):
        return _about(facts["scheme"])
    if use_llm and "scheme" in facts and llm.warm_up(wait_seconds=5):
        try:
            reply = _write_answer(question, _for_llm(facts))
            return f"{reply}\n\n{_where_to_check(facts['scheme'])}"
        except llm.LLMUnavailable as e:
            print("LLM could not write the answer:", e)
    return _plain_answer(facts)


def warm_searches():
    """Neo4j is slow the first time it sees a query, so run the common ones before anyone asks."""
    _all_schemes()
    for question in ("schemes for farmers in Bihar", "schemes for disabled students in Kerala", "schemes for widows",
                     "schemes in Goa", "central schemes for women", "compare farmer schemes in Bihar and Goa",
                     "how many farmer schemes in Goa", "which department has the most schemes"):
        run_plan(keyword_plan(question))
    # These also search by word and by meaning.
    for question in ("I want to set up a dairy", "solar pump in Bihar", "greenhouse farming subsidy", "bicycle for school girls",
                     "hostel for girls in Maharashtra", "fertilizer subsidy in Punjab", "skill training for tribal youth in Odisha",
                     "scholarships for girls in Assam", "documents for Atal Pension Yojana"):
        answer_question(question, [], use_llm=False)


def answer_question(question, history, use_llm=True):
    """With use_llm=True, raises llm.LLMUnavailable if the model can't be used for planning."""
    question = fix_spelling(question)
    if whole := _whole_question(question, history):
        question, history = fix_spelling(whole), []
    if (known := _start_check(question)) is not None:
        return {"answer": START_CHECK, "schemes": [], "cypher": "", "start_check": True, "check_answers": known}
    picked = _scheme_by_position(question, history)
    understood = True
    llm_question = question
    if picked:
        plan = {"action": "details", "tags": [], "locations": [], "department": "", "run_by": "",
                "scheme_name": picked, "group_by": "", "keywords": ""}
        llm_question = f'{question} (the user means the scheme "{picked}")'
    else:
        plan = quick_plan(question, history)
        understood = bool(plan)
        plan = plan or meaning_plan(question, history)
        if not plan and use_llm:
            if not llm.warm_up(wait_seconds=5):
                raise llm.LLMUnavailable("model is still loading or not installed")
            plan = make_plan(question, history)
        plan = plan or keyword_plan(question)
    if plan["action"] == "group" and re.search(r"\b(least|fewest|lowest)\b", question, re.I):
        plan["least"] = True
    # "Show me all schemes" is a fair question. An empty plan for anything else means it wasn't understood.
    plan["everything"] = all(w in FILLER_WORDS for w in re.findall(r"[a-z]{2,}", question.lower()))
    place_words = find_places(question)[1]
    if EXACT_DATA.search(question) or plan["everything"]:
        plan["meaning"] = ""
    elif history and not understood:
        # "only for girls" means little alone, so use what the plan made of it.
        plan["meaning"] = " ".join([plan["keywords"], *plan["tags"]]) if plan["keywords"] else ""
    else:
        plan["meaning"] = meaning.topic_of(question, place_words)
    print("Plan:", plan)

    if plan["action"] in ("off_topic", "chat") and plan["meaning"] and not understood and not history:
        # Small models call "my husband beats me" off topic, though there are schemes for that.
        facts = {"searched_for": {"locations": plan["locations"]} if plan["locations"] else {}}
        if schemes := _add_similar({**plan, "tags": []}, facts, []):
            return {"answer": _similar_answer(facts, schemes), "schemes": schemes, "cypher": ""}
    if plan["action"] == "off_topic":
        return {"answer": OFF_TOPIC_REPLY, "schemes": [], "cypher": ""}
    if plan["action"] == "chat":
        reply = HELLO if not use_llm or GREETING.match(question) else llm.ask_text(
            [{"role": "system", "content": CHAT_PROMPT}, {"role": "user", "content": question}])
        return {"answer": reply, "schemes": [], "cypher": ""}

    facts, schemes, cypher = run_plan(plan)
    # A plain question's tags already say all of it, so meaning only helps when they find nothing together.
    if plan["action"] == "search" and plan["meaning"] and (
            not understood or not schemes or "partial_matches" in facts or facts.get("nationwide_instead")):
        schemes = _add_similar(plan, facts, schemes)
    # Checked against the original question: a scheme's own name may contain words like "application".
    reply = _reply(question if EXACT_DATA.search(question) else llm_question, facts, schemes, use_llm)
    if facts.get("unmatched"):
        reply = f"Nothing in my data mentions '{facts['unmatched']}', so this is a broader search. {reply}"
    if plan.get("unknown_place") and "scheme" not in facts:
        reply = f"I couldn't tell which state you mean, so this isn't limited to one. Add the state's name. {reply}"
    return {"answer": reply, "schemes": schemes, "cypher": cypher}
