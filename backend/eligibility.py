"""Finds the schemes a person may qualify for, from their answers and the Eligibility nodes in the graph.

A scheme is left out only when a clear rule excludes the person. "likely" means every rule that was read fits, and
the scheme has no other conditions that need reading. Everything else is "check". Conditions the code
couldn't read are passed on word for word. The LLM is not involved.
"""
import re
from functools import lru_cache

from graph_query import run_read_query

COUNTRY = "National"
MAX_SHOWN = 200
MAX_CONDITIONS = 3  # unread conditions shown for each scheme
GENDERS = ["Female", "Male", "Transgender"]
CATEGORIES = ["General", "OBC", "SC", "ST", "DNT"]
# People may not know if they are on the official list, so not ticking this never rules a scheme out.
OFTEN_UNKNOWN = {"Below poverty line"}
ILLNESS = re.compile(r"\bsuffering|\bpatients?\b|\bdiseases?\b|\bcancer\b", re.I)
ONLY_WOMEN = {"Widow", "Pregnant or new mother"}
# Conditions already covered by the questions, or that nearly anyone living in the state can meet.
ORDINARY = re.compile(r"\b(?:resid\w+|native|domicile\w*|citizen\w*|permanent|age|aged|years?|old|income|caste|category|community|"
                      r"poverty|bpl|bank account|aadhaa?r|ration card|identity)\b", re.I)
# Conditions that need something the questions don't ask about, even if they also mention one of the above.
SPECIAL = re.compile(
    r"\b(?:regist\w+|class|std|standard|pass\w*|degree|diploma|graduat\w*|school|college|universit\w*|course|enrol\w+|admi\w+|"
    r"exam\w*|marks|qualif\w*|licen[cs]e|certificate|experience|employ\w*|service|work\w*|own\w*|land|acres?|hectares?|livestock|cattle|"
    r"cows?|breed\w*|grow\w*|cultivat\w*|units?|groups?|shgs?|member\w*|marri\w*|couples?|spouse|husband|wife|child\w*|daughters?|sons?|"
    r"wards?|parents?|died|death|deceased|suffer\w*|disease|diagnos\w*|syndrome|palsy|autism|injur\w*|accident|damage\w*|loss|"
    r"business|enterprise|project|loan|train\w*|skill\w*|artists?|sports?|award|district|displaced|migrant|orphan|percent)\b|%", re.I)

QUERY = """
MATCH (s:Scheme)-[:HAS_LOCATION]->(l:Location) WHERE l.name IN $places
MATCH (s)-[:HAS_RULES]->(e:Eligibility)
MATCH (s)-[:LIES_UNDER]->(d:Department)
MATCH (s)-[:IS_UNDER]->(b:SchemeBy)
MATCH (s)-[:FOUNDED_BY]->(f:Founder)
RETURN s.name AS name, s.objective AS objective, l.name AS location, d.name AS department, b.name AS run_by,
       f.name AS founder, properties(e) AS rules,
       [(e)-[:FOR_GENDER]->(n) | n.name] AS genders,
       [(e)-[:FOR_CATEGORY]->(n) | n.name] AS categories,
       [(e)-[r:FOR_GROUP]->(n) | [r.condition, n.name]] AS groups,
       [(e)-[:AIMED_AT]->(n) | n.name] AS aimed_at,
       [(e)-[:AIMED_AT_CATEGORY]->(n) | n.name] AS aimed_at_categories
ORDER BY name
"""


@lru_cache(maxsize=40)
def _schemes_for(state):
    """Kept until the app restarts, because the same state is checked again when answers change."""
    return run_read_query(QUERY, places=[state, COUNTRY])


def _needs_more(condition):
    """Is this something the person should read, rather than a rule they already answered or can easily meet?"""
    return bool(SPECIAL.search(condition)) or not ORDINARY.search(condition)


class BadAnswer(ValueError):
    """An answer that can't be used. The message is shown to the person."""


@lru_cache(maxsize=1)
def options():
    """The choices for each question. States and groups are the ones in the graph."""
    return {
        "states": [r["name"] for r in run_read_query("MATCH (l:Location {kind: 'state'}) RETURN l.name AS name ORDER BY name")],
        "genders": GENDERS,
        "categories": CATEGORIES,
        "groups": [r["name"] for r in run_read_query(
            "MATCH (:Eligibility)-[:FOR_GROUP]->(g:Group) RETURN DISTINCT g.name AS name ORDER BY name")],
    }


def read_answers(raw):
    """Checks the answers. Anything not answered is None, which is different from "none of these" (an empty list)."""
    if not isinstance(raw, dict):
        raise BadAnswer("The answers couldn't be read.")
    choices = options()

    def number(field, highest, message):
        value = raw.get(field)
        if value is None or value == "":
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value) or not 0 <= value <= highest:
            raise BadAnswer(message)
        return int(value)

    def choice(field, allowed):
        value = raw.get(field) or None
        if value is not None and value not in allowed:
            raise BadAnswer(f"Please choose a {field} from the list.")
        return value

    groups = raw.get("groups")
    if groups is not None and (not isinstance(groups, list) or any(g not in choices["groups"] for g in groups)):
        raise BadAnswer("Please choose from the list of situations.")
    answers = {
        "age": number("age", 120, "Enter an age from 0 to 120."),
        "state": choice("state", choices["states"]),
        "income": number("income", 10**10, "Enter the yearly income as a whole number."),
        "gender": choice("gender", GENDERS),
        "category": choice("category", CATEGORIES),
        "groups": groups,
    }
    if not answers["state"]:
        raise BadAnswer("Please choose your state.")
    return answers


def _money(amount):
    """120000 -> ₹1,20,000"""
    digits, rest = str(amount)[-3:], str(amount)[:-3]
    while rest:
        digits, rest = f"{rest[-2:]},{digits}", rest[:-2]
    return f"₹{digits}"


def _age_text(low, high):
    if low is not None and high is not None:
        return f"age {low} to {high}"
    return f"age {low} or over" if low is not None else f"age {high} or under"


def judge(row, answers):
    """Returns (fit, matches, to_check). fit is "no", "likely" or "check"."""
    rules, matches, to_check = row["rules"], [], []
    for_them = False  # is it for people like them, not just anyone of their age or income?
    no = ("no", [], [])
    unclear = set(rules["check"])
    groups = None if answers["groups"] is None else set(answers["groups"])

    if "People" not in rules["open_to"]:
        if "Businesses" not in rules["open_to"] or (groups is not None and "Business owner" not in groups):
            return no
        to_check.append("it is for businesses")

    low, high = rules.get("age_min"), rules.get("age_max")
    if low is not None or high is not None:
        if answers["age"] is None:
            to_check.append(_age_text(low, high))
        elif (low is not None and answers["age"] < low) or (high is not None and answers["age"] > high):
            return no
        else:
            matches.append(_age_text(low, high))

    sure, most = rules.get("income_sure"), rules.get("income_max")
    if sure is not None:
        text = f"yearly income up to {_money(sure)}"
        if answers["income"] is None:
            to_check.append(text)
        elif answers["income"] <= sure:
            matches.append(text)
        elif most is not None and answers["income"] > most:
            return no
        else:
            to_check.append(f"yearly income up to {_money(most)} in some areas" if most and most > sure
                            else f"your own yearly income must be up to {_money(sure)}")

    for topic, allowed, text in (("gender", row["genders"], "women and girls"),
                                 ("category", row["categories"], ", ".join(sorted(row["categories"])))):
        if allowed:
            if answers[topic] is None:
                to_check.append(f"for {text}")
            elif answers[topic] in allowed:
                matches.append(f"for {text}")
                for_them = for_them or not {"General", "SC", "ST", "OBC"} <= set(allowed)
            elif topic == "gender" and answers[topic] == "Transgender":
                to_check.append(f"for {text}")
            else:
                return no

    conditions = {}
    for number, name in row["groups"]:
        conditions.setdefault(number, set()).add(name)
    for wanted in conditions.values():
        text = " or ".join(sorted(wanted)).lower()
        if groups is not None and wanted & groups:
            matches.append(" or ".join(sorted(wanted & groups)).lower())
            for_them = for_them or not wanted & OFTEN_UNKNOWN
        elif groups is None or wanted & OFTEN_UNKNOWN:
            if answers["gender"] == "Male" and wanted <= ONLY_WOMEN:
                return no
            to_check.append(text)
        else:
            return no
    for name in row["aimed_at"]:
        if name in ONLY_WOMEN and answers["gender"] == "Male":
            return no
        if name == "Women and girls":
            if answers["gender"] != "Female":
                to_check.append("aimed at: women and girls")
        elif groups is not None and name in groups:
            matches.append(name.lower())
        else:
            to_check.append(f"aimed at: {name.lower()}")

    if row["aimed_at_categories"] and answers["category"] not in row["aimed_at_categories"]:
        to_check.append(f"aimed at: {', '.join(sorted(row['aimed_at_categories']))}")

    to_check += [f"the {topic} rule" if topic != "group" else "who it is for" for topic in sorted(unclear)]
    if any(ILLNESS.search(condition) for condition in rules["other"]):
        to_check.append("the health condition")
    if not to_check and (any(map(_needs_more, rules["other"])) or not matches or (not for_them and rules["other"])):
        to_check.append("the other conditions")
    return "check" if to_check else "likely", matches, list(dict.fromkeys(to_check))


def find_matches(raw):
    """Returns {answer, schemes, counts} for the answers a person gave."""
    answers = read_answers(raw)
    likely, check, checked = [], [], 0
    for row in _schemes_for(answers["state"]):
        checked += 1
        fit, matches, to_check = judge(row, answers)
        if fit == "no":
            continue
        scheme = {field: row[field] for field in ("name", "objective", "department", "location", "run_by", "founder")}
        (likely if fit == "likely" else check).append({**scheme, "fit": fit, "matches": matches, "to_check": to_check,
                                                     "conditions": row["rules"]["other"]})

    # The most specific first: most rules about who they are, then most rules matched, fewest left to check, then the person's own state.
    def order(s):
        off_target = any(c.startswith(("aimed at", "it is for")) for c in s["to_check"])
        about_them = sum(not m.startswith(("age ", "yearly income")) for m in s["matches"])
        return off_target, -about_them, -len(s["matches"]), len(s["to_check"]), s["location"] == COUNTRY, s["name"]

    likely.sort(key=order)
    check.sort(key=order)
    shown = (likely + check)[:MAX_SHOWN]
    for scheme in shown:
        scheme["more_conditions"] = max(0, len(scheme["conditions"]) - MAX_CONDITIONS)
        scheme["conditions"] = scheme["conditions"][:MAX_CONDITIONS]
    counts = {"checked": checked, "likely": len(likely), "check": len(check)}
    return {"answer": _summary(answers["state"], counts, len(shown)), "schemes": shown, "counts": counts}


def _summary(state, counts, shown):
    total = counts["likely"] + counts["check"]
    checked = f"I checked {counts['checked']:,} schemes: the ones for {state} and the ones for all of India."
    if not total:
        return f"{checked} None of them fit your answers."
    found = (f"{counts['likely']:,} {'is a good match' if counts['likely'] == 1 else 'are good matches'} for your answers." if counts["likely"]
             else "None is a clear match for your answers.")
    more = f" Another {counts['check']:,} might fit, but have conditions you need to check." if counts["check"] else ""
    cut = f" The closest {shown:,} are listed." if total > shown else ""
    return (f"{checked}\n\n{found}{more}{cut}\n\nI can only check age, income, gender, category and situation. "
            "Schemes often have other conditions, so read the official page before you apply.")
