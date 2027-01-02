
import uuid

from database.operations import (
    update_node,
)

from database.exceptions import ValidationError


def get_property(driver, database, node_id, property_name):
    """
    Retrieve a node property directly from Neo4j.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (n:Entity {id: $id})
            RETURN n[$property_name] AS value
            """,
            id=node_id,
            property_name=property_name,
        ).single()

    assert result is not None
    return result["value"]


def test_update_node_scenarios(
    create_test_node,
    unique_mac,
    neo4j_driver,
):
    """
    Test partial updates, management IP consistency,
    required properties, and unknown property validation.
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

    network = create_test_node(
        "Network",
        {
            "name": "Update Test Network",
            "network_type": "LAN",
        },
    )

    subnet = create_test_node(
        "IPSubnet",
        {
            "network_address": "10.250.10.0",
            "prefix_length": 24,
        },
        relationships=[
            {
                "type": "CONTAINS",
                "source": network["node"]["id"],
                "target": "new_node",
            }
        ],
    )

    equipment = create_test_node(
        "Equipment",
        {
            "name": "Update Test Router",
            "vendor": "TestVendor",
            "model": "TestModel",
            "mac_address": unique_mac(),
            "management_ip": "10.250.10.10",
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

    equipment_id = equipment["node"]["id"]

    interface1 = create_test_node(
        "NetworkInterface",
        {
            "name": "management-interface",
            "mac_address": unique_mac(),
            "ip_address": "10.250.10.10",
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_id,
                "target": "new_node",
            },
            {
                "type": "ASSIGNED_TO",
                "source": "new_node",
                "target": subnet["node"]["id"],
            },
        ],
    )

    interface2 = create_test_node(
        "NetworkInterface",
        {
            "name": "secondary-interface",
            "mac_address": unique_mac(),
            "ip_address": "10.250.10.11",
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_id,
                "target": "new_node",
            },
            {
                "type": "ASSIGNED_TO",
                "source": "new_node",
                "target": subnet["node"]["id"],
            },
        ],
    )

    interface1_id = interface1["node"]["id"]
    interface2_id = interface2["node"]["id"]

    # Test 1: Partial update.
    update_node(
        interface2_id,
        {"name": "updated-secondary-interface"},
    )

    assert get_property(
        driver, database, interface2_id, "name"
    ) == "updated-secondary-interface"

    assert get_property(
        driver, database, interface2_id, "ip_address"
    ) == "10.250.10.11"

    # Test 2: Update a secondary interface IP.
    update_node(
        interface2_id,
        {"ip_address": "10.250.10.12"},
    )

    assert get_property(
        driver, database, interface2_id, "ip_address"
    ) == "10.250.10.12"

    # Test 3: Protect the management interface IP.
    try:
        update_node(
            interface1_id,
            {"ip_address": "10.250.10.13"},
        )
        assert False, (
            "The management interface IP was changed "
            "without updating management_ip."
        )
    except ValidationError:
        pass

    assert get_property(
        driver, database, interface1_id, "ip_address"
    ) == "10.250.10.10"

    # Test 4: Change Equipment management_ip.
    update_node(
        equipment_id,
        {"management_ip": "10.250.10.12"},
    )

    assert get_property(
        driver, database, equipment_id, "management_ip"
    ) == "10.250.10.12"

    # Test 5: Protect the new management interface IP.
    try:
        update_node(
            interface2_id,
            {"ip_address": "10.250.10.14"},
        )
        assert False, (
            "The new management interface IP was changed inconsistently."
        )
    except ValidationError:
        pass

    assert get_property(
        driver, database, interface2_id, "ip_address"
    ) == "10.250.10.12"

    # Test 6: Reject removal of a required property.
    try:
        update_node(
            equipment_id,
            {"name": None},
        )
        assert False, "A required property was removed."
    except ValidationError:
        pass

    assert get_property(
        driver, database, equipment_id, "name"
    ) == "Update Test Router"

    # Test 7: Reject an unknown property.
    try:
        update_node(
            equipment_id,
            {"unknown_property": "invalid"},
        )
        assert False, "An unknown property was accepted."
    except ValidationError:
        pass

    # Prepare safe cleanup: release the management IP.
    update_node(
        equipment_id,
        {"management_ip": None},
    )
