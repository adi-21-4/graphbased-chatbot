"""Makes the graph in Neo4j match schemes.json, which build_schemes.py creates.

    python import_schemes.py            load or update the graph
    python import_schemes.py --check    only compare the graph with the file

Schemes, tags, places and so on that are not in the file are deleted from the graph.
Who can apply comes from "rules", read from the eligibility text by rules.py. The source's own "machine_criteria"
are not loaded, because they are not reliable enough.
"""
import argparse
import json
import re
import sys
from pathlib import Path

from graph_query import driver
from meaning import MeaningUnavailable, make_vectors, scheme_text, text_key

JSON_FILE = Path(__file__).parent / "schemes.json"
COUNTRY = "National"

# Text copied from schemes.json onto each Scheme node.
TEXT_FIELDS = ("id", "objective", "benefits", "eligibility", "exclusions", "link", "source", "collected", "note",
               "verified", "verified_source")

# Row field -> (relationship from Scheme, node label)
LINKS = {
    "schemeBy": ("IS_UNDER", "SchemeBy"),
    "schemeLocation": ("HAS_LOCATION", "Location"),
    "foundedBy": ("FOUNDED_BY", "Founder"),
    "departmentName": ("LIES_UNDER", "Department"),
    "Beneficiary": ("BENEFITS", "Beneficiary"),
    "tags": ("HAS_TAG", "Tag"),
}

# Each scheme has one Eligibility node: its limits, linked to shared nodes for the people it is for.
RULE_FIELDS = ("age_min", "age_max", "income_sure", "income_max", "open_to", "check", "other")
RULE_LINKS = {"FOR_GENDER": "Gender", "FOR_CATEGORY": "Category", "FOR_GROUP": "Group", "AIMED_AT": "Group",
              "AIMED_AT_CATEGORY": "Category"}
RULE_LABELS = ("Gender", "Category", "Group")


def rule_links(rules):
    """Every link from an Eligibility node. Someone must fit one group from each numbered condition."""
    return [
        *([{"rel": "FOR_GENDER", "name": rules["gender"], "condition": 0}] if rules.get("gender") else []),
        *({"rel": "FOR_CATEGORY", "name": c, "condition": 0} for c in rules.get("categories", [])),
        *({"rel": "FOR_GROUP", "name": g, "condition": i} for i, option in enumerate(rules.get("groups", []))
          for g in option),
        *({"rel": "AIMED_AT", "name": g, "condition": 0} for g in rules["aimed_at"]),
        *({"rel": "AIMED_AT_CATEGORY", "name": c, "condition": 0} for c in rules["aimed_at_categories"]),
    ]


def scheme_errors(scheme):
    """Why a scheme can't be trusted or shown. Empty if it is fine."""
    errors = [f"no {field}" for field in ("name", "level", "location", "government", "department", "beneficiaries",
                                          "tags", "objective", "benefits", "eligibility") if not scheme.get(field)]
    if "rules" not in scheme:
        errors.append("no rules, build the file again")
    if not re.match(r"https?://", scheme.get("source") or ""):
        errors.append("no source link")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", scheme.get("collected") or ""):
        errors.append("no collection date")
    return errors


def read_file(path):
    """Returns (rows, places). Each row has the scheme's text in "props" and lists of linked names."""
    schemes = json.loads(path.read_text(encoding="utf-8"))
    problems = [f"{s.get('name') or 'unnamed scheme'}: {', '.join(e)}" for s in schemes if (e := scheme_errors(s))]
    names = [(s.get("name") or "").lower() for s in schemes]
    problems += [f"{name}: repeated" for name in sorted(set(names)) if name and names.count(name) > 1]
    if problems or not schemes:
        sys.exit(f"{path.name} was not loaded:\n- " + "\n- ".join(problems or ["it has no schemes"]))

    rows = [{
        "name": s["name"],
        "props": {
            "name": s["name"],
            "description": "",
            **{field: s[field] for field in TEXT_FIELDS},
            "documents": s["documents"],
            # Neo4j can't store a list of objects, so these two lists line up.
            "apply_modes": [way["mode"] for way in s["apply"]],
            "apply_steps": [way["steps"] for way in s["apply"]],
        },
        "schemeBy": [s["level"]],
        "schemeLocation": [s["location"]],
        "foundedBy": [s["government"]],
        "departmentName": [s["department"]],
        "Beneficiary": s["beneficiaries"],
        "tags": s["tags"],
        "rules": {"name": s["name"], **{f: s["rules"][f] for f in RULE_FIELDS if f in s["rules"]}},
        "rule_links": rule_links(s["rules"]),
    } for s in schemes]
    return rows, read_places({s["location"] for s in schemes})


def read_places(locations):
    """Every place with what it is part of: Bihar -> National."""
    return [{"name": COUNTRY, "kind": "country", "parent": None},
            *({"name": name, "kind": "state", "parent": COUNTRY} for name in sorted(set(locations) - {COUNTRY}))]


def create_indexes(session):
    """Uniqueness constraints stop duplicate nodes and index their names."""
    for label in ["Scheme", "Eligibility", *(label for _, label in LINKS.values()), *RULE_LABELS]:
        session.run(f"CREATE CONSTRAINT {label.lower()}_name_unique IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.name IS UNIQUE").consume()
    session.run("""
        CREATE FULLTEXT INDEX scheme_text IF NOT EXISTS
        FOR (s:Scheme) ON EACH [s.name, s.objective, s.description]
        OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}""").consume()
    session.run("""
        CREATE VECTOR INDEX scheme_meaning IF NOT EXISTS FOR (s:Scheme) ON s.vector
        OPTIONS {indexConfig: {`vector.similarity_function`: 'cosine'}}""").consume()


def vector_key(row):
    return text_key(scheme_text(row["name"], row["props"]["objective"]))


def load(tx, rows, places, vectors):
    """One transaction, so a failure part-way leaves the graph as it was."""
    tx.run("MATCH (s:Scheme) WHERE NOT s.name IN $names DETACH DELETE s", names=[row["name"] for row in rows]).consume()
    tx.run("""
        UNWIND $rows AS row
        MERGE (s:Scheme {name: row.name})
        WITH s, row, s.vector AS vector, s.vector_key AS key
        SET s = row.props, s.vector = vector, s.vector_key = key
        WITH s MATCH (s)-[r]->()
        DELETE r""", rows=rows).consume()
    # Vectors are large, so send only the ones the graph doesn't have yet.
    stored = {r["key"] for r in tx.run("MATCH (s:Scheme) WHERE s.vector IS NOT NULL RETURN s.name + s.vector_key AS key")}
    tx.run("""
        UNWIND $rows AS row
        MATCH (s:Scheme {name: row.name})
        SET s.vector_key = row.key
        WITH s, row CALL db.create.setNodeVectorProperty(s, 'vector', row.vector)""",
        rows=[{"name": row["name"], "key": key, "vector": vectors[key]} for row in rows
              if (key := vector_key(row)) in vectors and row["name"] + key not in stored]).consume()

    tx.run("UNWIND $places AS p MERGE (l:Location {name: p.name}) SET l.kind = p.kind", places=places).consume()
    tx.run("""
        UNWIND $places AS p
        MATCH (l:Location {name: p.name}), (parent:Location {name: p.parent})
        MERGE (l)-[:PART_OF]->(parent)""", places=[p for p in places if p["parent"]]).consume()

    for column, (rel, label) in LINKS.items():
        tx.run(f"""
            UNWIND $rows AS row
            MATCH (s:Scheme {{name: row.name}})
            UNWIND row.values AS value
            MERGE (n:{label} {{name: value}})
            MERGE (s)-[:{rel}]->(n)""",
            rows=[{"name": row["name"], "values": row[column]} for row in rows]).consume()

    load_rules(tx, rows)

    for column, (_, label) in LINKS.items():
        tx.run(f"MATCH (n:{label}) WHERE NOT n.name IN $names DETACH DELETE n",
               names=names_in_use(rows, places, column)).consume()


def load_rules(tx, rows):
    tx.run("MATCH (e:Eligibility) DETACH DELETE e").consume()
    tx.run("""
        UNWIND $rows AS row
        MATCH (s:Scheme {name: row.name})
        CREATE (s)-[:HAS_RULES]->(e:Eligibility)
        SET e = row""", rows=[row["rules"] for row in rows]).consume()
    for rel, label in RULE_LINKS.items():
        tx.run(f"""
            UNWIND $links AS link
            MATCH (e:Eligibility {{name: link.scheme}})
            MERGE (n:{label} {{name: link.name}})
            CREATE (e)-[:{rel} {{condition: link.condition}}]->(n)""",
            links=[{"scheme": row["name"], **link} for row in rows for link in row["rule_links"]
                   if link["rel"] == rel]).consume()
    for label in RULE_LABELS:
        tx.run(f"MATCH (n:{label}) WHERE NOT (n)<--(:Eligibility) DETACH DELETE n").consume()


def find_rule_problems(tx, rows):
    stored = {r["name"]: r for r in tx.run("""
        MATCH (s:Scheme)-[:HAS_RULES]->(e:Eligibility)
        OPTIONAL MATCH (e)-[r]->(n)
        RETURN s.name AS name, properties(e) AS rules, collect([type(r), n.name, r.condition]) AS links""")}
    wrong = []
    for row in rows:
        links = sorted([link["rel"], link["name"], link["condition"]] for link in row["rule_links"])
        found = stored.get(row["name"])
        if not found or found["rules"] != row["rules"] or sorted(x for x in found["links"] if x[0]) != links:
            wrong.append(row["name"])
    problems = [f"eligibility rules: {len(wrong)} schemes differ, e.g. {wrong[0]}"] if wrong else []
    total = tx.run("MATCH (e:Eligibility) RETURN count(e) AS n").single()["n"]
    if total != len(rows):
        problems.append(f"Eligibility: {total} nodes for {len(rows)} schemes")
    for label in RULE_LABELS:
        if unused := tx.run(f"MATCH (n:{label}) WHERE NOT (n)<--(:Eligibility) RETURN count(n) AS n").single()["n"]:
            problems.append(f"{label}: {unused} are not in the file")
    return problems


def names_in_use(rows, places, column):
    names = {value for row in rows for value in row[column]}
    return sorted(names | {p["name"] for p in places} if column == "schemeLocation" else names)


def find_problems(tx, rows, places):
    """Every difference between the graph and the file, as readable lines."""
    problems = []
    expected = {row["name"]: row for row in rows}
    stored = {r["name"]: r for r in tx.run(
        "MATCH (s:Scheme) RETURN s.name AS name, s {.*, vector: s.vector IS NOT NULL} AS props")}
    if missing := expected.keys() - stored.keys():
        problems.append(f"{len(missing)} schemes are missing, e.g. {min(missing)}")
    if extra := stored.keys() - expected.keys():
        problems.append(f"{len(extra)} schemes are not in the file, e.g. {min(extra)}")
    for prop in sorted({p for row in rows for p in row["props"]}):
        wrong = [n for n in expected.keys() & stored.keys() if stored[n]["props"].get(prop) != expected[n]["props"][prop]]
        if wrong:
            problems.append(f"{prop}: {len(wrong)} schemes differ, e.g. {wrong[0]}")
    old = [n for n in expected.keys() & stored.keys()
           if not stored[n]["props"]["vector"] or stored[n]["props"].get("vector_key") != vector_key(expected[n])]
    if old:
        problems.append(f"search by meaning: {len(old)} schemes have no up-to-date vector, e.g. {min(old)}")
    for column, (rel, label) in LINKS.items():
        result = tx.run(f"MATCH (s:Scheme)-[:{rel}]->(n:{label}) RETURN s.name AS name, collect(n.name) AS values")
        actual = {r["name"]: sorted(r["values"]) for r in result}
        wrong = [n for n, row in expected.items() if actual.get(n, []) != sorted(row[column])]
        if wrong:
            problems.append(f"{column}: {len(wrong)} schemes differ, e.g. {wrong[0]}")
        unused = tx.run(f"MATCH (n:{label}) WHERE NOT n.name IN $names RETURN count(n) AS n",
                        names=names_in_use(rows, places, column)).single()["n"]
        if unused:
            problems.append(f"{label}: {unused} are not in the file")
    parents = {r["name"]: r["parent"] for r in tx.run(
        "MATCH (l:Location)-[:PART_OF]->(p:Location) RETURN l.name AS name, p.name AS parent")}
    wrong = [p["name"] for p in places if parents.get(p["name"]) != p["parent"]]
    if wrong:
        problems.append(f"places: {len(wrong)} are linked wrongly, e.g. {wrong[0]}")
    return problems + find_rule_problems(tx, rows)


def main():
    parser = argparse.ArgumentParser(description="Loads the schemes into Neo4j.")
    parser.add_argument("--check", action="store_true", help="only compare the graph with the file")
    args = parser.parse_args()
    if not JSON_FILE.exists():
        sys.exit(f"Can't find {JSON_FILE.name}. Make it with build_schemes.py.")

    rows, places = read_file(JSON_FILE)
    vectors = {}
    if not args.check:
        try:
            vectors = make_vectors([scheme_text(row["name"], row["props"]["objective"]) for row in rows])
        except MeaningUnavailable as e:
            print(f"Search by meaning will not work: {e}\nStart Ollama, run \"ollama pull embeddinggemma\", then run this again.")
    with driver.session() as session:
        if not args.check:
            create_indexes(session)
            session.execute_write(load, rows, places, vectors)
        problems = session.execute_read(find_problems, rows, places)
    driver.close()

    if problems:
        sys.exit(f"The graph does not match {JSON_FILE.name}:\n- " + "\n- ".join(problems))
    print(f"The graph matches {JSON_FILE.name}: {len(rows)} schemes, {len(places)} places.")


if __name__ == "__main__":
    main()
