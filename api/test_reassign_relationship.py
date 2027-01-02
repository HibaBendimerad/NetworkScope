import uuid

from app import app

from database.operations import (
    create_node,
    create_relationship,
    reassign_relationship,
    delete_node,
    _get_database_config,
)

from database.exceptions import NotFoundError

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
    initial_relationships=None,
    device_type=None,
):
    result = create_node(
        node_type,
        properties,
        device_type=device_type,
        initial_relationships=initial_relationships,
    )

    node_id = result["node"]["id"]
    created_ids.append(node_id)

    return node_id


def get_raw_relationship(relationship_id):
    driver, database = _get_database_config()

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


def get_registry_entry(relationship_id):
    driver, database = _get_database_config()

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


def run_tests():
    print("\n========== REASSIGN_RELATIONSHIP TESTS ==========\n")

    site_id = create_test_node(
        "Site",
        {
            "name": f"Reassign Test Site {uuid.uuid4().hex[:8]}",
            "location": "Test Location",
        },
    )

    equipment_a = create_test_node(
        "Equipment",
        {
            "name": "Reassign Equipment A",
            "vendor": "TestVendor",
            "model": "Model-A",
            "mac_address": unique_mac(),
            "status": "active",
        },
        initial_relationships=[
            {
                "type": "LOCATED_AT",
                "source": "new_node",
                "target": site_id,
            }
        ],
        device_type="Router",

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
        initial_relationships=[
            {
                "type": "LOCATED_AT",
                "source": "new_node",
                "target": site_id,
            }
        ],
        device_type="Router",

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
        initial_relationships=[
            {
                "type": "LOCATED_AT",
                "source": "new_node",
                "target": site_id,
            }
        ],
        device_type="Router",
    )

    interface_a = create_test_node(
        "NetworkInterface",
        {
            "name": "Interface A",
            "mac_address": unique_mac(),
            "status": "active",
        },
        initial_relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_a,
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
        initial_relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_b,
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
        initial_relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_c,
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
        initial_relationships=[
            {
                "type": "HAS_INTERFACE",
                "source": equipment_c,
                "target": "new_node",
            }
        ],
    )

    old_properties = {
        "bandwidth": 1000,
        "latency": 5,
        "status": "active",
        "type": "fiber",
        "cost": 100,
    }

    old_relationship = create_relationship(
        "CONNECTED_TO",
        interface_a,
        interface_b,
        old_properties,
    )

    old_relationship_id = old_relationship["id"]

    print("[SETUP] Test graph created.")

    # -----------------------------------------------------
    # TEST 1: Successful reassignment with inherited props
    # -----------------------------------------------------

    result = reassign_relationship(
        old_relationship_id,
        interface_c,
        interface_d,
    )

    old_id = result["deleted_relationship"]["id"]
    new_relationship = result["created_relationship"]
    new_id = new_relationship["id"]

    assert old_id == old_relationship_id
    assert new_id != old_relationship_id
    assert new_relationship["type"] == "CONNECTED_TO"
    assert new_relationship["properties"] == old_properties

    assert get_raw_relationship(old_relationship_id) is None
    assert get_raw_relationship(new_id) is not None

    registry_entry = get_registry_entry(old_relationship_id)
    assert registry_entry is not None
    assert registry_entry["entity_kind"] == "relationship"

    print("[PASS] Test 1 - Reassignment and old registry preservation.")

    # -----------------------------------------------------
    # TEST 2: Replacement properties are complete
    # -----------------------------------------------------

    replacement_properties = {
        "bandwidth": 500,
        "latency": 10,
        "status": "active",
        "type": "ethernet",
        "cost": 50,
    }

    result_2 = reassign_relationship(
        new_id,
        interface_a,
        interface_b,
        new_properties=replacement_properties,
    )

    new_id_2 = result_2["created_relationship"]["id"]

    assert new_id_2 != new_id
    assert (
        result_2["created_relationship"]["properties"]
        == replacement_properties
    )

    print("[PASS] Test 2 - Complete replacement properties.")

    # -----------------------------------------------------
    # TEST 3: Missing endpoint must fail
    # -----------------------------------------------------

    current_relationship = get_raw_relationship(new_id_2)
    assert current_relationship is not None

    missing_id = str(uuid.uuid4())

    try:
        reassign_relationship(
            new_id_2,
            missing_id,
            interface_c,
        )
        raise AssertionError(
            "Expected NotFoundError for missing endpoint."
        )

    except NotFoundError:
        pass

    after_failure = get_raw_relationship(new_id_2)

    assert after_failure is not None
    assert after_failure["source_id"] == current_relationship["source_id"]
    assert after_failure["target_id"] == current_relationship["target_id"]

    print("[PASS] Test 3 - Rollback when endpoint is missing.")

    print("\nALL REASSIGN_RELATIONSHIP TESTS PASSED.\n")


try:
    run_tests()

finally:
    print("\n[CLEANUP] Removing temporary test nodes...")

    # Nodes were created in dependency order:
    # Site -> Equipment -> NetworkInterface.
    # Reverse order ensures interfaces are deleted first.

    for node_id in reversed(created_ids):
        try:
            delete_node(node_id)
            print(f"[CLEANUP] Deleted {node_id}")

        except NotFoundError:
            print(f"[CLEANUP] Already deleted: {node_id}")

        except Exception as exc:
            print(
                f"[WARNING] Cleanup failed for {node_id}: {exc}"
            )

    print("[CLEANUP] Finished.")
