
import uuid

from database.operations import (
    create_node,
    create_relationship,
    update_relationship,
    delete_node,
    get_node,
)
from database.exceptions import (
    ValidationError,
    NotFoundError,
)
from app import app

app.app_context().push()

created_ids = []


def unique_mac():
    value = uuid.uuid4().int
    return ":".join(
        f"{(value >> shift) & 0xff:02X}"
        for shift in (40, 32, 24, 16, 8, 0)
    )


def create_test_node(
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
    created_ids.append(node_id)
    return result


try:
    print("\n--- Creating temporary nodes ---")

    site = create_test_node(
        "Site",
        {"name": "Update Test Site", "location": "Test"},
    )

    equipment = create_test_node(
        "Equipment",
        {
            "name": "Update Test Router",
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
            "name": "update-interface-1",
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
            "name": "update-interface-2",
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

    print("\n--- Creating test relationship ---")

    connection = create_relationship(
        "CONNECTED_TO",
        interface1["node"]["id"],
        interface2["node"]["id"],
        {
            "bandwidth": 1000,
            "latency": 5,
            "status": "active",
            "type": "fiber",
            "cost": 10,
        },
    )

    relationship_id = connection["id"]

    print("PASSED - CONNECTED_TO created.")

    print("\n--- Test 1: Partial update ---")

    updated = update_relationship(
        relationship_id,
        {"latency": 8},
    )

    assert updated["id"] == relationship_id
    assert updated["type"] == "CONNECTED_TO"
    assert updated["properties"]["latency"] == 8

    print("PASSED - Latency updated.")

    print("\n--- Test 2: Preserve other properties ---")

    assert updated["properties"]["bandwidth"] == 1000
    assert updated["properties"]["status"] == "active"
    assert updated["properties"]["type"] == "fiber"
    assert updated["properties"]["cost"] == 10

    print("PASSED - Unmodified properties preserved.")

    print("\n--- Test 3: Multiple properties update ---")

    updated = update_relationship(
        relationship_id,
        {
            "bandwidth": 2000,
            "status": "maintenance",
            "type": "ethernet",
            "cost": 20,
        },
    )

    assert updated["properties"]["bandwidth"] == 2000
    assert updated["properties"]["status"] == "maintenance"
    assert updated["properties"]["type"] == "ethernet"
    assert updated["properties"]["cost"] == 20
    assert updated["properties"]["latency"] == 8

    print("PASSED - Multiple properties updated correctly.")

    print("\n--- Test 4: Invalid property value ---")

    try:
        update_relationship(
            relationship_id,
            {"bandwidth": -100},
        )
        raise AssertionError("Invalid bandwidth was accepted.")
    except ValidationError:
        print("PASSED - Invalid bandwidth rejected.")

    print("\n--- Test 5: Unknown property ---")

    try:
        update_relationship(
            relationship_id,
            {"unknown_property": "value"},
        )
        raise AssertionError("Unknown property was accepted.")
    except ValidationError:
        print("PASSED - Unknown property rejected.")

    print("\n--- Test 6: Empty update ---")

    try:
        update_relationship(relationship_id, {})
        raise AssertionError("Empty update was accepted.")
    except ValidationError:
        print("PASSED - Empty update rejected.")

    print("\n--- Test 7: Unknown relationship UUID ---")

    try:
        update_relationship(str(uuid.uuid4()), {"latency": 10})
        raise AssertionError("Unknown UUID was accepted.")
    except NotFoundError:
        print("PASSED - Unknown relationship UUID rejected.")

    print("\n--- Test 8: Node UUID instead of relationship UUID ---")

    try:
        update_relationship(
            interface1["node"]["id"],
            {"latency": 10},
        )
        raise AssertionError("Node UUID was accepted as a relationship.")
    except ValidationError:
        print("PASSED - Node UUID rejected.")

    print("\n--- Final verification: Database values unchanged after failures ---")

    final_result = get_node(interface1["node"]["id"])

    assert final_result["id"] == interface1["node"]["id"]

    from database.operations import _get_database_config

    driver, database = _get_database_config()

    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH ()-[r:CONNECTED_TO]->()
            WHERE r.id = $id
            RETURN properties(r) AS properties
            """,
            id=relationship_id,
        ).single()

    assert result is not None
    assert result["properties"]["latency"] == 8
    assert result["properties"]["bandwidth"] == 2000
    assert result["properties"]["status"] == "maintenance"

    print("PASSED - Failed updates did not modify the relationship.")

    print("\nALL UPDATE_RELATIONSHIP TESTS COMPLETED SUCCESSFULLY.")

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
