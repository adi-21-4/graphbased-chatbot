from neo4j import READ_ACCESS, GraphDatabase

from config import NEO4J_URI, NEO4J_USER, NEO4J_PASS

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))


def run_read_query(cypher: str, **params):
    """Run a parameterised query in a read-only transaction. Returns a list of dicts."""
    with driver.session(default_access_mode=READ_ACCESS) as session:
        return session.execute_read(lambda tx: tx.run(cypher, params).data())


_vocabulary = None


def get_vocabulary(reload=False):
    """The names searches can filter on, read from the graph once and then cached."""
    global _vocabulary
    if _vocabulary is None or reload:
        def names(pattern):
            return [r["name"] for r in run_read_query(
                f"MATCH {pattern} RETURN DISTINCT n.name AS name ORDER BY name")]

        _vocabulary = {
            "tags": names("(:Scheme)-[:HAS_TAG]->(n:Tag)"),
            "locations": names("(n:Location)-[:PART_OF]->(:Location)"),
            "departments": names("(:Scheme)-[:LIES_UNDER]->(n:Department)"),
            "run_by": names("(:Scheme)-[:IS_UNDER]->(n:SchemeBy)"),
        }
    return _vocabulary


def close():
    driver.close()
