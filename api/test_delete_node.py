
import uuid

from app import app
from database.operations import (
    create_node,
    create_relationship,
    update_node,
    delete_node,
    _get_database_config,
)
from database.exceptions import ConflictError

app.app_context().push()

created = {
    "Site": [],
    "Network": [],
    "IPSubnet": [],
    "Equipment": [],
    "NetworkInterface": [],
    "Service": [],
    "Application": [],
}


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
    created[node_type].append(node_id)
    return result


def verify_registry(node_id, entity_kind):
    driver, database = _get_database_config()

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


def verify_node_deleted(node_id):
    driver, database = _get_database_config()

    with driver.session(database=database) as session:
        result = session.run(
            """
            MATCH (n:Entity {id: $id})
            RETURN count(n) AS total
            """,
            id=node_id,
        ).single()

    assert result["total"] == 0


try:
    print("\n--- Creating temporary graph data ---")

    site = create_test_node(
        "Site",
        {
            "name": "Delete Node Test Site",
            "location": "Test",
        },
    )

    network = create_test_node(
        "Network",
        {
            "name": "Delete Node Test Network",
            "network_type": "LAN",
        },
    )

    subnet = create_test_node(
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

    equipment1 = create_test_node(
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

    interface1 = create_test_node(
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

    interface2 = create_test_node(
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

    service = create_test_node(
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

    print("PASSED - Temporary graph data created.")

    print("\n--- Test 1: Refuse Site deletion while Equipment exists ---")

    try:
        delete_node(site_id)
        raise AssertionError("Site with Equipment was deleted.")
    except ConflictError:
        print("PASSED - Site deletion rejected.")

    print("\n--- Test 2: Refuse Network deletion while IPSubnet exists ---")

    try:
        delete_node(network_id)
        raise AssertionError("Network with IPSubnet was deleted.")
    except ConflictError:
        print("PASSED - Network deletion rejected.")

    print("\n--- Test 3: Refuse IPSubnet deletion while assigned IP exists ---")

    try:
        delete_node(subnet_id)
        raise AssertionError("IPSubnet with an assigned IP was deleted.")
    except ConflictError:
        print("PASSED - IPSubnet deletion rejected.")

    print("\n--- Test 4: Refuse Equipment deletion with interfaces ---")

    try:
        delete_node(equipment1_id)
        raise AssertionError("Equipment with interfaces was deleted.")
    except ConflictError:
        print("PASSED - Equipment deletion rejected.")

    print("\n--- Test 5: Protect the management interface ---")

    try:
        delete_node(interface1_id)
        raise AssertionError("Management interface was deleted.")
    except ConflictError:
        print("PASSED - Management interface deletion rejected.")

    print("\n--- Test 6: Delete a secondary interface ---")

    result = delete_node(interface2_id)

    assert result["deleted"] is True
    verify_node_deleted(interface2_id)
    verify_registry(interface2_id, "node")

    print("PASSED - Secondary interface deleted and registry preserved.")

    print("\n--- Test 7: Protect the last Service host ---")

    # Clear management IP so the management interface can be deleted.
    update_node(
        equipment1_id,
        {"management_ip": None},
    )

    delete_node(interface1_id)

    verify_node_deleted(interface1_id)
    verify_registry(interface1_id, "node")

    try:
        delete_node(equipment1_id)
        raise AssertionError("Equipment hosting the only Service was deleted.")
    except ConflictError:
        print("PASSED - Last Service host protection works.")

    print("\n--- Test 8: Allow Equipment deletion with another Service host ---")

    equipment2 = create_test_node(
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

    result = delete_node(equipment1_id)

    assert result["deleted"] is True
    verify_node_deleted(equipment1_id)
    verify_registry(equipment1_id, "node")

    print("PASSED - Equipment deleted while Service retains another host.")

    print("\n--- Test 9: Delete Service and preserve its registry ---")

    result = delete_node(service_id)

    assert result["deleted"] is True
    verify_node_deleted(service_id)
    verify_registry(service_id, "node")

    print("PASSED - Service deleted and registry preserved.")

    print("\n--- Test 10: Delete remaining standalone Equipment ---")

    result = delete_node(equipment2_id)

    assert result["deleted"] is True
    verify_node_deleted(equipment2_id)
    verify_registry(equipment2_id, "node")

    print("PASSED - Equipment deleted.")

    print("\n--- Test 11: Delete IPSubnet and Network ---")

    result = delete_node(subnet_id)
    assert result["deleted"] is True
    verify_registry(subnet_id, "node")

    result = delete_node(network_id)
    assert result["deleted"] is True
    verify_registry(network_id, "node")

    print("PASSED - IPSubnet and Network deleted.")

    print("\n--- Test 12: Delete Site ---")

    result = delete_node(site_id)

    assert result["deleted"] is True
    verify_node_deleted(site_id)
    verify_registry(site_id, "node")

    print("PASSED - Site deleted and registry preserved.")

    print("\nALL DELETE_NODE TESTS COMPLETED SUCCESSFULLY.")

except Exception as exc:
    print(f"\nTEST FAILURE: {type(exc).__name__}: {exc}")
    raise


finally:
    print("\n--- Cleaning remaining temporary nodes ---")

    driver, database = _get_database_config()

    def node_still_exists(node_id):
        with driver.session(database=database) as session:
            result = session.run(
                """
                MATCH (n:Entity {id: $id})
                RETURN count(n) AS total
                """,
                id=node_id,
            ).single()

        return result["total"] > 0

    # Clear management IPs only for Equipment that still exists.
    for equipment_id in reversed(created["Equipment"]):
        try:
            if node_still_exists(equipment_id):
                update_node(equipment_id, {"management_ip": None})
        except Exception as exc:
            print(f"Cleanup warning for management IP {equipment_id}: {exc}")

    # Delete only interfaces that still exist.
    for node_id in reversed(created["NetworkInterface"]):
        try:
            if node_still_exists(node_id):
                delete_node(node_id)
                print(f"Cleaned NetworkInterface: {node_id}")
            else:
                print(f"Skipped already deleted NetworkInterface: {node_id}")
        except Exception as exc:
            print(f"Cleanup warning for interface {node_id}: {exc}")

    # Remove Services before their Equipment hosts.
    for node_id in reversed(created["Service"]):
        try:
            if node_still_exists(node_id):
                delete_node(node_id)
                print(f"Cleaned Service: {node_id}")
            else:
                print(f"Skipped already deleted Service: {node_id}")
        except Exception as exc:
            print(f"Cleanup warning for Service {node_id}: {exc}")

    for node_id in reversed(created["Equipment"]):
        try:
            if node_still_exists(node_id):
                delete_node(node_id)
                print(f"Cleaned Equipment: {node_id}")
            else:
                print(f"Skipped already deleted Equipment: {node_id}")
        except Exception as exc:
            print(f"Cleanup warning for Equipment {node_id}: {exc}")

    for node_type in ("Application", "IPSubnet", "Network", "Site"):
        for node_id in reversed(created[node_type]):
            try:
                if node_still_exists(node_id):
                    delete_node(node_id)
                    print(f"Cleaned {node_type}: {node_id}")
                else:
                    print(f"Skipped already deleted {node_type}: {node_id}")
            except Exception as exc:
                print(f"Cleanup warning for {node_type} {node_id}: {exc}")
