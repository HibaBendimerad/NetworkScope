
import uuid

from database.operations import (
    create_node,
    create_relationship,
    delete_node,
    get_node,
)
from database.exceptions import (
    ValidationError,
    ConflictError,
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
        {"name": "Relationship Test Site", "location": "Test"},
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

    print("PASSED - Temporary nodes created.")

    print("\n--- Test 1: Valid CONNECTED_TO ---")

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
    assert connection["source_id"] < connection["target_id"]

    print("PASSED - CONNECTED_TO created and UUID direction normalized.")

    print("\n--- Test 2: Duplicate CONNECTED_TO ---")

    # CONNECTED_TO allows multiple relationships between the same pair
    # according to the current implementation, so this must succeed.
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

    print("PASSED - Multiple CONNECTED_TO links are accepted.")

    print("\n--- Test 3: Invalid endpoint direction ---")

    try:
        create_relationship(
            "LOCATED_AT",
            interface1["node"]["id"],
            site["node"]["id"],
        )
        raise AssertionError("Invalid relationship was accepted.")
    except ValidationError:
        print("PASSED - Invalid endpoint direction rejected.")

    print("\n--- Test 4: Duplicate HAS_INTERFACE ---")

    try:
        create_relationship(
            "HAS_INTERFACE",
            equipment["node"]["id"],
            interface1["node"]["id"],
        )
        raise AssertionError("Duplicate relationship was accepted.")
    except ConflictError:
        print("PASSED - Duplicate HAS_INTERFACE rejected.")

    print("\n--- Test 5: Rollback verification ---")

    # The invalid relation must not have been created.
    # The interface must still have exactly one HAS_INTERFACE relation.
    from database.operations import _get_database_config

    driver, database = _get_database_config()

    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (:Equipment)-[r:HAS_INTERFACE]->
                  (:NetworkInterface {id: $id})
            RETURN count(r) AS total
            """,
            id=interface1["node"]["id"],
        ).single()

    assert result["total"] == 1

    print("PASSED - Failed creation did not modify the graph.")

    print("\n--- Test 6: VLAN and subnet network consistency ---")

    network_a = create_test_node(
        "Network",
        {"name": "Consistency Network A", "network_type": "LAN"},
    )

    network_b = create_test_node(
        "Network",
        {"name": "Consistency Network B", "network_type": "LAN"},
    )

    vlan = create_test_node(
        "VLAN",
        {"vlan_id": 3100, "name": "Consistency VLAN"},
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

    # The VLAN belongs to Network A, but the subnet belongs to Network B.
    try:
        create_relationship(
            "BELONGS_TO",
            interface3["node"]["id"],
            vlan["node"]["id"],
        )
        raise AssertionError(
            "Inconsistent VLAN and subnet networks were accepted."
        )
    except ValidationError:
        print("PASSED - Inconsistent VLAN/subnet networks rejected.")

    print("\n--- Test 7: DEPENDS_ON cycle prevention ---")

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

    # First dependency: A depends on B.
    create_relationship(
        "DEPENDS_ON",
        service_a["node"]["id"],
        service_b["node"]["id"],
        {"dependency_type": "mandatory"},
    )

    print("PASSED - First DEPENDS_ON relationship created.")

    # Reverse dependency would create a cycle.
    try:
        create_relationship(
            "DEPENDS_ON",
            service_b["node"]["id"],
            service_a["node"]["id"],
            {"dependency_type": "mandatory"},
        )
        raise AssertionError("DEPENDS_ON cycle was accepted.")
    except ValidationError:
        print("PASSED - DEPENDS_ON cycle rejected.")

    print("\nALL TESTS COMPLETED SUCCESSFULLY.")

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
