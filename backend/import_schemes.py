from pathlib import Path

from neo4j import GraphDatabase
import pandas as pd

from config import NEO4J_URI, NEO4J_USER, NEO4J_PASS

CSV_FILE = Path(__file__).parent / "dataset.csv"

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))

SCHEME_QUERY = """
MERGE (s:Scheme {name: $schemeName})
MERGE (sb:SchemeBy {name: $schemeBy})
MERGE (sl:Location {name: $schemeLocation})
MERGE (fb:Founder {name: $foundedBy})
MERGE (d:Department {name: $departmentName})
MERGE (b:Beneficiary {name: $beneficiary})
MERGE (o:Objective {name: $schemeObjective})
MERGE (desc:Description {text: $description})

MERGE (s)-[:IS_UNDER]->(sb)
MERGE (s)-[:HAS_LOCATION]->(sl)
MERGE (s)-[:FOUNDED_BY]->(fb)
MERGE (s)-[:LIES_UNDER]->(d)
MERGE (s)-[:BENEFITS]->(b)
MERGE (s)-[:HAS_OBJECTIVE]->(o)
MERGE (s)-[:DETAILS]->(desc)
MERGE (sb)-[:OF_LOCATION]->(sl)
"""

# One Tag node per tag, not one node per scheme holding the whole
# comma-separated string, so schemes sharing a tag share a Tag node.
TAG_QUERY = """
MATCH (s:Scheme {name: $schemeName})
MERGE (t:Tag {name: $tagName})
MERGE (s)-[:HAS_TAG]->(t)
"""


def insert_scheme(tx, row):
    tx.run(
        SCHEME_QUERY,
        schemeName=row["schemeName"],
        schemeBy=row["schemeBy"],
        schemeLocation=row["schemeLocation"],
        foundedBy=row["foundedBy"],
        departmentName=row["departmentName"],
        beneficiary=row["Beneficiary"],
        schemeObjective=row["schemeObjective"],
        description=row["description"],
    )

    tags_raw = row.get("tags", "") or ""
    tag_list = [t.strip() for t in str(tags_raw).split(",") if t.strip()]
    for tag in tag_list:
        tx.run(TAG_QUERY, schemeName=row["schemeName"], tagName=tag)


df = pd.read_csv(CSV_FILE).fillna("Unknown")

with driver.session() as session:
    for _, row in df.iterrows():
        session.execute_write(insert_scheme, row.to_dict())

driver.close()
print("Data imported into Neo4j successfully.")
