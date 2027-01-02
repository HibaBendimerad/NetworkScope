
import uuid

from database.operations import (
    create_relationship,
    delete_relationship,
)

from database.exceptions import (
    ValidationError,
    ConflictError,
    NotFoundError,
)


def get_relationship_id(
    driver,
    database,
    relationship_type,
    source_id,
    target_id,
):
    """
    Retrieve a relationship UUID directly from Neo4j.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (source:Entity)-[r]->(target:Entity)
            WHERE type(r) = $relationship_type
              AND source.id = $source_id
              AND target.id = $target_id
            RETURN r.id AS id
            """,
            relationship_type=relationship_type,
            source_id=source_id,
            target_id=target_id,
        ).single()

    assert result is not None, (
        f"{relationship_type} relationship was not found."
    )

    return result["id"]


def test_delete_relationship_scenarios(
    create_test_node,
    unique_mac,
    neo4j_driver,
):
    """
    Test relationship deletion, registry preservation,
    mandatory relationship protection, and UUID validation.
    """

    driver, database = neo4j_driver

    # Prepare temporary graph data.
    site = create_test_node(
        "Site",
        {
            "name": f"Delete Test Site {uuid.uuid4().hex[:8]}",
            "location": "Test",
        },
    )

    equipment = create_test_node(
        "Equipment",
        {
            "name": "Delete Test Router",
            "vendor": "TestVendor",
            "model": "TestModel",
            "mac_address": unique_mac(),
        },
        device_type="Router",
        relationships=[
            {
                "type": "LOCATED_AT",
                "source": "new_node",
                "target": site["node"]["id"],
            }
        ],
    )

    interface1 = create_test_node(
        "NetworkInterface",
        {
            "name": "delete-test-interface-1",
            "mac_address": unique_mac(),
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment["node"]["id"],
                "target": "new_node",
            }
        ],
    )

    interface2 = create_test_node(
        "NetworkInterface",
        {
            "name": "delete-test-interface-2",
            "mac_address": unique_mac(),
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment["node"]["id"],
                "target": "new_node",
            }
        ],
    )

    # Test 1: Delete a valid CONNECTED_TO relationship.
    connection = create_relationship(
        "CONNECTED_TO",
        interface1["node"]["id"],
        interface2["node"]["id"],
        {
            "bandwidth": 1000,
            "latency": 2,
            "status": "active",
            "type": "fiber",
            "cost": 10,
        },
    )

    connection_id = connection["id"]

    deletion = delete_relationship(connection_id)

    assert deletion["deleted"] is True
    assert deletion["id"] == connection_id
    assert deletion["type"] == "CONNECTED_TO"

    # Test 2: Preserve the relationship registry.
    with driver.session(database=database) as session:
        registry_result = session.run(
            """
            MATCH (r:RelationshipRegistry {id: $id})
            RETURN r.entity_kind AS entity_kind
            """,
            id=connection_id,
        ).single()

        graph_result = session.run(
            """
            MATCH ()-[r]->()
            WHERE r.id = $id
            RETURN count(r) AS total
            """,
            id=connection_id,
        ).single()

    assert registry_result is not None
    assert registry_result["entity_kind"] == "relationship"
    assert graph_result["total"] == 0

    # Test 3: Protect mandatory LOCATED_AT cardinality.
    located_at_id = get_relationship_id(
        driver,
        database,
        "LOCATED_AT",
        equipment["node"]["id"],
        site["node"]["id"],
    )

    try:
        delete_relationship(located_at_id)
        assert False, (
            "Mandatory LOCATED_AT relationship was deleted."
        )
    except ConflictError:
        pass

    # Verify that the mandatory relationship still exists.
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (:Equipment {id: $equipment_id})
                  -[r:LOCATED_AT]->(:Site {id: $site_id})
            WHERE r.id = $relationship_id
            RETURN count(r) AS total
            """,
            equipment_id=equipment["node"]["id"],
            site_id=site["node"]["id"],
            relationship_id=located_at_id,
        ).single()

    assert result["total"] == 1

    # Test 4: Reject an unknown relationship UUID.
    unknown_id = str(uuid.uuid4())

    try:
        delete_relationship(unknown_id)
        assert False, "Unknown relationship UUID was accepted."
    except NotFoundError:
        pass

    # Test 5: Reject a node UUID instead of a relationship UUID.
    try:
        delete_relationship(equipment["node"]["id"])
        assert False, "Node UUID was accepted as a relationship UUID."
    except ValidationError:
        pass
