import uuid

import pytest

from app import app
from database.operations import create_node, delete_node


@pytest.fixture
def app_context():
    """
    Provide an active Flask application context for each test.
    """
    with app.app_context():
        yield app


@pytest.fixture
def neo4j_driver(app_context):
    """
    Provide the configured Neo4j driver and database.

    The driver belongs to the Flask application.
    It must not be closed after each test.
    """
    driver = app_context.config["NEO4J_DRIVER"]
    database = app_context.config["NEO4J_DATABASE"]

    yield driver, database


@pytest.fixture
def created_node_ids(app_context, neo4j_driver):
    """
    Track temporary nodes created during a test.

    Only nodes that still exist are deleted during cleanup.
    Cleanup is performed in reverse creation order.
    """
    node_ids = []
    driver, database = neo4j_driver

    yield node_ids

    cleanup_errors = []

    for node_id in reversed(node_ids):
        try:
            # Check whether the node still exists.
            with driver.session(database=database) as session:
                result = session.run(
                    """
                    MATCH (n:Entity {id: $id})
                    RETURN count(n) AS total
                    """,
                    id=node_id,
                ).single()

            if result["total"] == 0:
                continue

            # Delete only nodes that still exist.
            delete_node(node_id)

        except Exception as exc:
            cleanup_errors.append(
                f"Could not clean node {node_id}: "
                f"{type(exc).__name__}: {exc}"
            )

    if cleanup_errors:
        pytest.fail(
            "Test data cleanup failed:\n"
            + "\n".join(cleanup_errors)
        )

@pytest.fixture
def unique_mac():
    """
    Generate a unique MAC address for test data.
    """
    def generate():
        value = uuid.uuid4().int

        return ":".join(
            f"{(value >> shift) & 0xff:02X}"
            for shift in (40, 32, 24, 16, 8, 0)
        )

    return generate


@pytest.fixture
def create_test_node(app_context, created_node_ids):
    """
    Create a temporary NetworkScope node and track its UUID.
    """
    def create(
        node_type,
        properties,
        device_type=None,
        relationships=None,
    ):
        result = create_node(
            node_type,
            properties,
            device_type=device_type,
            initial_relationships=relationships,
        )

        node_id = result["node"]["id"]
        created_node_ids.append(node_id)

        return result

    return create
