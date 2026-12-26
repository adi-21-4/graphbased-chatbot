"""Reads who can apply from a scheme's eligibility text, one sentence at a time.

Wrongly telling someone they don't qualify is the worst mistake, so a rule only counts when a sentence plainly
states it about the applicant. Anything less clear (alternatives, relaxations, a child's age) goes in "check",
which means a person has to read that condition.
"""
import re

CATEGORIES = {
    "SC": r"(?-i:\bSCs?\b)|adi dravid[ae]r|scheduled? castes?",
    "ST": r"(?-i:\bSTs?\b)|scheduled? tribes?|castes?[,/ ]+(?:and |or )?tribes?|\btribal|\badivasi",
    "OBC": r"(?-i:\bOBCs?\b|\bSEBC\b|\bMBC\b|\bEBC\b)|backward (?:class|caste)|socially and educationally|backward communit",
    "DNT": r"(?-i:\bDNTs?\b|\bVJNT\b|\bNT\b)|nomadic|de-?notified",
    "General": r"(?<!in )\bgeneral\b(?=\s*(?:,|/|\(|and\b|or\b|categor|caste|class))|unreserved|non-reserved",
}
# Not one of the categories people are asked about, so these need reading.
UNCLEAR_CATEGORY = re.compile(r"\bEWS\b|economically (?:weaker|backward)|minorit|wom[ae]n[^.]{0,20}\bor\b|women category|such as|"
                              r"\bvillage|school|population|district|\bmarri|\bspouses?\b|hostel|welfare dep|office|debarred|disab|\binter-?caste|other communit", re.I)
# What people are asked about themselves -> how the text says it.
GROUPS = {
    "Student": r"\bstudents?\b|studying|enrolled in|pursuing|admitted to(?!.*(?:health|hospital))|admission in",
    "Farmer": r"\bfarmers?\b|cultivators?\b|agriculturists?\b",
    "Fisherman": r"\bfisher(?:man|men|folk|woman|women|s)?\b",
    "Construction worker": r"construction workers?|construction labou?rers?|building and (?:other )?construction",
    "Artisan or weaver": r"\bartisans?\b|\bweavers?\b|craftsperson|craftsm[ae]n",
    "Business owner": r"\bentrepreneurs?\b|business owner|\bMSME\b|enterprise\b|\bfirm\b|start-?up",
    "Unemployed": r"\bunemployed\b",
    "Disabled": r"\bdisab(?:led|ility|ilities)\b|differently.abled|specially.abled|divyang|handicapped|visually impaired|"
                r"hearing impaired",
    "Widow": r"\bwidow(?:ed|er|s)?\b",
    "Pregnant or new mother": r"\bpregnant\b|lactating",
    "Below poverty line": r"\bBPL\b|below (?:the )?poverty line|antyodaya|\bAAY\b",
    "Minority": r"(?<!converted to )(?:\bminority\b|\bminorities\b|\bmuslim|\bchristian|\bsikh|\bbuddhist|\bparsi|\bjain\b)",
    "Ex-serviceman or family": r"ex-?\s?service\s?m[ae]n|\bveterans?\b|war widow",
    "Transgender": r"\btransgender",
}
# Tags that say who a scheme is aimed at -> the group above, or None if people aren't asked about it.
AIMED_AT = {"Student": "Student", "Farmer": "Farmer", "Fisherman": "Fisherman", "Weaver": "Artisan or weaver",
            "Construction Worker": "Construction worker", "Artisan": "Artisan or weaver", "Widow": "Widow",
            "Disabled": "Disabled", "Pregnant Women": "Pregnant or new mother", "Minority": "Minority",
            "Ex-Serviceman": "Ex-serviceman or family", "Transgender": "Transgender", "Orphan": None}
PEOPLE = {"Individual", "Family", "Unknown", "All", "Artists", "Sportsperson", "Journalist", "Visitor"}
BUSINESSES = {"Business Entity", "Industries"}

SIDE_NOTE = re.compile(r"prefer|priorit|reserv|relax|post-selection|\bnote\b|exclusion|not eligible|ineligible", re.I)
OPTIONS = re.compile(r"\b(?:one|any|either)\b.*\b(?:of|following)\b|following (?:categor|criteria|condition)|\beither\b", re.I)
UNSURE = re.compile(r"^\W*in the\b|not eligible|relax|prefer|priorit|reserv|\bexcept|exempt|however|in case|\bif\b|\bunless|whichever|certificate|"
                    r"%|percent|will not|cannot|not be (?:given|provided|eligible|allowed)|\bfor (?:the )?(?:students|applicants|candidates|women|"
                    r"men|sc|st|obc)\b|\bnot applicable|\bwhere\b|\bwhen\b|\bmay\b", re.I)
# The sentence is about someone or something other than the person applying.
OTHERS = re.compile(r"\b(?:child(?:ren)?|sons?|daughters?|wards?|bride|bridegroom|groom|deceased|late|husband|wife|spouse|"
                    r"couple|parents?|father|mother|guardian|dependents?|dependants?|nominee|partner|members?|newborns?|infants?|"
                    r"baby|legal heirs?|famil(?:y|ies) of)\b", re.I)
# "a widow, or his dependant": the sentence offers another way in.
OTHER_WAY = re.compile(r"\bor\s+(?:the applicant|have|has|be\b|is\b|should|must|the \w+ (?:should|must|is|has)|demonstrate|his|her|their|an?\s|from|belong)|\band/or\b", re.I)
THINGS = re.compile(r"\b(?:goats?|sheep|cows?|calf|calves|buffalo\w*|cattle|animals?|birds?|trees?|plants?|vehicles?|boats?|"
                    r"vessels?|engines?|buildings? (?:should|must)|units? (?:should|must)|months)\b", re.I)
ORGANISATIONS = re.compile(r"\b(?:ngos?|organi[sz]ations?|institut\w+|societ(?:y|ies)|trusts?|units?|firms?|compan(?:y|ies)|schools?|"
                           r"colleges?|enterprises?|industr(?:y|ies)|business|projects?|homes?|agenc(?:y|ies)|establishments?|msmes?|"
                           r"event|hotels?|start-?ups?|panchayats?|groups?|shgs?)\b", re.I)
ALSO = re.compile(r"\balso (?:be )?(?:eligible|apply|avail|covered|entitled)|can also", re.I)
# Being asked for a state covers these, so they aren't listed as something left to check.
RESIDENCE = re.compile(r"\b(?:residents?|domiciles?|natives?|citizens?|indian national|residing)\b", re.I)
MUST = re.compile(r"\b(?:should|must|shall|has to|have to|needs? to)\b|^only\b|\bis open to\b", re.I)
NEGATIVE = re.compile(r"\b(?:should|must|shall)\s+(?:not|neither|never)\b|\bnot be\b|\bshould no\b", re.I)


def _sentences(text):
    """Yields (sentence, is it one of several options). Side notes such as preferences are skipped."""
    lines = text.split("\n")
    headings = [line for line in lines if not re.match(r"\s*- ", line)
                and not re.search(r"eligib|criteria|applicant (?:should|must)|\bnote\b", line, re.I) and len(line) < 90
                and not SIDE_NOTE.search(line)]
    several = len(headings) > 1 or any(re.fullmatch(r"[\s(-]*(?:or|and/or)[\s),.:-]*", line, re.I) for line in lines)
    skipping = nested_options = False
    for line in lines:
        bullet = re.match(r"(\s*)- (.*)", line)
        depth, body = (len(bullet[1]), bullet[2]) if bullet else (0, line)
        if (not bullet or depth == 0) and re.fullmatch(r"[^.]{0,80}?:?", body) and SIDE_NOTE.search(body) \
                and not MUST.search(body):
            skipping = True
            continue
        if not bullet and not SIDE_NOTE.search(body):
            skipping = False
        if skipping:
            continue
        if depth == 0:
            nested_options = bool(OPTIONS.search(body))
        for part in re.split(r"(?<=[a-z.)])\s*1\.\s*(?=[A-Z])|(?<=[a-z)]{3}\.)\s+(?=[A-Z])", body):
            if part.strip() and not re.match(r"\W*note\b", part, re.I):
                yield part.strip(), several or (depth > 0 and nested_options) or bool(re.search(r"\(or\)", part, re.I))


# ---------- Age ----------

NUM = r"(\d{1,3})(?:\s*(?:years?|yrs?))?"
OF = r"(?: than)?(?: the)?(?: age)?(?: of)?(?: is)?\s*"
NOT = r"\bnot\s+(?:be\s+)?(?:aged\s+)?(?:have\s+)?"
# "not less than 60" must be understood before "less than 60" is looked for.
AGE_WORDS = [(NOT + r"(?:less|below|under|younger)\b", "ATLEAST"),
             (NOT + r"(?:more|above|over|older|exceed\w*|greater)\b", "ATMOST"),
             (r"\((?:forty|thirty|fifty|sixty|eighteen|twenty)[^)]*\)", " ")]
AGE_RANGE = re.compile(rf"\b{NUM}\s*(?:-|–|to|and|till|upto|up to)\s*{NUM}\b", re.I)
AGE_MIN = re.compile(rf"(?:ATLEAST|\babove|\bover|at ?least|minimum(?: \w+){{0,3}}|completed|attained|"
                     rf"(?:more|older|greater)(?= than)){OF}{NUM}|"
                     rf"\b{NUM}(?: of age| old| in age)?\s*(?:\(?completed\)?\s*)?(?:and|or|&|/)?\s*(?:above|older|more|over)\b")
AGE_MAX = re.compile(rf"(?P<strict>\bbelow|\bunder|(?:less|younger)(?= than)){OF}{NUM}|"
                     rf"(?:ATMOST|maximum(?: \w+){{0,3}}|up ?to){OF}{NUM}|"
                     rf"\b{NUM}(?: of age| old)?\s*(?:and|or|&)\s*(?:below|under|less|younger)\b")


def read_age(sentence):
    """Returns (lowest, highest), or None if the numbers can't all be explained."""
    text = re.sub(r"\((?:[^()]*\b(?:as on|as of)\b[^()]*)\)|\bas (?:on|of)\b.*|\bon the date.*", "", sentence).lower()
    for pattern, word in AGE_WORDS:
        text = re.sub(pattern, word, text)
    low = high = None
    if found := AGE_RANGE.search(text):
        low, high = int(found[1]), int(found[2])
        text = text[:found.start()] + text[found.end():]
        if low >= high:
            return None
    else:
        if found := AGE_MAX.search(text):
            high = int(next(g for g in found.groups()[1:] if g)) - (1 if found["strict"] else 0)
            text = text[:found.start()] + " ; " + text[found.end():]
        if found := AGE_MIN.search(text):
            low = int(next(g for g in found.groups() if g))
            text = text[:found.start()] + " ; " + text[found.end():]
    if (low is None and high is None) or re.search(r"\d", text) or (low is not None and high is not None and low > high):
        return None
    return low, high


# ---------- Income ----------

AMOUNT = re.compile(r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:/-)?\s*(lakhs?|lacs?|lpa|crores?|thousand)?", re.I)
UP_TO = re.compile(r"not\s+(?:be\s+)?(?:exceed|more|above|greater|cross|over)|(?<!not )(?:less|lower) than|below|\bunder\b|up ?to|"
                   r"within|maximum|or (?:less|below)|and below|not exceeding|does not exceed|ceiling|limit", re.I)
MORE_THAN = re.compile(r"(?<!not )(?<!not be )(?:more|greater) than|\bminimum|at least|(?<!not )\babove\b|between", re.I)


def read_income(sentence):
    """Returns the yearly limits in rupees, or None if it isn't plainly an upper limit."""
    text = re.sub(r"\b(?:19|20)\d\d(?:\s*-\s*\d+)?\b(?!,)|\(\d+\)|\d+\s*(?:months|years?|days|%|st|nd|rd|th)\b", " ", sentence)
    values = []
    for number, unit in AMOUNT.findall(text):
        value = float(number.replace(",", ""))
        unit = unit.lower()
        value *= 1e5 if unit.startswith(("la", "lp")) else 1e7 if unit.startswith("cr") else 1e3 if unit else 1
        values.append(int(value))
    monthly = bool(re.search(r"month", sentence, re.I))
    yearly = bool(re.search(r"annual|annum|year|p\.a|\blpa\b", sentence, re.I))
    if not values or MORE_THAN.search(text) or not UP_TO.search(text) or (monthly and yearly):
        return None
    values = [v * 12 if monthly else v for v in values]
    return values if all(5000 <= v <= 5_000_000 for v in values) else None


# ---------- All rules ----------

def _found(patterns, text):
    return [name for name, pattern in patterns.items() if re.search(pattern, text, re.I)]


def _left_to_read(conditions, check):
    """The conditions a person has to read themselves, word for word."""
    left = []
    for sentence, topics in conditions:
        is_heading = not MUST.search(sentence) and (len(sentence) < 40 or sentence.endswith(":"))
        is_residence = RESIDENCE.search(sentence) and len(sentence) < 90 and not re.search(r"\d|rural|urban|village", sentence)
        # A long sentence usually says more than the rule that was read from it.
        fully_read = topics and not topics & check and len(sentence) < 100
        if not (is_heading or is_residence or fully_read) and sentence not in left:
            left.append(sentence)
    return left


def read_rules(scheme, evidence=None):
    """Everything the matcher uses. Limits are only set when they can safely rule someone out."""
    ages, incomes, genders, groups, check = [], [], [], [], set()
    evidence = [] if evidence is None else evidence  # (rule, sentence) pairs, for checking this code
    categories = None
    conditions = []  # [sentence, topics read from it], in the scheme's own order
    for sentence, optional in _sentences(scheme["eligibility"]):
        already = len(evidence)
        conditions.append([sentence, set()])
        must = MUST.search(sentence)
        before = sentence[:must.start()] if must else sentence
        about_others = bool(OTHERS.search(before))
        plain = not (optional or about_others or UNSURE.search(sentence) or OTHER_WAY.search(sentence))

        if re.search(r"\bage[ds]?\b|years? old|\byears\b.{0,12}\b(?:above|below|older)|between.{1,20}years", sentence, re.I) \
                and re.search(r"\d", sentence) and not THINGS.search(sentence) \
                and not re.search(r"experience|resid|domicile|service|standing|membership|continuous|last \d|previous", sentence, re.I):
            age = read_age(sentence)
            if age and plain and not ORGANISATIONS.search(before) \
                    and not re.search(r"\b(?:fe)?male|\bm[ae]n\b|\bboys?\b|\bchild who|\bmother|\bcategory\b|\bmarriage|\bchildren\b|\bmember of the fund", sentence, re.I):
                ages.append(age)
                evidence.append(("age", age, sentence))
            else:
                check.add("age")
        if re.search(r"\bincome\b", sentence, re.I) and re.search(r"\d", sentence) and "income tax" not in sentence.lower():
            limits = read_income(sentence)
            if limits and not (optional or UNSURE.search(sentence) or OTHER_WAY.search(sentence)) \
                    and not re.match(r"\W*(?:sc|st|obc|minority)\b", sentence, re.I):
                shared = re.search(r"famil|parent|household|guardian|combined|spouse|couple", sentence, re.I)
                incomes.append((min(limits), max(limits) if shared else None))
                evidence.append(("income", incomes[-1], sentence))
            else:
                check.add("income")

        conditions[-1][1] |= {topic for topic, *_ in evidence[already:]}
        if not must or NEGATIVE.search(sentence):
            continue
        said = sentence[must.start():]
        # "should be a widow", not "should submit the widow's documents"
        is_a = re.match(r"\W*(?:\w+\W+){1,3}?(?:be|belong|have|live|living|come|hail|possess|suffer\w*)\b", said + " ", re.I) \
            or must.group().lower() in ("only", "is open to")
        if not is_a or re.search(r"\bproject|\bapplication|\bdocument|\baccount|\bbank\b|\bcourse (?:should|must)", before, re.I):
            continue
        organisation = bool(ORGANISATIONS.search(before))
        own = not (about_others or organisation)

        women = re.search(r"\b(?:wom[ae]n|females?|girls?|lady|ladies|widows?|pregnant|lactating|unmarried mother)\b", said, re.I)
        men = re.search(r"\b(?:m[ae]n|males?|boys?|widowers?|transgender)\b", said, re.I)
        only_women = re.match(r"(?:should|must|shall|has to|have to|needs? to|only|is open to)\s+(?:also\s+)?(?:be\s+)?(?:an?\s+|the\s+|all\s+)?"
                              r"(?:[\w()-]+\s+){0,5}?(?:wom[ae]n|females?|girls?|lady|ladies|widows?|pregnant)\b(?! of|['’]s)", said, re.I) \
            and not re.search(r"service|\besm\b|\bward|dependen|orphan|school|\bor (?!lactating|widow|wom|girl|destitute|divorc|desert|abandon|separat|older|above|more)|cal(?:f|ves)|child and no|children|\bmale|only one (?:living )?girl", said, re.I)
        if women and own and not men and not only_women:
            genders.append("check")
        elif women and own and not men:
            genders.append("Female" if plain else "check")
            if plain:
                evidence.append(("gender", "Female", sentence))

        cats = _found(CATEGORIES, said)
        if own and re.search(r"\bEWS\b|economically (?:weaker|backward)", said, re.I):
            check.add("category")
        if cats and own and re.search(r"\b(?:belong|be|from|member)\b", said, re.I):
            if plain and not UNCLEAR_CATEGORY.search(said) \
                    and not re.search(r"\bor\b.{0,40}\b(?:wom[ae]n|poor|bpl|below|minorit|disab|widow|landless|farmer|labou?r)", said, re.I):
                new = set(cats)
                if categories is not None and categories != new:
                    check.add("category")
                categories = new | (categories or set())
                evidence.append(("category", sorted(new), sentence))
            else:
                check.add("category")
        elif re.search(r"\bbelong", said, re.I) and re.search(r"\bcaste|\bcommunit|\btribe", said, re.I) \
                and own and not _found(GROUPS, said):
            check.add("category")

        named = _found(GROUPS, said)
        if organisation and not about_others:
            named = ["Business owner"] if "Business owner" in named else []
        if named and not about_others:
            # Many conditions in one sentence can't be told apart from alternatives.
            relative = re.search(r"\b(?:child(?:ren)?|sons?|daughters?|wards?|spouses?|wife|dependents?|dependants?) of\b|"
                                 r"\b(?:parents?|guardians?|mother|father)\W+(?:guardians? )?of\b|maximum number|classroom|capacity|"
                                 r"for all students|benches|general public|\bor (?:youths?|in\b|any|other|individuals?|self|groups?|societ)",
                                 sentence, re.I)
            if plain and not relative and not (cats and (OPTIONS.search(sentence) or "Minority" in named)) and len(named) <= 3 and not (cats and re.search(r"\bor\b", said) and "Student" not in named):
                groups.append(named)
                evidence.append(("group", named, sentence))
            else:
                check.add("group")
        conditions[-1][1] |= {topic for topic, *_ in evidence[already:]}

    if ALSO.search(scheme["eligibility"]):
        check |= {topic for topic, found in (("category", categories), ("group", groups), ("gender", genders)) if found}
        groups, genders = [], ["check"] if genders else []

    hints = scheme.get("machine_criteria", {})
    rules = {}
    # Different limits usually belong to different kinds of applicant.
    if len({a for a, _ in ages if a is not None}) > 1 or len({b for _, b in ages if b is not None}) > 1:
        check.add("age")
    if "age" not in check:
        for name, pick in (("age_min", 0), ("age_max", 1)):
            if values := [a[pick] for a in ages if a[pick] is not None]:
                rules[name] = values[0]
        if rules.get("age_min", 0) > rules.get("age_max", 200):
            rules.pop("age_min"), rules.pop("age_max")
            check.add("age")
        # The source read an age here that this code didn't.
        elif not ages and ("age_min" in hints or "age_max" in hints):
            check.add("age")
    if incomes and "income" not in check:
        rules["income_sure"] = min(low for low, _ in incomes)
        if all(high for _, high in incomes):
            rules["income_max"] = max(high for _, high in incomes)
    elif not incomes and "income_max" in hints:
        check.add("income")
    if "Female" in genders and "check" not in genders:
        rules["gender"] = "Female"
    elif genders or hints.get("gender"):
        check.add("gender")
    if categories and "category" not in check:
        rules["categories"] = sorted(categories)
    elif not categories and hints.get("caste") and "General" not in hints["caste"]:
        check.add("category")
    if groups:
        unique = {tuple(g) for g in groups}
        rules["groups"] = [list(g) for g in sorted(unique) if not any(set(o) < set(g) for o in unique)]

    # The tags say who it's for even when no sentence was clear enough to use.
    for topic, rule, tags in (("gender", "gender", {"Women", "Girl"}), ("category", "categories", {"SC", "ST", "OBC"}),
                              ("age", "age_min", {"Senior Citizen", "Child"})):
        if rule not in rules and not (topic == "age" and "age_max" in rules) and tags & set(scheme["tags"]):
            check.add(topic)

    rules["other"] = _left_to_read(conditions, check)

    required = {g for option in rules.get("groups", []) for g in option}
    aimed = [AIMED_AT[t] or t for t in scheme["tags"] if t in AIMED_AT]
    if "gender" not in rules and {"Women", "Girl"} & set(scheme["tags"]):
        aimed.append("Women and girls")
    rules["aimed_at"] = sorted(set(aimed) - required)
    rules["aimed_at_categories"] = [] if "categories" in rules else sorted({"SC", "ST", "OBC"} & set(scheme["tags"]))
    who = set(scheme["beneficiaries"])
    rules["open_to"] = [name for name, kinds in (("People", PEOPLE), ("Businesses", BUSINESSES)) if who & kinds]
    rules["check"] = sorted(check)
    return rules
