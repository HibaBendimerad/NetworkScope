
import os

from neo4j import GraphDatabase


class Neo4jConnection:

    def __init__(self):
        self.uri = os.getenv(
            "NEO4J_URI",
            "neo4j://127.0.0.1:7687"
        )

        self.username = os.getenv(
            "NEO4J_USERNAME",
            "neo4j"
        )

        self.password = os.getenv("NEO4J_PASSWORD")

        self.database = os.getenv(
            "NEO4J_DATABASE",
            "networkscope"
        )

        if not self.password:
            raise ValueError(
                "NEO4J_PASSWORD environment variable is not set."
            )

        self.driver = GraphDatabase.driver(
            self.uri,
            auth=(self.username, self.password)
        )

        self.driver.verify_connectivity()

    def close(self):
        self.driver.close()
