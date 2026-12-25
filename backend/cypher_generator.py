import re
import subprocess
import json
from pathlib import Path

from config import OLLAMA_MODEL
from graph_query import get_gazetteer

EXAMPLES_FILE = Path(__file__).parent / "examples.json"
with open(EXAMPLES_FILE, "r", encoding="utf-8") as f:
    EXAMPLES = json.load(f)

SCHEMA_HINT = """
Use only these labels:
- Scheme, SchemeBy, Department, Location, Beneficiary, Founder, Objective, Description, Tag

Use only these relationships:
- (s:Scheme)-[:IS_UNDER]->(sb:SchemeBy)
- (s:Scheme)-[:LIES_UNDER]->(d:Department)
- (s:Scheme)-[:HAS_LOCATION]->(sl:Location)
- (s:Scheme)-[:BENEFITS]->(b:Beneficiary)
- (s:Scheme)-[:FOUNDED_BY]->(f:Founder)
- (s:Scheme)-[:HAS_OBJECTIVE]->(o:Objective)
- (s:Scheme)-[:DETAILS]->(desc:Description)
- (s:Scheme)-[:HAS_TAG]->(t:Tag)

Use only these properties:
- s.name
- sb.name, d.name, sl.name, b.name, f.name, o.name, desc.text, t.name

IMPORTANT: Scheme nodes only have a "name" property. There is NO s.objective
or s.description property -- objective text lives on the Objective node
(o.name) and description text lives on the Description node (desc.text).

Rules:
- Always normalize text matches with: toLower(field) CONTAINS toLower("keyword")
- Never use '=' or '=~' for text matches.
- Do not invent labels, relationships, or properties.
- Do not place relationship patterns inside WHERE clauses.
- Always include LIMIT (<=200).
- Output only a Cypher query, nothing else.
"""


def build_ollama_prompt(question: str) -> str:
    examples_text = "\n".join(
        [f"Q: {ex['question']}\nA:\n{ex['cypher']}" for ex in EXAMPLES]
    )
    return f"""
You are a Cypher query generator for Neo4j.

Schema:
{SCHEMA_HINT}

Here are some examples:

{examples_text}

Now generate a Cypher query for:

Q: {question}
A:
"""


def clean_cypher(raw: str) -> str:
    """Extract the Cypher query from Ollama output."""
    cypher = re.sub(r"^```[\w]*|```$", "", raw.strip(), flags=re.MULTILINE).strip()

    match = re.search(r"(MATCH|MERGE|WITH|UNWIND|RETURN|CALL).*", cypher, flags=re.I | re.S)
    if match:
        cypher = match.group(0).strip()

    return cypher


ILLEGAL_PATTERNS = [
    r":NAMED",
    r":RUNS",
    r":String",
    r"=~",
    r"\s=\s",
    r"WHERE.*-\[.*\]->",
    r"WITH\s+'",
]


def looks_illegal(cypher: str) -> bool:
    if not cypher or not cypher.strip():
        return True
    for pat in ILLEGAL_PATTERNS:
        if re.search(pat, cypher, flags=re.IGNORECASE | re.S):
            return True
    return False


def ensure_safe_return(cypher: str) -> str:
    needed = []
    if "sb.name" in cypher and ":SchemeBy" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:IS_UNDER]->(sb:SchemeBy)")
    if "d.name" in cypher and ":Department" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:LIES_UNDER]->(d:Department)")
    if "sl.name" in cypher and ":Location" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:HAS_LOCATION]->(sl:Location)")
    if "b.name" in cypher and ":Beneficiary" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:BENEFITS]->(b:Beneficiary)")
    if "f.name" in cypher and ":Founder" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:FOUNDED_BY]->(f:Founder)")
    if "o.name" in cypher and ":Objective" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:HAS_OBJECTIVE]->(o:Objective)")
    if "desc.text" in cypher and ":Description" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:DETAILS]->(desc:Description)")
    if "t.name" in cypher and ":Tag" not in cypher:
        needed.append("OPTIONAL MATCH (s)-[:HAS_TAG]->(t:Tag)")

    if needed and "RETURN" in cypher:
        parts = cypher.split("RETURN", 1)
        cypher = parts[0].strip() + "\n" + "\n".join(needed) + "\nRETURN " + parts[1].strip()

    return cypher


def adjust_return(question: str, cypher: str) -> str:
    q = question.lower()

    if "RETURN" not in cypher:
        return cypher

    # Count queries
    if re.search(r"\b(number of|how many|count)\b", q):
        return re.sub(r"RETURN .*", "RETURN count(DISTINCT s) AS count\nLIMIT 50", cypher, flags=re.I | re.S)

    # Names only
    if re.search(r"\b(list|names)\b", q) and not re.search(r"\b(objective|description|text|detail)\b", q):
        return re.sub(r"RETURN .*", "RETURN DISTINCT s.name AS scheme\nLIMIT 200", cypher, flags=re.I | re.S)

    # Objective
    if "objective" in q:
        return re.sub(
            r"RETURN .*",
            "RETURN DISTINCT s.name AS scheme, o.name AS objective\nLIMIT 200",
            cypher,
            flags=re.I | re.S
        )

    # Text/description
    if re.search(r"\b(text|description|describe|detail|details)\b", q):
        return re.sub(
            r"RETURN .*",
            "RETURN DISTINCT s.name AS scheme, desc.text AS description\nLIMIT 200",
            cypher,
            flags=re.I | re.S
        )

    return cypher


def reorder_where_clauses(cypher: str) -> str:
    """Ensure WHERE clauses always come after all MATCH/OPTIONAL MATCH statements."""
    lines = [line.strip() for line in cypher.splitlines() if line.strip()]

    match_lines = []
    where_lines = []
    return_lines = []
    other_lines = []

    # Continuation lines of a multi-line WHERE (OR/AND) stay attached to whatever
    # clause they continue, rather than landing in other_lines.
    current_bucket = other_lines
    for line in lines:
        upper = line.upper()
        if upper.startswith("MATCH") or upper.startswith("OPTIONAL MATCH"):
            current_bucket = match_lines
        elif upper.startswith("WHERE"):
            current_bucket = where_lines
        elif upper.startswith("RETURN") or upper.startswith("LIMIT"):
            current_bucket = return_lines
        elif upper == "WITH *":
            # drop a previously-injected boundary, its placement is recomputed below
            current_bucket = other_lines
            continue
        elif upper.startswith("WITH"):
            current_bucket = other_lines
        current_bucket.append(line)

    # A WHERE directly after an OPTIONAL MATCH filters that optional pattern only,
    # not the whole row, so "WITH *" closes off the OPTIONAL MATCHes first.
    needs_with_boundary = bool(where_lines) and any(
        line.upper().startswith("OPTIONAL MATCH") for line in match_lines
    )
    boundary = ["WITH *"] if needs_with_boundary else []

    new_query = "\n".join(match_lines + boundary + where_lines + other_lines + return_lines)
    return new_query


STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "of", "for", "in", "on", "at", "to",
    "and", "or", "with", "by", "from", "into", "about",
    "scheme", "schemes", "list", "show", "me", "please", "what", "which", "who",
    "how", "many", "number", "tell", "give", "find", "all", "available", "does",
    "do", "this", "that", "i", "want", "need", "know", "can", "you", "there",
    "any", "get", "details", "detail", "info", "information", "under", "run",
    "running", "named", "name", "called",
    "founded", "founder", "founders", "describe", "describes", "describing",
    "related", "regarding", "concerning", "objective", "objectives",
    "benefit", "benefits", "beneficiary", "beneficiaries", "people", "person",
    "persons", "department", "departments", "ministry", "govt", "government",
    "central", "municipal", "district", "taluka", "private",
    "count", "counts", "names", "text", "description", "descriptions",
    "area", "areas", "region", "regions", "zone", "zones",
}


def extract_keywords(question: str):
    tokens = re.findall(r"[a-zA-Z]+", question.lower())
    return [t for t in tokens if t not in STOPWORDS and len(t) > 2]


def _sanitize(value: str) -> str:
    """Strip quote characters so they can't break the generated Cypher string."""
    return re.sub(r"[\"'\\]", "", str(value)).strip()


def _singularize(word: str) -> str:
    """Crude singularization so "widow"/"widows" are treated as the same keyword."""
    w = word.lower()
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    # Short stems over-match: "mars" -> "mar" would hit "marginal".
    if w.endswith("ss") or len(w) < 5:
        return w
    if w.endswith("es") and len(w) > 3:
        return w[:-2]
    if w.endswith("s") and len(w) > 2:
        return w[:-1]
    return w


def _flex_contains(field_expr: str, kw: str) -> str:
    """Bidirectional CONTAINS so plural/singular mismatches (e.g. "Widow" vs "widows") still match."""
    return (
        f'(toLower({field_expr}) CONTAINS toLower("{kw}") '
        f'OR toLower("{kw}") CONTAINS toLower({field_expr}))'
    )


def expand_keyword_filters(cypher: str, question: str) -> str:
    """Ensure filters check tags, scheme name, and description for any meaningful word in the question."""
    keywords = [_sanitize(k) for k in extract_keywords(question)]
    keywords = [k for k in keywords if k]
    if not keywords:
        return cypher

    # Only touch the WHERE clause's own line(s), stopping at the next
    # MATCH/OPTIONAL MATCH/RETURN/LIMIT/WITH/ORDER BY keyword.
    clause_starts = ("MATCH", "OPTIONAL MATCH", "RETURN", "LIMIT", "WITH", "ORDER BY")
    lines = cypher.splitlines()

    where_start = None
    where_end = None
    for i, line in enumerate(lines):
        if line.strip().upper().startswith("WHERE"):
            where_start = i
            where_end = i + 1
            for j in range(i + 1, len(lines)):
                if lines[j].strip().upper().startswith(clause_starts):
                    break
                where_end = j + 1
            break

    if where_start is not None:
        body_parts = []
        for idx in range(where_start, where_end):
            line = lines[idx].strip()
            if idx == where_start:
                line = line[len("WHERE"):].strip()
            body_parts.append(line)
        original_condition = " ".join(body_parts).strip()

        # Drop keywords already covered (by substring, including singular form)
        # by the existing WHERE condition, so we don't AND in a redundant,
        # unsatisfiable requirement (e.g. plural/singular or multi-word literals).
        condition_lower = original_condition.lower()
        kw_for_block = [
            kw for kw in keywords
            if kw.lower() not in condition_lower
            and _singularize(kw) not in condition_lower
        ]
        if not kw_for_block:
            return cypher

        condition_block = " OR ".join(
            _flex_contains(field, kw)
            for kw in kw_for_block
            for field in ("t.name", "s.name", "desc.text")
        )

        new_where_line = f"WHERE ({original_condition}) AND ({condition_block})"
        lines = lines[:where_start] + [new_where_line] + lines[where_end:]
        cypher = "\n".join(lines)
    else:
        condition_block = " OR ".join(
            _flex_contains(field, kw)
            for kw in keywords
            for field in ("t.name", "s.name", "desc.text")
        )
        return_idx = None
        for i, line in enumerate(lines):
            if line.strip().upper().startswith("RETURN"):
                return_idx = i
                break
        if return_idx is not None:
            lines.insert(return_idx, f"WHERE {condition_block}")
            cypher = "\n".join(lines)
        else:
            cypher = cypher + f"\nWHERE {condition_block}"

    return cypher


# Deterministic fallback engine: builds a Cypher query directly from the
# graph's own data, with no LLM involved, for when Ollama is unavailable
# or produces unusable Cypher.
GENERIC_VALUE_STOPWORDS = {
    "department", "departments", "ministry", "government", "govt", "of", "and",
    "the", "for", "scheme", "schemes", "development", "welfare", "social",
    "state", "central", "council", "corporation", "district", "municipal",
    "national", "india", "family", "group", "individual",
}

ENTITY_RELATIONS = {
    # label -> (variable, relationship, return_alias)
    "Location": ("sl", "HAS_LOCATION", "location"),
    "Department": ("d", "LIES_UNDER", "department"),
    "SchemeBy": ("sb", "IS_UNDER", "scheme_by"),
    "Founder": ("f", "FOUNDED_BY", "founder"),
}


def _match_tokens_for_value(value: str):
    """All substrings of a gazetteer value worth checking the question for."""
    value = str(value)
    tokens = {value.lower().strip()}
    for part in value.split(","):
        part = part.strip().lower()
        if part:
            tokens.add(part)
    for word in re.findall(r"[a-zA-Z]+", value.lower()):
        if len(word) >= 4 and word not in GENERIC_VALUE_STOPWORDS:
            tokens.add(word)
    return tokens


def _find_entity_match(question_lower: str, values):
    """Return the longest matching token found in the question, across every distinct value for this label."""
    best_token = None
    best_len = 0
    for value in values:
        for tok in _match_tokens_for_value(value):
            if tok and tok in question_lower and len(tok) > best_len:
                best_token = tok
                best_len = len(tok)
    return best_token


def deterministic_fallback(question: str) -> str:
    """Build a Cypher query directly from the graph's real values, plus keyword matching for the rest."""
    question_lower = question.lower()
    gaz = get_gazetteer()

    remaining_text = question_lower
    matched = {}

    for label, (_var, _rel, _alias) in ENTITY_RELATIONS.items():
        values = gaz.get(label, [])
        if not values:
            continue
        token = _find_entity_match(remaining_text, values)
        if token:
            matched[label] = token
            remaining_text = remaining_text.replace(token, " ")

    keywords = [_singularize(_sanitize(k)) for k in extract_keywords(remaining_text)]
    keywords = [k for k in keywords if k]

    match_lines = ["MATCH (s:Scheme)"]
    where_conditions = []
    return_fields = ["s.name AS scheme"]

    for label, token in matched.items():
        var, rel, alias = ENTITY_RELATIONS[label]
        match_lines.append(f"MATCH (s)-[:{rel}]->({var}:{label})")
        where_conditions.append(f'toLower({var}.name) CONTAINS toLower("{_sanitize(token)}")')
        return_fields.append(f"{var}.name AS {alias}")

    # Always available for topical filtering + display
    match_lines.append("OPTIONAL MATCH (s)-[:HAS_OBJECTIVE]->(o:Objective)")
    match_lines.append("OPTIONAL MATCH (s)-[:DETAILS]->(desc:Description)")
    match_lines.append("OPTIONAL MATCH (s)-[:HAS_TAG]->(t:Tag)")
    return_fields += ["o.name AS objective", "desc.text AS description"]

    if keywords:
        kw_conditions = [
            _flex_contains(field, kw)
            for kw in keywords
            for field in ("s.name", "o.name", "desc.text", "t.name")
        ]
        where_conditions.append("(" + " OR ".join(kw_conditions) + ")")

    cypher = "\n".join(match_lines)
    if where_conditions:
        # WITH * closes off the OPTIONAL MATCHes above so WHERE filters the full row.
        cypher += "\nWITH *"
        cypher += "\nWHERE " + "\n  AND ".join(where_conditions)

    if re.search(r"\b(number of|how many|count)\b", question_lower):
        cypher += "\nRETURN count(DISTINCT s) AS count\nLIMIT 50"
    elif re.search(r"\b(list|names)\b", question_lower) and not re.search(
        r"\b(objective|description|text|detail)\b", question_lower
    ):
        cypher += "\nRETURN DISTINCT s.name AS scheme\nLIMIT 200"
    else:
        cypher += "\nRETURN DISTINCT " + ", ".join(return_fields) + "\nLIMIT 200"

    return cypher


def _generate_with_llm(question: str, model: str = OLLAMA_MODEL) -> str:
    prompt = build_ollama_prompt(question)

    result = subprocess.run(
        ["ollama", "run", model],
        input=prompt.encode("utf-8"),
        capture_output=True,
        timeout=30,
    )
    raw_output = result.stdout.decode("utf-8").strip()

    cypher = clean_cypher(raw_output)
    cypher = ensure_safe_return(cypher)
    cypher = adjust_return(question, cypher)
    cypher = reorder_where_clauses(cypher)
    cypher = expand_keyword_filters(cypher, question)
    # expand_keyword_filters can reference variables (t.name, desc.text) not caught
    # by the first ensure_safe_return pass, so repeat both passes.
    cypher = ensure_safe_return(cypher)
    cypher = reorder_where_clauses(cypher)

    if looks_illegal(cypher):
        raise ValueError(f"Generated Cypher contains illegal patterns:\n{cypher}")

    return cypher


def generate_cypher_query(question: str, model: str = OLLAMA_MODEL) -> str:
    """Try the LLM first, falling back to the deterministic engine on any failure."""
    try:
        return _generate_with_llm(question, model=model)
    except Exception as e:
        print(f"LLM Cypher generation failed ({e}); using deterministic fallback.")
        return deterministic_fallback(question)