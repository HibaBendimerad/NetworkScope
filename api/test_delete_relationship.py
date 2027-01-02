
import uuid

from app import app
from database.operations import (
    create_node,
    create_relationship,
    delete_node,
    delete_relationship,
    _get_database_config,
)
from database.exceptions import (
    ValidationError,
    ConflictError,
    NotFoundError,
)

app.app_context().push()

created_ids = []


def unique_mac():
    value = uuid.uuid4().int
    return ":".join(
        f"{(value >> shift) & 0xff:02X}"
        for shift in (40, 32, 24, 16, 8, 0)
    )


def create_test_node(node_type, properties, device_type=None, relationships=None):
    result = create_node(
        node_type,
        properties,
        device_type=device_type,
        initial_relationships=relationships,
    )
    node_id = result["node"]["id"]
    created_ids.append(node_id)
    return result


def get_relationship_id(relationship_type, source_id, target_id):
    driver, database = _get_database_config()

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


try:
    print("\n--- Creating temporary nodes ---")

    site = create_test_node(
        "Site",
        {
            "name": "Delete Test Site",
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

    print("PASSED - Temporary nodes created.")

    print("\n--- Test 1: Delete a valid CONNECTED_TO relationship ---")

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

    print("PASSED - CONNECTED_TO relationship deleted.")

    print("\n--- Test 2: Preserve the relationship registry ---")

    driver, database = _get_database_config()

    with driver.session(database=database) as session:
        result = session.run(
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

    assert result is not None
    assert result["entity_kind"] == "relationship"
    assert graph_result["total"] == 0

    print("PASSED - Registry entry preserved after deletion.")

    print("\n--- Test 3: Protect mandatory LOCATED_AT cardinality ---")

    located_at_id = get_relationship_id(
        "LOCATED_AT",
        equipment["node"]["id"],
        site["node"]["id"],
    )

    try:
        delete_relationship(located_at_id)
        raise AssertionError(
            "Mandatory LOCATED_AT relationship was deleted."
        )
    except ConflictError:
        print("PASSED - Mandatory LOCATED_AT deletion rejected.")

    # Verify that the relationship still exists.
    driver, database = _get_database_config()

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

    print("PASSED - LOCATED_AT relationship remains intact.")

    print("\n--- Test 4: Unknown relationship UUID ---")

    unknown_id = str(uuid.uuid4())

    try:
        delete_relationship(unknown_id)
        raise AssertionError(
            "Unknown relationship UUID was accepted."
        )
    except NotFoundError:
        print("PASSED - Unknown UUID rejected.")

    print("\n--- Test 5: Node UUID instead of relationship UUID ---")

    try:
        delete_relationship(equipment["node"]["id"])
        raise AssertionError(
            "Node UUID was accepted as a relationship UUID."
        )
    except ValidationError:
        print("PASSED - Node UUID rejected.")

    print("\nALL DELETE_RELATIONSHIP TESTS COMPLETED SUCCESSFULLY.")

except Exception as exc:
    print(f"\nTEST FAILURE: {type(exc).__name__}: {exc}")
    raise

finally:
    print("\n--- Cleaning temporary nodes ---")

    for node_id in reversed(created_ids):
        try:
            delete_node(node_id)
            print(f"Cleaned: {node_id}")
        except Exception as exc:
            print(f"Cleanup warning for {node_id}: {exc}")
