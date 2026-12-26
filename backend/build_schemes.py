"""Builds schemes.json, the real scheme data, ready for import_schemes.py.

    python build_schemes.py

Source: "Indian Government Schemes Dataset 2026" by SmartDuke Technologies (schemefit.com),
CC BY 4.0, collected from myscheme.gov.in in July 2026. It is downloaded on first use.
https://huggingface.co/datasets/smartduketech/indian-government-schemes-2025

Scheme text is copied, not rewritten. corrections.json holds facts checked by hand against official
sites, and replaces the source's text. rules.py reads who can apply from the eligibility text. Schemes missing something essential are left out and listed.
"""
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import requests
import truststore

from rules import read_rules

HERE = Path(__file__).parent
SOURCE_FILE = HERE / "data" / "smartduke" / "Schemes.csv"
SOURCE_URL = ("https://huggingface.co/datasets/smartduketech/indian-government-schemes-2025"
              "/resolve/main/Schemes.csv")
CORRECTIONS = HERE / "corrections.json"
OUTPUT = HERE / "schemes.json"
COUNTRY = "National"

# Tag -> words that earn it, looked for in the scheme's name and short description.
TAG_WORDS = {
    # who it is for
    "Farmer": r"farmers?|kisan|krishak",
    "Fisherman": r"fisher\w*|fishing|fisheries|matsya",
    "Weaver": r"weavers?|handlooms?|bunakar",
    "Artisan": r"artisans?|handicrafts?|craftsm[ae]n|potters?|carpenters?",
    "Construction Worker": r"construction workers?|\w*bocww?b?",
    "Worker": r"workers?|labou?rers?|shramik",
    "Student": r"students?|scholarships?|fellowships?|pre-?matric|post-?matric|internships?",
    "Women": r"wom[ae]n|mahila|nari|girls?|widows?|vidhwa|pregnan\w*|maternity|kanya|balika",
    "Girl": r"girls?|kanya|balika",
    "Widow": r"widows?|vidhwa",
    "Pregnant Women": r"pregnan\w*|maternity|matritva|janani",
    "Child": r"child|children|childrens|infants?",
    "Orphan": r"orphans?",
    "Youth": r"youths?|yuva",
    "Senior Citizen": r"senior citizens?|old[ -]age|elderly|vridh\w*",
    "Disabled": r"disab\w+|divyang\w*|pwds?|differently[ -]abled|hearing impaired|visually impaired|blind|deaf",
    "SC": r"(?-i:SC)|scheduled castes?",
    "ST": r"(?-i:ST)|scheduled tribes?|tribals?|adivasi",
    "OBC": r"obcs?|other backward class(?:es)?",
    "Minority": r"minorit(?:y|ies)",
    "Transgender": r"transgenders?",
    "Ex-Serviceman": r"ex-?service\w*|defence personnel|war widows?",
    "Poor": r"bpl|below (?:the )?poverty line|poor|ews|economically weaker|destitute",
    "Unemployed": r"unemployed|unemployment|berojgari",
    # what it gives
    "Pension": r"pensions?",
    "Scholarship": r"scholarships?|fellowships?",
    "Internship": r"internships?",
    "Loan": r"loans?|credit(?! linked subsidy)",
    "Subsidy": r"subsid(?:y|ies)",
    "Insurance": r"insurance|bima",
    "Marriage": r"marriages?|vivah",
    "Training": r"training",
    "Skill Development": r"skills? development|skill\w* training|upskilling|kaushal",
    "Employment": r"employment|self-?employment|jobs?|rojgar|rozgar",
    "Entrepreneurship": r"entrepreneur\w*|start-?ups?",
    "Financial Assistance": r"financial assistance|cash assistance|stipend",
    "Housing": r"housing|awas|houses?",
    "Health": r"health|medical|surgery|hospital|treatment|cancer|nutrition",
    "Rural": r"rural|gramin",
}
TAG_PATTERNS = {tag: re.compile(rf"\b(?:{words})\b", re.I) for tag, words in TAG_WORDS.items()}
# "Department of Women and Child Development" says who runs a scheme, not who it is for.
OFFICE = re.compile(r"\b(?:Department|Dept\.?|Ministry|Directorate) (?:of|for) [^.,;“”\"()]*|"
                    r"(?:[A-Z][\w&]*,? (?:and |& |of )?)+(?:Department|Corporation|Board|Ministry)\b")

# A word in the category -> tag, so that every scheme has at least one.
CATEGORY_TAGS = {
    "agriculture": "Agriculture", "education": "Student", "health": "Health", "housing": "Housing",
    "business": "Entrepreneurship", "skills": "Skill Development", "sports": "Sports and Culture",
    "travel": "Tourism", "social welfare": "Social Security", "women and child": "Social Security",
    "banking": "Financial Assistance", "utility": "Sanitation", "science": "Research",
    "communications": "Research",
    "public safety": "Legal Aid", "transport": "Transport",
}


# Many crop and livestock schemes only name farmers in the eligibility text. A producer company isn't a farmer.
NAMES_FARMERS = re.compile(r"(?<!fish )\b(?:farmers?(?!['’]? (?:producer|club|interest|organi))|cultivators?|growers?|agriculturists?|"
                           r"livestock (?:rearers?|owners?|breeders?)|cattle (?:rearers?|owners?|breeders?))\b", re.I)


# ---------- Text ----------

def clean(text):
    """The text can be HTML-escaped many times over: &amp;amp;amp;."""
    while (plain := html.unescape(text)) != text:
        text = plain
    text = re.sub(r"<[^<>\n]{1,200}>", " ", text)
    text = re.sub(r"!?\[([^\]\n]*)\]\([^)\n]*\)", r"\1", text)  # [words](link)
    text = re.sub(r"\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)|\\(?=\W)", "", text)
    text = re.sub("[\ufeff\u200b\u00ad]", "", text)
    return re.sub(r"[^\S\n]+", " ", text)


ITEM = re.compile(r"^(\s*)(?:\(?\d{1,2}[.)]|[-•*])\s+(.*)")


def to_text(markdown):
    """Tidy lines, with every kind of list as "- " and nesting kept."""
    # Items are sometimes run together: "a Girl Student.**1. The applicant"
    markdown = re.sub(r"(?<=[.;:])(\**) ?(?=1\. [A-Z])", r"\1\n", markdown.replace("\r", "").replace("\t", " "))
    rows = []
    for line in markdown.split("\n"):
        line = re.sub(r"^\s*(?:[>#]+\s*)+", "", line)
        match = ITEM.match(line)
        depth = len(match[1]) if match else 0
        text = clean(match[2] if match else line).strip(" |")
        if re.search(r"\w", text):
            rows.append((depth, bool(match), text))
    base = min((depth for depth, item, _ in rows if item), default=0)
    return "\n".join(("  " * min(3, (depth - base + 1) // 3) + "- " if item else "") + text
                     for depth, item, text in rows)


def to_list(markdown):
    return list(dict.fromkeys(re.sub(r"^\s*- ", "", line) for line in to_text(markdown).split("\n") if line))


def whole_sentences(text):
    """The source cuts descriptions at 300 characters, often mid-sentence."""
    text = " ".join(clean(text).split())
    if len(text) < 290 or text.endswith((".", "!", "”", '"')):
        return text
    # A full stop after a longer word ends a sentence. "Dept." and "Govt." don't.
    ends = [m.end(1) for m in re.finditer(r"[a-z)]{5,}[\"”)]*(\.)\s", text)]
    return text[:ends[-1]] if ends and ends[-1] > 60 else text.rstrip(" .…").rsplit(" ", 1)[0] + "…"


# ---------- Fields ----------

def value(row, column):
    text = row[column].strip()
    return "" if text == "null" else text


def organisation(name):
    name = re.sub(r"\b(Of|And|For|The)\b", lambda m: m.group().lower(), clean(name).replace("&", "and"))
    return " ".join(name.split()).strip(" ,.")


def assign_tags(name, brief, categories, criteria, eligibility=""):
    text = f"{name} ; {OFFICE.sub(' ', brief)}"
    tags = [tag for tag, pattern in TAG_PATTERNS.items() if pattern.search(text)]
    if criteria.get("gender") == "female":
        tags.append("Women")
    if "General" not in criteria.get("caste", []):
        tags += criteria.get("caste", [])
    if criteria.get("disability"):
        tags.append("Disabled")
    if criteria.get("bpl"):
        tags.append("Poor")
    for category in categories:
        tags += [tag for word, tag in CATEGORY_TAGS.items() if word in category.lower()]
    if "Agriculture" in tags and "Fisherman" not in tags and NAMES_FARMERS.search(eligibility):
        tags.append("Farmer")
    return list(dict.fromkeys(tags))


def read_criteria(row):
    """The source's machine-read limits. Useful for finding schemes, not for deciding eligibility."""
    found = {}
    for name in ("age_min", "age_max", "income_max"):
        if text := value(row, f"eligibility_{name}"):
            found[name] = int(float(text))
    if value(row, "eligibility_gender") in ("male", "female"):
        found["gender"] = row["eligibility_gender"]
    if value(row, "eligibility_residence") in ("rural", "urban"):
        found["residence"] = row["eligibility_residence"]
    if caste := json.loads(value(row, "eligibility_caste") or "[]"):
        found["caste"] = caste
    for name in ("disability", "bpl"):
        if row[f"eligibility_{name}"] == "true":
            found[name] = True
    return found


def read_apply(text):
    """"[Online]\\nStep 1..." -> one entry for each way to apply."""
    parts = re.split(r"^\[([^\]\n]{2,60})\]\s*$", text, flags=re.M)
    ways = [("", parts[0]), *zip(parts[1::2], parts[2::2])]
    return [{"mode": mode, "steps": steps} for mode, body in ways if (steps := to_text(body))]


def convert(row):
    """One source row in our format. Raises ValueError if something essential is missing."""
    central = value(row, "state") == "Central"
    location = COUNTRY if central else value(row, "state").replace("&", "and")
    ministry, department = organisation(value(row, "ministry")), organisation(value(row, "department"))
    # "Social Welfare Department, Bihar" and the like: the state is already stored.
    department = re.sub(rf",? (?:Government of |Govt\.? of )?{re.escape(location)}$", "", department) or department
    government = (ministry or "Government of India") if central else f"Government of {location}"
    categories = re.split(r", (?=[A-Z])", value(row, "category")) if value(row, "category") else []
    name = " ".join(clean(value(row, "name")).split()).replace("( ", "(").replace(" )", ")").rstrip(" .-")
    if len(name) > 1 and name[0] == '"' == name[-1] and name.count('"') == 2:
        name = name[1:-1].strip()
    brief = whole_sentences(value(row, "description"))
    criteria = read_criteria(row)
    link = value(row, "apply_url").replace(" ", "%20")

    scheme = {
        "id": value(row, "slug"),
        "name": name,
        "level": "Central" if central else "State",
        "location": location,
        "government": government,
        "department": department or government,
        "beneficiaries": [clean(b) for b in value(row, "beneficiary_type").split(", ") if b] or ["Unknown"],
        "categories": categories,
        "tags": assign_tags(name, brief, categories, criteria, value(row, "eligibility_text")),
        "objective": brief,
        "benefits": to_text(value(row, "benefits")),
        "eligibility": to_text(value(row, "eligibility_text")),
        "exclusions": "",
        "documents": to_list(value(row, "documents_required")),
        "apply": read_apply(value(row, "application_process")),
        "link": link if re.match(r"https?://[^\s/]+\.[^\s/]+", link) else "",
        "source": value(row, "official_url"),
        "collected": value(row, "scraped_at")[:10],
        "note": "",
        "verified": "",
        "verified_source": "",
        "machine_criteria": criteria,
    }
    needed = ("id", "name", "objective", "benefits", "eligibility", "tags", "source")
    if missing := [field for field in needed if not scheme[field]]:
        raise ValueError("missing " + ", ".join(missing))
    return scheme


def separate_names(schemes):
    """The graph identifies a scheme by name, and different states can use the same one."""
    for key in ("location", "department", "id"):
        counts = Counter(s["name"].lower() for s in schemes)
        for s in schemes:
            if counts[s["name"].lower()] > 1:
                s["name"] = f"{s['name']} ({s[key]})"


def same_content(scheme):
    return (scheme["location"], *(re.sub(r"\W+", "", scheme[f]).lower() for f in ("name", "benefits", "eligibility")))


def build(rows, corrections):
    """Returns (schemes, reasons for the ones left out)."""
    schemes, left_out, seen = [], [], {}
    for row in rows:
        try:
            scheme = convert(row)
        except ValueError as e:
            left_out.append(f"{row['name'].strip()}: {e}")
            continue
        if original := seen.get(same_content(scheme)):
            left_out.append(f"{scheme['name']}: repeats {original}")
            continue
        seen[same_content(scheme)] = scheme["id"]
        scheme.update(corrections.get(scheme["id"], {}))
        scheme["rules"] = read_rules(scheme)
        schemes.append(scheme)
    if unknown := corrections.keys() - {s["id"] for s in schemes}:
        sys.exit(f"corrections.json names schemes that don't exist: {sorted(unknown)}")
    separate_names(schemes)
    return sorted(schemes, key=lambda s: s["name"].lower()), left_out


def main():
    if not SOURCE_FILE.exists():
        print("Downloading the source data (17 MB)...")
        truststore.inject_into_ssl()
        response = requests.get(SOURCE_URL, timeout=120)
        response.raise_for_status()
        SOURCE_FILE.parent.mkdir(parents=True, exist_ok=True)
        SOURCE_FILE.write_bytes(response.content)
    rows = pd.read_csv(SOURCE_FILE, dtype=str, keep_default_na=False).to_dict("records")
    schemes, left_out = build(rows, json.loads(CORRECTIONS.read_text(encoding="utf-8")))
    OUTPUT.write_text(json.dumps(schemes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print(f"{len(schemes)} of {len(rows)} schemes written to {OUTPUT.name}.")
    for field in ("documents", "apply", "link"):
        print(f"No {field}: {sum(not s[field] for s in schemes)}")
    print(f"Checked by hand against official sites: {sum(bool(s['verified']) for s in schemes)}")
    print(f"Left out {len(left_out)}:\n- " + "\n- ".join(left_out))


if __name__ == "__main__":
    main()
