
import pytest

from database.exceptions import ValidationError


def test_create_node_with_initial_relationships(
    create_test_node,
    unique_mac,
):
    """
    Verify that nodes can be created with valid initial relationships
    and that inconsistent initial relationships are rejected.
    """

    # Create a Site.
    site = create_test_node(
        "Site",
        {
            "name": "Initial Relationship Test Site",
            "location": "Test",
        },
    )

    assert site["node"]["id"]
    assert site["node"]["labels"]

    # Create an Equipment connected to the Site.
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

    assert equipment["node"]["id"]
    assert len(equipment["created_relationships"]) == 1
    assert (
        equipment["created_relationships"][0]["type"]
        == "LOCATED_AT"
    )

    # Create two independent Networks.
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

    assert network_a["node"]["id"]
    assert network_b["node"]["id"]

    # Create a VLAN belonging to Network A.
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

    assert vlan["node"]["id"]
    assert len(vlan["created_relationships"]) == 1
    assert vlan["created_relationships"][0]["type"] == "BELONGS_TO"

    # Create an IPSubnet contained in Network B.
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

    assert subnet["node"]["id"]
    assert len(subnet["created_relationships"]) == 1
    assert subnet["created_relationships"][0]["type"] == "CONTAINS"

    # Attempt to create an interface with inconsistent relationships.
    # The interface is assigned to a subnet in Network B but belongs
    # to a VLAN in Network A.
    with pytest.raises(ValidationError):
        create_test_node(
            "NetworkInterface",
            {
                "name": "initial-test-interface",
                "mac_address": unique_mac(),
                "ip_address": "10.40.50.10",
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
                {
                    "type": "BELONGS_TO",
                    "source": "new_node",
                    "target": vlan["node"]["id"],
                },
            ],
        )
