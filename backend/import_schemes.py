"""Loads dataset.csv into Neo4j.

    python import_schemes.py           load or update the graph
    python import_schemes.py --check   only compare the graph with the CSV
    python import_schemes.py --prune   load, then delete retired schemes and unused nodes

Safe to run again after editing the CSV. Schemes no longer in the CSV are relabelled
RetiredScheme, which the app ignores, and are only deleted by --prune.
"""
import sys
from pathlib import Path

import pandas as pd

from graph_query import driver

CSV_FILE = Path(__file__).parent / "dataset.csv"
COUNTRY = "National"

# CSV column -> (relationship from Scheme, node label)
LINKS = {
    "schemeBy": ("IS_UNDER", "SchemeBy"),
    "schemeLocation": ("HAS_LOCATION", "Location"),
    "foundedBy": ("FOUNDED_BY", "Founder"),
    "departmentName": ("LIES_UNDER", "Department"),
    "Beneficiary": ("BENEFITS", "Beneficiary"),
    "tags": ("HAS_TAG", "Tag"),
}


def read_rows():
    """One dict per scheme, with every linked column as a list of node names."""
    df = pd.read_csv(CSV_FILE).fillna("Unknown")
    repeated = df.schemeName[df.schemeName.duplicated()].tolist()
    if repeated:
        sys.exit(f"dataset.csv repeats these scheme names: {repeated}")

    rows = []
    for record in df.to_dict("records"):
        row = {column: [str(record[column]).strip()] for column in LINKS}
        row["tags"] = list(dict.fromkeys(t.strip() for t in row["tags"][0].split(",") if t.strip()))
        # "Patna, Bihar" links to Patna. Patna is linked to Bihar by read_places().
        row["schemeLocation"] = [row["schemeLocation"][0].split(", ")[0]]
        rows.append({
            "name": record["schemeName"].strip(),
            "objective": record["schemeObjective"].strip(),
            "description": record["description"].strip(),
            **row,
        })
    return rows


def read_places():
    """Every place with what it is part of: Patna -> Bihar -> National."""
    places = {COUNTRY: {"name": COUNTRY, "kind": "country", "parent": None}}
    for location in pd.read_csv(CSV_FILE).schemeLocation.dropna().unique():
        *local, state = [part.strip() for part in location.split(",")]
        if state != COUNTRY:
            places[state] = {"name": state, "kind": "state", "parent": COUNTRY}
        for name in local:
            places[name] = {"name": name, "kind": "local", "parent": state}
    return list(places.values())


def create_indexes(session):
    """Uniqueness constraints stop duplicate nodes and index their names."""
    for label in ["Scheme", *(label for _, label in LINKS.values())]:
        session.run(f"CREATE CONSTRAINT {label.lower()}_name_unique IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.name IS UNIQUE").consume()
    session.run("""
        CREATE FULLTEXT INDEX scheme_text IF NOT EXISTS
        FOR (s:Scheme) ON EACH [s.name, s.objective, s.description]
        OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}""").consume()


def load(tx, rows, places):
    """One transaction, so a failure part-way leaves the graph as it was."""
    tx.run("MATCH (s:Scheme) WHERE NOT s.name IN $names SET s:RetiredScheme REMOVE s:Scheme",
           names=[row["name"] for row in rows]).consume()
    tx.run("""
        UNWIND $rows AS row
        MERGE (s:Scheme {name: row.name})
        SET s.objective = row.objective, s.description = row.description
        WITH s MATCH (s)-[r]->()
        DELETE r""", rows=rows).consume()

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


def prune(tx):
    """Delete retired schemes, then nodes no scheme or place links to."""
    tx.run("MATCH (s:RetiredScheme) DETACH DELETE s").consume()
    # Objective and Description nodes come from the first version of the graph.
    for label in {label for _, label in LINKS.values()} | {"Objective", "Description"}:
        tx.run(f"MATCH (n:{label}) WHERE NOT (n)--() DELETE n").consume()


def find_problems(tx, rows, places):
    """Every difference between the graph and the CSV, as readable lines."""
    problems = []
    expected = {row["name"]: row for row in rows}
    stored = {r["name"]: r for r in tx.run(
        "MATCH (s:Scheme) RETURN s.name AS name, s.objective AS objective, s.description AS description")}
    if missing := expected.keys() - stored.keys():
        problems.append(f"{len(missing)} schemes are missing, e.g. {min(missing)}")
    if extra := stored.keys() - expected.keys():
        problems.append(f"{len(extra)} schemes are not in the CSV, e.g. {min(extra)}")
    for prop in ("objective", "description"):
        wrong = [n for n in expected.keys() & stored.keys() if stored[n][prop] != expected[n][prop]]
        if wrong:
            problems.append(f"{prop}: {len(wrong)} schemes differ, e.g. {wrong[0]}")
    for column, (rel, label) in LINKS.items():
        result = tx.run(f"MATCH (s:Scheme)-[:{rel}]->(n:{label}) RETURN s.name AS name, collect(n.name) AS values")
        actual = {r["name"]: sorted(r["values"]) for r in result}
        wrong = [n for n, row in expected.items() if actual.get(n, []) != sorted(row[column])]
        if wrong:
            problems.append(f"{column}: {len(wrong)} schemes differ, e.g. {wrong[0]}")
    parents = {r["name"]: r["parent"] for r in tx.run(
        "MATCH (l:Location)-[:PART_OF]->(p:Location) RETURN l.name AS name, p.name AS parent")}
    wrong = [p["name"] for p in places if parents.get(p["name"]) != p["parent"]]
    if wrong:
        problems.append(f"places: {len(wrong)} are linked wrongly, e.g. {wrong[0]}")
    return problems


def main():
    rows, places = read_rows(), read_places()
    with driver.session() as session:
        if "--check" not in sys.argv:
            create_indexes(session)
            session.execute_write(load, rows, places)
            if "--prune" in sys.argv:
                session.execute_write(prune)
        problems = session.execute_read(find_problems, rows, places)
        retired = session.run("MATCH (s:RetiredScheme) RETURN count(s) AS n").single()["n"]
    driver.close()

    if problems:
        sys.exit("The graph does not match dataset.csv:\n- " + "\n- ".join(problems))
    print(f"The graph matches dataset.csv: {len(rows)} schemes, {len(places)} places.")
    if retired:
        print(f"{retired} retired schemes are kept but not used. Delete them with --prune.")


if __name__ == "__main__":
    main()
