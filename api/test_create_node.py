
import uuid

from app import app

from database.operations import create_node, delete_node
from database.exceptions import ValidationError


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
    print("\n--- Preparing test data ---")

    site = create_test_node(
        "Site",
        {
            "name": "Initial Relationship Test Site",
            "location": "Test",
        },
    )

    equipment = create_test_node(
        "Equipment",
        {
            "name": "Initial Relationship Test Router",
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

    network_a = create_test_node(
        "Network",
        {
            "name": "Initial Test Network A",
            "network_type": "LAN",
        },
    )

    network_b = create_test_node(
        "Network",
        {
            "name": "Initial Test Network B",
            "network_type": "LAN",
        },
    )

    vlan = create_test_node(
        "VLAN",
        {
            "vlan_id": 3200,
            "name": "Initial Test VLAN",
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
            "network_address": "10.40.50.0",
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

    print("PASSED - Test data created.")

    print(
        "\n--- Test 1: Reject inconsistent initial relationships ---"
    )

    try:
        create_node(
            "NetworkInterface",
            {
                "name": "initial-test-interface",
                "mac_address": unique_mac(),
                "ip_address": "10.40.50.10",
                "status": "active",
            },
            initial_relationships=[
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
                {
                    "type": "BELONGS_TO",
                    "source": "new_node",
                    "target": vlan["node"]["id"],
                },
            ],
        )

        raise AssertionError(
            "Inconsistent initial relationships were accepted."
        )

    except ValidationError:
        print(
            "PASSED - Inconsistent initial relationships rejected."
        )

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
            print(
                f"Cleanup warning for {node_id}: {exc}"
            )
