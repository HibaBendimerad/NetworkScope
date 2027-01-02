
import uuid

import pytest

from database.operations import (
    create_relationship,
    update_relationship,
    get_node,
)
from database.exceptions import (
    ValidationError,
    NotFoundError,
)


def get_relationship_properties(driver, database, relationship_id):
    """
    Retrieve relationship properties directly from Neo4j.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH ()-[r:CONNECTED_TO]->()
            WHERE r.id = $id
            RETURN properties(r) AS properties
            """,
            id=relationship_id,
        ).single()

    return None if result is None else result["properties"]


def test_update_relationship_scenarios(
    create_test_node,
    unique_mac,
    neo4j_driver,
):
    """
    Test partial updates, multiple property updates,
    validation errors, and database integrity.
    """

    driver, database = neo4j_driver

    # Prepare temporary graph data.
    site = create_test_node(
        "Site",
        {
            "name": f"Update Test Site {uuid.uuid4().hex[:8]}",
            "location": "Test",
        },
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

    interface1_id = interface1["node"]["id"]
    interface2_id = interface2["node"]["id"]

    # Create the relationship to test.
    connection = create_relationship(
        "CONNECTED_TO",
        interface1_id,
        interface2_id,
        {
            "bandwidth": 1000,
            "latency": 5,
            "status": "active",
            "type": "fiber",
            "cost": 10,
        },
    )

    relationship_id = connection["id"]

    # Test 1: Partial update.
    updated = update_relationship(
        relationship_id,
        {"latency": 8},
    )

    assert updated["id"] == relationship_id
    assert updated["type"] == "CONNECTED_TO"
    assert updated["properties"]["latency"] == 8

    # Test 2: Preserve other properties.
    assert updated["properties"]["bandwidth"] == 1000
    assert updated["properties"]["status"] == "active"
    assert updated["properties"]["type"] == "fiber"
    assert updated["properties"]["cost"] == 10

    # Test 3: Update multiple properties.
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

    # Save the valid state before testing invalid updates.
    expected_properties = updated["properties"].copy()

    # Test 4: Reject an invalid property value.
    with pytest.raises(ValidationError):
        update_relationship(
            relationship_id,
            {"bandwidth": -100},
        )

    # Test 5: Reject an unknown property.
    with pytest.raises(ValidationError):
        update_relationship(
            relationship_id,
            {"unknown_property": "value"},
        )

    # Test 6: Reject an empty update.
    with pytest.raises(ValidationError):
        update_relationship(relationship_id, {})

    # Test 7: Reject an unknown relationship UUID.
    with pytest.raises(NotFoundError):
        update_relationship(
            str(uuid.uuid4()),
            {"latency": 10},
        )

    # Test 8: Reject a node UUID instead of a relationship UUID.
    with pytest.raises(ValidationError):
        update_relationship(
            interface1_id,
            {"latency": 10},
        )

    # Final verification: invalid updates must not modify the relationship.
    final_node = get_node(interface1_id)

    assert final_node["id"] == interface1_id

    final_properties = get_relationship_properties(
        driver,
        database,
        relationship_id,
    )

    assert final_properties is not None

    for property_name, expected_value in expected_properties.items():
        assert final_properties[property_name] == expected_value
