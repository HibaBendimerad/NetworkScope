
import os

from neo4j import GraphDatabase


class Neo4jConnection:
    """
    Manage the Neo4j driver and database configuration.

    Driver creation does not require Neo4j to be reachable.
    Connectivity can be checked explicitly when needed.
    """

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

        # Create the driver without forcing an immediate connection.
        self.driver = GraphDatabase.driver(
            self.uri,
            auth=(self.username, self.password)
        )

    def verify_connectivity(self):
        """Check whether the Neo4j server is reachable."""
        self.driver.verify_connectivity()

    def close(self):
        """Close the Neo4j driver."""
        self.driver.close()
