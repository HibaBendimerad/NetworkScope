
import pytest

from database.operations import create_relationship
from database.exceptions import (
    ValidationError,
    ConflictError,
)


def test_create_relationship_scenarios(
    create_test_node,
    unique_mac,
    neo4j_driver,
):
    """
    Test relationship creation, validation, consistency,
    rollback behavior, and dependency cycle prevention.
    """

    # --------------------------------------------------
    # Prepare common test nodes
    # --------------------------------------------------

    site = create_test_node(
        "Site",
        {
            "name": "Relationship Test Site",
            "location": "Test",
        },
    )

    equipment = create_test_node(
        "Equipment",
        {
            "name": "Relationship Test Router",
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
            "name": "test-interface-1",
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
            "name": "test-interface-2",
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

    # --------------------------------------------------
    # Test 1: Valid CONNECTED_TO relationship
    # --------------------------------------------------

    connection = create_relationship(
        "CONNECTED_TO",
        interface2["node"]["id"],
        interface1["node"]["id"],
        {
            "bandwidth": 1000,
            "latency": 2,
            "status": "active",
            "type": "fiber",
            "cost": 10,
        },
    )

    assert connection["type"] == "CONNECTED_TO"

    # The implementation normalizes the endpoint order.
    assert connection["source_id"] < connection["target_id"]

    # --------------------------------------------------
    # Test 2: Multiple CONNECTED_TO relationships
    # --------------------------------------------------

    second_connection = create_relationship(
        "CONNECTED_TO",
        interface1["node"]["id"],
        interface2["node"]["id"],
        {
            "bandwidth": 2000,
            "latency": 3,
            "status": "active",
            "type": "ethernet",
            "cost": 20,
        },
    )

    assert second_connection["type"] == "CONNECTED_TO"
    assert second_connection["id"] != connection["id"]

    # --------------------------------------------------
    # Test 3: Invalid endpoint direction
    # --------------------------------------------------

    with pytest.raises(ValidationError):
        create_relationship(
            "LOCATED_AT",
            interface1["node"]["id"],
            site["node"]["id"],
        )

    # --------------------------------------------------
    # Test 4: Duplicate HAS_INTERFACE
    # --------------------------------------------------

    with pytest.raises(ConflictError):
        create_relationship(
            "HAS_INTERFACE",
            equipment["node"]["id"],
            interface1["node"]["id"],
        )

    # --------------------------------------------------
    # Test 5: Verify rollback after failed creation
    # --------------------------------------------------

    driver, database = neo4j_driver

    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (:Equipment)-[r:HAS_INTERFACE]->
                  (:NetworkInterface {id: $id})
            RETURN count(r) AS total
            """,
            id=interface1["node"]["id"],
        ).single()

    assert result is not None
    assert result["total"] == 1

    # --------------------------------------------------
    # Test 6: VLAN and subnet network consistency
    # --------------------------------------------------

    network_a = create_test_node(
        "Network",
        {
            "name": "Consistency Network A",
            "network_type": "LAN",
        },
    )

    network_b = create_test_node(
        "Network",
        {
            "name": "Consistency Network B",
            "network_type": "LAN",
        },
    )

    vlan = create_test_node(
        "VLAN",
        {
            "vlan_id": 3100,
            "name": "Consistency VLAN",
        },
        relationships=[
            {
                "type": "BELONGS_TO",
                "source": "new_node",
                "target": network_a["node"]["id"],
            }
        ],
    )

    subnet = create_test_node(
        "IPSubnet",
        {
            "network_address": "10.20.30.0",
            "prefix_length": 24,
        },
        relationships=[
            {
                "type": "CONTAINS",
                "source": network_b["node"]["id"],
                "target": "new_node",
            }
        ],
    )

    interface3 = create_test_node(
        "NetworkInterface",
        {
            "name": "test-interface-consistency",
            "mac_address": unique_mac(),
            "ip_address": "10.20.30.10",
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment["node"]["id"],
                "target": "new_node",
            },
            {
                "type": "ASSIGNED_TO",
                "source": "new_node",
                "target": subnet["node"]["id"],
            },
        ],
    )

    # The VLAN belongs to Network A, while the subnet belongs
    # to Network B. This relationship must be rejected.
    with pytest.raises(ValidationError):
        create_relationship(
            "BELONGS_TO",
            interface3["node"]["id"],
            vlan["node"]["id"],
        )

    # --------------------------------------------------
    # Test 7: DEPENDS_ON cycle prevention
    # --------------------------------------------------

    service_a = create_test_node(
        "Service",
        {
            "name": "Cycle Test Service A",
            "type": "HTTP",
            "criticality": "high",
            "status": "active",
        },
        relationships=[
            {
                "type": "HOSTS",
                "source": equipment["node"]["id"],
                "target": "new_node",
            }
        ],
    )

    service_b = create_test_node(
        "Service",
        {
            "name": "Cycle Test Service B",
            "type": "DATABASE",
            "criticality": "high",
            "status": "active",
        },
        relationships=[
            {
                "type": "HOSTS",
                "source": equipment["node"]["id"],
                "target": "new_node",
            }
        ],
    )

    # First dependency: Service A depends on Service B.
    first_dependency = create_relationship(
        "DEPENDS_ON",
        service_a["node"]["id"],
        service_b["node"]["id"],
        {
            "dependency_type": "mandatory",
        },
    )

    assert first_dependency["type"] == "DEPENDS_ON"

    # The reverse dependency would create a cycle.
    with pytest.raises(ValidationError):
        create_relationship(
            "DEPENDS_ON",
            service_b["node"]["id"],
            service_a["node"]["id"],
            {
                "dependency_type": "mandatory",
            },
        )
