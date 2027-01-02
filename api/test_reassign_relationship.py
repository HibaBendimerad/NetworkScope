
import uuid

import pytest

from database.operations import (
    create_relationship,
    reassign_relationship,
)

from database.exceptions import NotFoundError


def get_raw_relationship(driver, database, relationship_id):
    """
    Retrieve a relationship directly from Neo4j.

    This helper is used to verify the actual graph state.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (a)-[r]->(b)
            WHERE r.id = $id
            RETURN
                r.id AS id,
                type(r) AS type,
                a.id AS source_id,
                b.id AS target_id,
                properties(r) AS properties
            """,
            id=relationship_id,
        ).single()

        return dict(result) if result else None


def get_registry_entry(driver, database, relationship_id):
    """
    Retrieve the permanent relationship registry entry.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (registry:RelationshipRegistry {id: $id})
            RETURN
                registry.id AS id,
                registry.entity_kind AS entity_kind
            """,
            id=relationship_id,
        ).single()

        return dict(result) if result else None


def test_reassign_relationship_scenarios(
    create_test_node,
    unique_mac,
    neo4j_driver,
):
    """
    Test successful relationship reassignment, property inheritance,
    complete property replacement, registry preservation, and rollback.
    """

    driver, database = neo4j_driver

    # --------------------------------------------------
    # Prepare test graph
    # --------------------------------------------------

    site = create_test_node(
        "Site",
        {
            "name": f"Reassign Test Site {uuid.uuid4().hex[:8]}",
            "location": "Test Location",
        },
    )

    site_id = site["node"]["id"]

    equipment_a = create_test_node(
        "Equipment",
        {
            "name": "Reassign Equipment A",
            "vendor": "TestVendor",
            "model": "Model-A",
            "mac_address": unique_mac(),
            "status": "active",
        },
        device_type="Router",
        relationships=[
            {
                "type": "LOCATED_AT",
                "source": "new_node",
                "target": site_id,
            }
        ],
    )

    equipment_b = create_test_node(
        "Equipment",
        {
            "name": "Reassign Equipment B",
            "vendor": "TestVendor",
            "model": "Model-B",
            "mac_address": unique_mac(),
            "status": "active",
        },
        device_type="Router",
        relationships=[
            {
                "type": "LOCATED_AT",
                "source": "new_node",
                "target": site_id,
            }
        ],
    )

    equipment_c = create_test_node(
        "Equipment",
        {
            "name": "Reassign Equipment C",
            "vendor": "TestVendor",
            "model": "Model-C",
            "mac_address": unique_mac(),
            "status": "active",
        },
        device_type="Router",
        relationships=[
            {
                "type": "LOCATED_AT",
                "source": "new_node",
                "target": site_id,
            }
        ],
    )

    equipment_a_id = equipment_a["node"]["id"]
    equipment_b_id = equipment_b["node"]["id"]
    equipment_c_id = equipment_c["node"]["id"]

    interface_a = create_test_node(
        "NetworkInterface",
        {
            "name": "Interface A",
            "mac_address": unique_mac(),
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_a_id,
                "target": "new_node",
            }
        ],
    )

    interface_b = create_test_node(
        "NetworkInterface",
        {
            "name": "Interface B",
            "mac_address": unique_mac(),
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_b_id,
                "target": "new_node",
            }
        ],
    )

    interface_c = create_test_node(
        "NetworkInterface",
        {
            "name": "Interface C",
            "mac_address": unique_mac(),
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_c_id,
                "target": "new_node",
            }
        ],
    )

    interface_d = create_test_node(
        "NetworkInterface",
        {
            "name": "Interface D",
            "mac_address": unique_mac(),
            "status": "active",
        },
        relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_c_id,
                "target": "new_node",
            }
        ],
    )

    # --------------------------------------------------
    # Create original relationship
    # --------------------------------------------------

    old_properties = {
        "bandwidth": 1000,
        "latency": 5,
        "status": "active",
        "type": "fiber",
        "cost": 100,
    }

    old_relationship = create_relationship(
        "CONNECTED_TO",
        interface_a["node"]["id"],
        interface_b["node"]["id"],
        old_properties,
    )

    old_relationship_id = old_relationship["id"]

    # --------------------------------------------------
    # Test 1: Successful reassignment with inherited props
    # --------------------------------------------------

    result = reassign_relationship(
        old_relationship_id,
        interface_c["node"]["id"],
        interface_d["node"]["id"],
    )

    deleted_relationship = result["deleted_relationship"]
    new_relationship = result["created_relationship"]

    new_id = new_relationship["id"]

    assert deleted_relationship["id"] == old_relationship_id
    assert new_id != old_relationship_id
    assert new_relationship["type"] == "CONNECTED_TO"
    assert new_relationship["properties"] == old_properties

    # Verify the original graph relationship was removed.
    assert (
        get_raw_relationship(
            driver,
            database,
            old_relationship_id,
        )
        is None
    )

    # Verify the replacement exists.
    assert (
        get_raw_relationship(
            driver,
            database,
            new_id,
        )
        is not None
    )

    # The old registry entry must remain permanently available.
    registry_entry = get_registry_entry(
        driver,
        database,
        old_relationship_id,
    )

    assert registry_entry is not None
    assert registry_entry["entity_kind"] == "relationship"

    # --------------------------------------------------
    # Test 2: Complete replacement properties
    # --------------------------------------------------

    replacement_properties = {
        "bandwidth": 500,
        "latency": 10,
        "status": "active",
        "type": "ethernet",
        "cost": 50,
    }

    result_2 = reassign_relationship(
        new_id,
        interface_a["node"]["id"],
        interface_b["node"]["id"],
        new_properties=replacement_properties,
    )

    new_relationship_2 = result_2["created_relationship"]
    new_id_2 = new_relationship_2["id"]

    assert new_id_2 != new_id
    assert new_relationship_2["type"] == "CONNECTED_TO"
    assert new_relationship_2["properties"] == replacement_properties

    # --------------------------------------------------
    # Test 3: Missing endpoint and transaction rollback
    # --------------------------------------------------

    current_relationship = get_raw_relationship(
        driver,
        database,
        new_id_2,
    )

    assert current_relationship is not None

    missing_id = str(uuid.uuid4())

    with pytest.raises(NotFoundError):
        reassign_relationship(
            new_id_2,
            missing_id,
            interface_c["node"]["id"],
        )

    # The original relationship must remain unchanged.
    after_failure = get_raw_relationship(
        driver,
        database,
        new_id_2,
    )

    assert after_failure is not None
    assert after_failure["id"] == current_relationship["id"]
    assert after_failure["type"] == current_relationship["type"]
    assert after_failure["source_id"] == current_relationship["source_id"]
    assert after_failure["target_id"] == current_relationship["target_id"]
    assert after_failure["properties"] == current_relationship["properties"]
