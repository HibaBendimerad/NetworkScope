
import uuid

from database.operations import (
    create_relationship,
    get_relationship,
)

from database.exceptions import (
    ValidationError,
    NotFoundError,
)


def test_get_relationship_scenarios(
    create_test_node,
    unique_mac,
):
    """
    Test relationship retrieval, UUID validation,
    and read-only behavior.
    """

    # Prepare temporary nodes.
    site = create_test_node(
        "Site",
        {
            "name": f"Get Relationship Test Site {uuid.uuid4().hex[:8]}",
            "location": "Test",
        },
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

    # Create a test relationship.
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

    # Test 1: Retrieve an existing relationship.
    result = get_relationship(relationship_id)

    assert result["id"] == relationship_id
    assert result["type"] == "CONNECTED_TO"
    assert result["source_id"] == connection["source_id"]
    assert result["target_id"] == connection["target_id"]
    assert result["properties"] == connection["properties"]

    # Test 2: Reject a nonexistent relationship.
    unknown_id = str(uuid.uuid4())

    try:
        get_relationship(unknown_id)
        assert False, "A nonexistent relationship was accepted."
    except NotFoundError:
        pass

    # Test 3: Reject a node UUID.
    try:
        get_relationship(site["node"]["id"])
        assert False, "A node UUID was accepted as a relationship."
    except ValidationError:
        pass

    # Test 4: Reject an invalid UUID.
    try:
        get_relationship("invalid-uuid")
        assert False, "An invalid UUID was accepted."
    except ValidationError:
        pass

    # Test 5: Verify read-only behavior.
    first_read = get_relationship(relationship_id)
    second_read = get_relationship(relationship_id)

    assert first_read == second_read
    assert first_read["id"] == relationship_id
