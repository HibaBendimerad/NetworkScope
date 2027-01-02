
import uuid

import pytest

from database.operations import (
    create_relationship,
    update_node,
    delete_node,
    _get_database_config,
)

from database.exceptions import ConflictError


def verify_registry(driver, database, node_id, entity_kind):
    """
    Verify that the permanent registry entry still exists.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (r:RelationshipRegistry {id: $id})
            RETURN r.entity_kind AS entity_kind
            """,
            id=node_id,
        ).single()

    assert result is not None, "Registry entry was deleted."
    assert result["entity_kind"] == entity_kind


def verify_node_deleted(driver, database, node_id):
    """
    Verify that the actual graph node no longer exists.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (n:Entity {id: $id})
            RETURN count(n) AS total
            """,
            id=node_id,
        ).single()

    assert result["total"] == 0


def node_still_exists(driver, database, node_id):
    """
    Check whether a graph node still exists.
    """
    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (n:Entity {id: $id})
            RETURN count(n) AS total
            """,
            id=node_id,
        ).single()

    return result["total"] > 0


def test_delete_node_scenarios(
    create_test_node,
    unique_mac,
    neo4j_driver,
    created_node_ids,
):
    """
    Test node deletion restrictions, successful deletions,
    and preservation of registry entries.
    """

    driver, database = neo4j_driver

    # Keep track of nodes by type for dependency-aware cleanup.
    created = {
        "Site": [],
        "Network": [],
        "IPSubnet": [],
        "Equipment": [],
        "NetworkInterface": [],
        "Service": [],
        "Application": [],
    }

    def create(node_type, properties, device_type=None, relationships=None):
        result = create_test_node(
            node_type,
            properties,
            device_type=device_type,
            relationships=relationships,
        )

        created[node_type].append(result["node"]["id"])

        return result

    def delete_and_untrack(node_id):
        """
        Delete a node and remove it from automatic fixture cleanup.
        """
        result = delete_node(node_id)

        assert result["deleted"] is True

        if node_id in created_node_ids:
            created_node_ids.remove(node_id)

        return result

    try:
        # --------------------------------------------------
        # Prepare temporary graph data
        # --------------------------------------------------

        site = create(
            "Site",
            {
                "name": f"Delete Node Test Site {uuid.uuid4().hex[:8]}",
                "location": "Test",
            },
        )

        network = create(
            "Network",
            {
                "name": f"Delete Node Test Network {uuid.uuid4().hex[:8]}",
                "network_type": "LAN",
            },
        )

        subnet = create(
            "IPSubnet",
            {
                "network_address": "10.251.10.0",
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

        equipment1 = create(
            "Equipment",
            {
                "name": "Delete Node Router 1",
                "vendor": "TestVendor",
                "model": "TestModel",
                "mac_address": unique_mac(),
                "management_ip": "10.251.10.10",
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

        interface1 = create(
            "NetworkInterface",
            {
                "name": "delete-node-management-interface",
                "mac_address": unique_mac(),
                "ip_address": "10.251.10.10",
                "status": "active",
            },
            relationships=[
                {
                    "type": "HAS_INTERFACE",
                    "source": equipment1["node"]["id"],
                    "target": "new_node",
                },
                {
                    "type": "ASSIGNED_TO",
                    "source": "new_node",
                    "target": subnet["node"]["id"],
                },
            ],
        )

        interface2 = create(
            "NetworkInterface",
            {
                "name": "delete-node-secondary-interface",
                "mac_address": unique_mac(),
                "status": "active",
            },
            relationships=[
                {
                    "type": "HAS_INTERFACE",
                    "source": equipment1["node"]["id"],
                    "target": "new_node",
                }
            ],
        )

        service = create(
            "Service",
            {
                "name": "Delete Node Test Service",
                "type": "HTTP",
                "criticality": "high",
                "status": "active",
            },
            relationships=[
                {
                    "type": "HOSTS",
                    "source": equipment1["node"]["id"],
                    "target": "new_node",
                }
            ],
        )

        equipment1_id = equipment1["node"]["id"]
        interface1_id = interface1["node"]["id"]
        interface2_id = interface2["node"]["id"]
        service_id = service["node"]["id"]
        subnet_id = subnet["node"]["id"]
        network_id = network["node"]["id"]
        site_id = site["node"]["id"]

        # --------------------------------------------------
        # Test 1: Protect Site while Equipment exists
        # --------------------------------------------------

        with pytest.raises(ConflictError):
            delete_node(site_id)

        # --------------------------------------------------
        # Test 2: Protect Network while IPSubnet exists
        # --------------------------------------------------

        with pytest.raises(ConflictError):
            delete_node(network_id)

        # --------------------------------------------------
        # Test 3: Protect IPSubnet while an IP is assigned
        # --------------------------------------------------

        with pytest.raises(ConflictError):
            delete_node(subnet_id)

        # --------------------------------------------------
        # Test 4: Protect Equipment while interfaces exist
        # --------------------------------------------------

        with pytest.raises(ConflictError):
            delete_node(equipment1_id)

        # --------------------------------------------------
        # Test 5: Protect the management interface
        # --------------------------------------------------

        with pytest.raises(ConflictError):
            delete_node(interface1_id)

        # --------------------------------------------------
        # Test 6: Delete a secondary interface
        # --------------------------------------------------

        result = delete_and_untrack(interface2_id)

        assert result["deleted"] is True

        verify_node_deleted(driver, database, interface2_id)
        verify_registry(driver, database, interface2_id, "node")

        # --------------------------------------------------
        # Test 7: Protect the last Service host
        # --------------------------------------------------

        # Clear the management IP before deleting its interface.
        update_node(
            equipment1_id,
            {"management_ip": None},
        )

        delete_and_untrack(interface1_id)

        verify_node_deleted(driver, database, interface1_id)
        verify_registry(driver, database, interface1_id, "node")

        with pytest.raises(ConflictError):
            delete_node(equipment1_id)

        # --------------------------------------------------
        # Test 8: Allow Equipment deletion when another host exists
        # --------------------------------------------------

        equipment2 = create(
            "Equipment",
            {
                "name": "Delete Node Router 2",
                "vendor": "TestVendor",
                "model": "TestModel",
                "mac_address": unique_mac(),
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

        equipment2_id = equipment2["node"]["id"]

        create_relationship(
            "HOSTS",
            equipment2_id,
            service_id,
        )

        delete_and_untrack(equipment1_id)

        verify_node_deleted(driver, database, equipment1_id)
        verify_registry(driver, database, equipment1_id, "node")

        # --------------------------------------------------
        # Test 9: Delete Service and preserve its registry
        # --------------------------------------------------

        delete_and_untrack(service_id)

        verify_node_deleted(driver, database, service_id)
        verify_registry(driver, database, service_id, "node")

        # --------------------------------------------------
        # Test 10: Delete remaining standalone Equipment
        # --------------------------------------------------

        delete_and_untrack(equipment2_id)

        verify_node_deleted(driver, database, equipment2_id)
        verify_registry(driver, database, equipment2_id, "node")

        # --------------------------------------------------
        # Test 11: Delete IPSubnet and Network
        # --------------------------------------------------

        delete_and_untrack(subnet_id)
        verify_registry(driver, database, subnet_id, "node")

        delete_and_untrack(network_id)
        verify_registry(driver, database, network_id, "node")

        # --------------------------------------------------
        # Test 12: Delete Site
        # --------------------------------------------------

        delete_and_untrack(site_id)

        verify_node_deleted(driver, database, site_id)
        verify_registry(driver, database, site_id, "node")

    finally:
        # --------------------------------------------------
        # Dependency-aware cleanup
        # --------------------------------------------------

        cleanup_errors = []

        # First clear management IPs for remaining Equipment.
        for equipment_id in reversed(created["Equipment"]):
            try:
                if node_still_exists(driver, database, equipment_id):
                    update_node(
                        equipment_id,
                        {"management_ip": None},
                    )
            except Exception as exc:
                cleanup_errors.append(
                    f"Management IP cleanup failed for "
                    f"{equipment_id}: {type(exc).__name__}: {exc}"
                )

        # Delete Services before their Equipment hosts.
        cleanup_order = (
            "Service",
            "NetworkInterface",
            "Equipment",
            "Application",
            "IPSubnet",
            "Network",
            "Site",
        )

        for node_type in cleanup_order:
            for node_id in reversed(created[node_type]):
                try:
                    if node_still_exists(driver, database, node_id):
                        delete_node(node_id)

                    # Remove successfully handled nodes from
                    # the shared fixture to avoid duplicate cleanup.
                    if node_id in created_node_ids:
                        created_node_ids.remove(node_id)

                except Exception as exc:
                    cleanup_errors.append(
                        f"{node_type} cleanup failed for "
                        f"{node_id}: {type(exc).__name__}: {exc}"
                    )

        if cleanup_errors:
            pytest.fail(
                "Temporary graph cleanup failed:\n"
                + "\n".join(cleanup_errors)
            )
