
import uuid


from database.operations import (
    create_node,
    create_relationship,
    delete_node,
    get_relationship,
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


try:
    print("\n--- Creating temporary nodes ---")

    site = create_test_node(
        "Site",
        {"name": "Get Relationship Test Site", "location": "Test"},
    )

    equipment = create_test_node(
        "Equipment",
        {
            "name": "Get Relationship Test Router",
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
            "name": "get-test-interface-1",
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
            "name": "get-test-interface-2",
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
            "latency": 2,
            "status": "active",
            "type": "fiber",
            "cost": 10,
        },
    )

    relationship_id = connection["id"]

    print("PASSED - Test relationship created.")

    print("\n--- Test 1: Retrieve an existing relationship ---")

    result = get_relationship(relationship_id)

    assert result["id"] == relationship_id
    assert result["type"] == "CONNECTED_TO"
    assert result["source_id"] == connection["source_id"]
    assert result["target_id"] == connection["target_id"]
    assert result["properties"] == connection["properties"]

    print("PASSED - Existing relationship retrieved correctly.")

    print("\n--- Test 2: Retrieve a nonexistent relationship ---")

    unknown_id = str(uuid.uuid4())

    try:
        get_relationship(unknown_id)
        raise AssertionError("A nonexistent relationship was accepted.")
    except NotFoundError:
        print("PASSED - Nonexistent relationship rejected.")

    print("\n--- Test 3: Reject a node UUID ---")

    try:
        get_relationship(site["node"]["id"])
        raise AssertionError("A node UUID was accepted as a relationship.")
    except ValidationError:
        print("PASSED - Node UUID rejected.")

    print("\n--- Test 4: Reject an invalid UUID ---")

    try:
        get_relationship("invalid-uuid")
        raise AssertionError("An invalid UUID was accepted.")
    except ValidationError:
        print("PASSED - Invalid UUID rejected.")

    print("\n--- Test 5: Verify read-only behavior ---")

    first_read = get_relationship(relationship_id)
    second_read = get_relationship(relationship_id)

    assert first_read == second_read
    assert first_read["id"] == relationship_id

    print("PASSED - Repeated reads returned identical data.")

    print("\nALL GET RELATIONSHIP TESTS PASSED.")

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
