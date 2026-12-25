from neo4j import GraphDatabase

from config import NEO4J_URI, NEO4J_USER, NEO4J_PASS


driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))


def run_cypher_query(cypher: str):
    """
    Execute a Cypher query and return JSON-friendly results.
    Handles both count queries and property-based queries.
    """
    with driver.session() as session:
        result = session.run(cypher)
        records = list(result)

        if not records:
            return []

        keys = records[0].keys()
        count_key = next((k for k in keys if "count" in k.lower()), None)
        if count_key is not None:
            return [{"count": records[0][count_key]}]

        output = []
        for record in records:
            row = {}
            for key, val in record.items():
                if val is None:
                    continue
                clean_key = key.split(".")[-1]
                row[clean_key] = val
            if row:
                output.append(row)

        return output


# Loads the actual distinct values in the graph for each entity label, so
# keyword/entity matching scales with whatever data is imported instead of
# relying on a hard-coded word list.
_GAZETTEER_LABELS = {
    "Location": "Location",
    "Department": "Department",
    "SchemeBy": "SchemeBy",
    "Founder": "Founder",
    "Beneficiary": "Beneficiary",
    "Tag": "Tag",
}

_gazetteer_cache = None


def get_gazetteer(force_reload: bool = False):
    """Returns {label: [distinct n.name values]} for every entity label, cached after first success."""
    global _gazetteer_cache
    if _gazetteer_cache is not None and not force_reload:
        return _gazetteer_cache

    gaz = {}
    load_failed = False
    try:
        with driver.session() as session:
            for label in _GAZETTEER_LABELS.values():
                result = session.run(f"MATCH (n:{label}) RETURN DISTINCT n.name AS name")
                values = sorted(
                    {r["name"] for r in result if r["name"]},
                    key=len,
                    reverse=True,
                )
                gaz[label] = values
    except Exception as e:
        print("Failed to load gazetteer from Neo4j:", e)
        gaz = {label: [] for label in _GAZETTEER_LABELS.values()}
        load_failed = True

    # Don't cache an empty result from a failed load, or entity matching
    # would stay broken even after Neo4j becomes reachable again.
    if not load_failed:
        _gazetteer_cache = gaz
    return gaz


def close():
    driver.close()