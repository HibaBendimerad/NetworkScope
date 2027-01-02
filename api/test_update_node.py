
import uuid

from app import app
from database.operations import (
    create_node,
    update_node,
    delete_node,
    _get_database_config,
)
from database.exceptions import ValidationError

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


def get_property(node_id, property_name):
    driver, database = _get_database_config()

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


try:
    print("\n--- Creating temporary graph data ---")

    site = create_test_node(
        "Site",
        {
            "name": "Update Test Site",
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

    equipment_id = equipment["node"]["id"]
    interface1_id = interface1["node"]["id"]
    interface2_id = interface2["node"]["id"]

    print("PASSED - Temporary graph data created.")

    print("\n--- Test 1: Partial update ---")

    update_node(
        interface2_id,
        {"name": "updated-secondary-interface"},
    )

    assert get_property(interface2_id, "name") == (
        "updated-secondary-interface"
    )
    assert get_property(interface2_id, "ip_address") == "10.250.10.11"

    print("PASSED - Partial update preserves omitted properties.")

    print("\n--- Test 2: Update a secondary interface IP ---")

    update_node(
        interface2_id,
        {"ip_address": "10.250.10.12"},
    )

    assert get_property(interface2_id, "ip_address") == "10.250.10.12"

    print("PASSED - Secondary interface IP updated.")

    print("\n--- Test 3: Protect the management interface IP ---")

    try:
        update_node(
            interface1_id,
            {"ip_address": "10.250.10.13"},
        )
        raise AssertionError(
            "The management interface IP was changed without updating management_ip."
        )
    except ValidationError:
        print("PASSED - Inconsistent management interface IP rejected.")

    assert get_property(interface1_id, "ip_address") == "10.250.10.10"

    print("PASSED - Original management interface IP preserved.")

    print("\n--- Test 4: Change Equipment management_ip ---")

    update_node(
        equipment_id,
        {"management_ip": "10.250.10.12"},
    )

    assert get_property(equipment_id, "management_ip") == "10.250.10.12"

    print("PASSED - management_ip changed to an existing interface IP.")

    print("\n--- Test 5: Protect the new management interface IP ---")

    try:
        update_node(
            interface2_id,
            {"ip_address": "10.250.10.14"},
        )
        raise AssertionError(
            "The new management interface IP was changed inconsistently."
        )
    except ValidationError:
        print("PASSED - New management interface IP protected.")

    assert get_property(interface2_id, "ip_address") == "10.250.10.12"

    print("\n--- Test 6: Reject removal of a required property ---")

    try:
        update_node(
            equipment_id,
            {"name": None},
        )
        raise AssertionError(
            "A required property was removed."
        )
    except ValidationError:
        print("PASSED - Required property removal rejected.")

    assert get_property(equipment_id, "name") == "Update Test Router"

    print("\n--- Test 7: Reject an unknown property ---")

    try:
        update_node(
            equipment_id,
            {"unknown_property": "invalid"},
        )
        raise AssertionError(
            "An unknown property was accepted."
        )
    except ValidationError:
        print("PASSED - Unknown property rejected.")

    print("\nALL UPDATE_NODE TESTS COMPLETED SUCCESSFULLY.")

except Exception as exc:
    print(f"\nTEST FAILURE: {type(exc).__name__}: {exc}")
    raise

finally:
    print("\n--- Cleaning temporary nodes ---")

    # Remove the management IP before deleting its interfaces.
    if created_ids:
        try:
            update_node(
                equipment["node"]["id"],
                {"management_ip": None},
            )
        except Exception as exc:
            print(f"Cleanup warning while clearing management_ip: {exc}")

    for node_id in reversed(created_ids):
        try:
            delete_node(node_id)
            print(f"Cleaned: {node_id}")
        except Exception as exc:
            print(f"Cleanup warning for {node_id}: {exc}")
