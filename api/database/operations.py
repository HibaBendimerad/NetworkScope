
"""
Neo4j database operations for NetworkScope.

This module implements atomic graph operations using the Neo4j driver.
"""

import uuid
import ipaddress
import uuid

from neo4j.exceptions import (
    Neo4jError,
    ConstraintError,
    TransientError,
)

from database.exceptions import (
    ValidationError,
    NotFoundError,
    ConflictError,
    DatabaseError,
)

from validators.schema import (
    NODE_SCHEMAS,
    RELATIONSHIP_SCHEMAS,
    EQUIPMENT_DEVICE_TYPES,
)

from validators.node_validator import (
    validate_node,
    NodeValidationError,
)

from validators.relationship_validator import (
    validate_relationship,
    RelationshipValidationError,
)


NODE_LABELS = {
    "Site",
    "Equipment",
    "NetworkInterface",
    "Network",
    "VLAN",
    "IPSubnet",
    "Service",
    "Application",
}

REGISTRY_LABEL = "RelationshipRegistry"
# Allowed filters for each business node type.
NODE_FILTERS = {
    "Site": {"name", "location"},
    "Equipment": {
        "name", "vendor", "model", "status", "management_ip"
    },
    "NetworkInterface": {
        "name", "ip_address", "mac_address", "status"
    },
    "Network": {"name", "network_type"},
    "VLAN": {"vlan_id", "name"},
    "IPSubnet": {"network_address", "prefix_length"},
    "Service": {"name", "type", "criticality", "status"},
    "Application": {"name", "version", "status"},
}

# Business labels that may be selected.
APPROVED_LABELS = NODE_LABELS | set(EQUIPMENT_DEVICE_TYPES)

INTEGER_FILTERS = {"vlan_id", "prefix_length"}
NUMERIC_FILTERS = {"bandwidth"}


def _generate_uuid():
    """Generate a new UUID string."""
    return str(uuid.uuid4())


def _validate_uuid(value, field_name):
    """Validate and normalize a UUID string."""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a UUID string.")

    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError):
        raise ValidationError(f"{field_name} must be a valid UUID.")


def _get_database_config():
    """Retrieve the Neo4j driver and database from Flask configuration."""
    from flask import current_app

    driver = current_app.config.get("NEO4J_DRIVER")
    database = current_app.config.get("NEO4J_DATABASE")

    if driver is None or database is None:
        raise DatabaseError("Neo4j connection is not configured.")

    return driver, database


def _get_node_type(labels):
    """Identify the business node type from its labels."""
    business_labels = set(labels) & NODE_LABELS

    if len(business_labels) != 1:
        raise DatabaseError("Invalid business node labels in Neo4j.")

    return business_labels.pop()


def _serialize_node(node_id, node_type, labels, properties):
    """Build the standard NetworkScope node response."""
    return {
        "id": node_id,
        "node_type": node_type,
        "labels": sorted(labels),
        "properties": properties,
    }


def _serialize_relationship(
    relationship_id,
    relationship_type,
    source_id,
    target_id,
    properties,
):
    """Build the standard NetworkScope relationship response."""
    return {
        "id": relationship_id,
        "type": relationship_type,
        "source_id": source_id,
        "target_id": target_id,
        "properties": properties,
    }


def _create_registry_entry(tx, entity_id, entity_kind):
    """Create a permanent global UUID registry entry."""
    tx.run(
        """
        CREATE (r:RelationshipRegistry {
            id: $id,
            entity_kind: $entity_kind
        })
        """,
        id=entity_id,
        entity_kind=entity_kind,
    ).consume()


def _get_existing_node(tx, node_id):
    """Retrieve an existing business node and verify its registry entry."""

    registry = tx.run(
        """
        MATCH (r:RelationshipRegistry {id: $id})
        RETURN r.entity_kind AS entity_kind
        """,
        id=node_id,
    ).single()

    if registry is None:
        raise NotFoundError(
            f"Referenced node '{node_id}' does not exist."
        )

    if registry["entity_kind"] != "node":
        raise ValidationError(
            f"UUID '{node_id}' does not identify a business node."
        )

    result = tx.run(
        """
        MATCH (n:Entity {id: $id})
        RETURN labels(n) AS labels, properties(n) AS properties
        """,
        id=node_id,
    ).single()

    if result is None:
        raise DatabaseError(
            "The UUID registry and graph data are inconsistent."
        )

    labels = result["labels"]
    properties = result["properties"]
    node_type = _get_node_type(labels)

    return node_type, labels, properties


def get_node(node_id):
    """
    Retrieve a business node using its UUID.

    The UUID registry is checked first to distinguish nodes,
    relationships and unknown identifiers.
    """

    node_id = _validate_uuid(node_id, "node_id")
    driver, database = _get_database_config()

    def transaction_work(tx):
        node_type, labels, properties = _get_existing_node(tx, node_id)

        # The UUID is returned separately from business properties.
        business_properties = {
            key: value
            for key, value in properties.items()
            if key != "id"
        }

        return _serialize_node(
            node_id,
            node_type,
            labels,
            business_properties,
        )

    try:
        with driver.session(database=database) as session:
            return session.execute_read(transaction_work)

    except (ValidationError, NotFoundError, ConflictError, DatabaseError):
        raise

    except Neo4jError as exc:
        raise DatabaseError(
            "An unexpected Neo4j database error occurred while retrieving the node."
        ) from exc

    except Exception as exc:
        raise DatabaseError(
            "An unexpected error occurred while retrieving the node."
        ) from exc


def list_nodes(label=None, filters=None, page=1, page_size=20):
    """
    List business nodes with exact-match filters and pagination.

    Results are ordered by UUID and returned with pagination metadata.
    """

    # Validate the requested label.
    if label is not None:
        if not isinstance(label, str) or label not in APPROVED_LABELS:
            raise ValidationError("Unsupported business node label.")

    # Validate pagination.
    if (
        isinstance(page, bool)
        or not isinstance(page, int)
        or page < 1
    ):
        raise ValidationError("page must be a positive integer.")

    if (
        isinstance(page_size, bool)
        or not isinstance(page_size, int)
        or not 1 <= page_size <= 100
    ):
        raise ValidationError(
            "page_size must be between 1 and 100."
        )

    # Validate filters structure.
    if filters is None:
        filters = {}

    if not isinstance(filters, dict):
        raise ValidationError("filters must be a dictionary.")

    if filters and label is None:
        raise ValidationError(
            "A business label is required when filters are provided."
        )

    # Equipment subtypes use Equipment's property filters.
    filter_node_type = (
        "Equipment" if label in EQUIPMENT_DEVICE_TYPES else label
    )

    if filters:
        allowed_filters = NODE_FILTERS.get(filter_node_type, set())

        unknown_filters = set(filters) - allowed_filters

        if unknown_filters:
            raise ValidationError(
                "Unsupported filters: "
                + ", ".join(sorted(unknown_filters))
            )

        # Validate filter values.
        for property_name, value in filters.items():
            if value is None or isinstance(value, (dict, list)):
                raise ValidationError(
                    f"Invalid filter value for '{property_name}'."
                )

            if property_name in INTEGER_FILTERS:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValidationError(
                        f"Filter '{property_name}' must be an integer."
                    )

            elif property_name in NUMERIC_FILTERS:
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                ):
                    raise ValidationError(
                        f"Filter '{property_name}' must be numeric."
                    )

            elif not isinstance(value, str):
                raise ValidationError(
                    f"Filter '{property_name}' must be a string."
                )

    # Build safe Cypher clauses from approved labels and property names.
    label_clause = ":Entity"

    if label is not None:
        label_clause += f":{label}"

    conditions = []
    parameters = {}

    for index, (property_name, value) in enumerate(filters.items()):
        parameter_name = f"filter_{index}"

        conditions.append(
            f"n.`{property_name}` = ${parameter_name}"
        )

        parameters[parameter_name] = value

    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    driver, database = _get_database_config()

    skip = (page - 1) * page_size

    def transaction_work(tx):
        # Count matching nodes.
        count_query = f"""
        MATCH (n{label_clause})
        {where_clause}
        RETURN count(n) AS total_items
        """

        count_result = tx.run(
            count_query,
            **parameters
        ).single()

        total_items = count_result["total_items"]

        # Retrieve the requested page.
        data_query = f"""
        MATCH (n{label_clause})
        {where_clause}
        RETURN
            n.id AS id,
            labels(n) AS labels,
            properties(n) AS properties
        ORDER BY n.id
        SKIP $skip
        LIMIT $limit
        """

        results = tx.run(
            data_query,
            **parameters,
            skip=skip,
            limit=page_size
        )

        items = []

        for record in results:
            properties = {
                key: value
                for key, value in record["properties"].items()
                if key != "id"
            }

            items.append({
                "id": record["id"],
                "labels": sorted(record["labels"]),
                "properties": properties,
            })

        total_pages = (
            (total_items + page_size - 1) // page_size
            if total_items > 0
            else 0
        )

        return {
            "items": items,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total_items": total_items,
                "total_pages": total_pages,
            },
        }

    try:
        with driver.session(database=database) as session:
            return session.execute_read(transaction_work)

    except (ValidationError, NotFoundError, ConflictError, DatabaseError):
        raise

    except Neo4jError as exc:
        raise DatabaseError(
            "An unexpected Neo4j database error occurred while listing nodes."
        ) from exc

    except Exception as exc:
        raise DatabaseError(
            "An unexpected error occurred while listing nodes."
        ) from exc


def update_node(node_id, properties):
    """
    Update an existing business node using partial-update semantics.

    Omitted properties remain unchanged.
    Optional properties set to None are removed.
    Required properties cannot be removed.

    The update and integrity checks run in one Neo4j transaction.
    """

    node_id = _validate_uuid(node_id, "node_id")

    if not isinstance(properties, dict):
        raise ValidationError("properties must be a dictionary.")

    driver, database = _get_database_config()

    def transaction_work(tx):
        node_type, labels, current_properties = _get_existing_node(
            tx, node_id
        )

        schema = NODE_SCHEMAS[node_type]
        allowed_properties = set(schema["properties"])
        required_properties = set(schema["required"])

        # Reject properties that are not part of the node schema.
        unknown_properties = set(properties) - allowed_properties

        if unknown_properties:
            raise ValidationError(
                "Unsupported properties: "
                + ", ".join(sorted(unknown_properties))
            )

        # Start from the business properties only.
        # The UUID is managed separately from the node schema.
        updated_properties = {
            key: value
            for key, value in current_properties.items()
            if key != "id"
        }

        # Apply partial changes.
        for property_name, value in properties.items():
            if value is None:
                if property_name in required_properties:
                    raise ValidationError(
                        f"Required property '{property_name}' cannot be removed."
                    )

                updated_properties.pop(property_name, None)

            else:
                updated_properties[property_name] = value

        # Preserve the Equipment subtype.
        device_type = None

        if node_type == "Equipment":
            matching_types = set(labels) & set(EQUIPMENT_DEVICE_TYPES)

            if len(matching_types) != 1:
                raise DatabaseError(
                    "Equipment node has an invalid device subtype."
                )

            device_type = next(iter(matching_types))

        # Validate the complete updated node.
        try:
            validate_node(
                node_type,
                updated_properties,
                device_type=device_type,
                partial=False,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        # Recheck Equipment management IP consistency.
        if node_type == "Equipment":
            management_ip = updated_properties.get("management_ip")

            if management_ip:
                result = tx.run(
                    """
                    MATCH (e:Equipment {id: $id})
                    OPTIONAL MATCH (e)-[:HAS_INTERFACE]->
                                   (i:NetworkInterface)
                    WHERE i.ip_address = $management_ip
                    RETURN count(i) AS matching_interfaces
                    """,
                    id=node_id,
                    management_ip=management_ip,
                ).single()

                if result["matching_interfaces"] != 1:
                    raise ValidationError(
                        "Equipment management_ip must match one of its interfaces."
                    )

        # Recheck NetworkInterface IP/subnet consistency.
        if node_type == "NetworkInterface":
            interface_ip = updated_properties.get("ip_address")

            result = tx.run(
                """
                MATCH (i:NetworkInterface {id: $id})
                OPTIONAL MATCH (i)-[:ASSIGNED_TO]->(s:IPSubnet)
                RETURN
                    count(s) AS subnet_count,
                    collect(s) AS subnets
                """,
                id=node_id,
            ).single()

            subnet_count = result["subnet_count"]

            if interface_ip is None:
                if subnet_count != 0:
                    raise ValidationError(
                        "An interface without an IP address cannot be assigned to a subnet."
                    )

            else:
                if subnet_count != 1:
                    raise ValidationError(
                        "An interface with an IP address must belong to exactly one subnet."
                    )

                subnet = result["subnets"][0]

                try:
                    network = ipaddress.ip_network(
                        f"{subnet['network_address']}/"
                        f"{subnet['prefix_length']}",
                        strict=True,
                    )

                    address = ipaddress.ip_address(interface_ip)

                except ValueError as exc:
                    raise ValidationError(
                        "The interface IP or assigned subnet is invalid."
                    ) from exc

                if address.version != network.version or address not in network:
                    raise ValidationError(
                        "The interface IP address must belong to its assigned subnet."
                    )

                if (
                    isinstance(address, ipaddress.IPv4Address)
                    and address in (
                        network.network_address,
                        network.broadcast_address,
                    )
                ):
                    raise ValidationError(
                        "An interface cannot use a subnet network or broadcast address."
                    )

        # Recheck existing interfaces when an IPSubnet is modified.
        if node_type == "IPSubnet":
            result = tx.run(
                """
                MATCH (i:NetworkInterface)-[:ASSIGNED_TO]->
                      (s:IPSubnet {id: $id})
                RETURN i.ip_address AS ip_address
                """,
                id=node_id,
            )

            try:
                network = ipaddress.ip_network(
                    f"{updated_properties['network_address']}/"
                    f"{updated_properties['prefix_length']}",
                    strict=True,
                )
            except ValueError as exc:
                raise ValidationError(
                    "The updated subnet definition is invalid."
                ) from exc

            for record in result:
                interface_ip = record["ip_address"]

                if interface_ip is None:
                    raise ValidationError(
                        "An assigned interface must have an IP address."
                    )

                try:
                    address = ipaddress.ip_address(interface_ip)
                except ValueError as exc:
                    raise ValidationError(
                        "An assigned interface has an invalid IP address."
                    ) from exc

                if address.version != network.version or address not in network:
                    raise ValidationError(
                        "The updated subnet would invalidate an assigned interface IP."
                    )

                if (
                    isinstance(address, ipaddress.IPv4Address)
                    and address in (
                        network.network_address,
                        network.broadcast_address,
                    )
                ):
                    raise ValidationError(
                        "The updated subnet would make an interface IP a network or broadcast address."
                    )

        # Preserve the UUID while replacing the node properties.
        updated_properties["id"] = node_id

        tx.run(
            """
            MATCH (n:Entity {id: $id})
            SET n = $properties
            """,
            id=node_id,
            properties=updated_properties,
        ).consume()

        return _serialize_node(
            node_id,
            node_type,
            labels,
            {
                key: value
                for key, value in updated_properties.items()
                if key != "id"
            },
        )

    try:
        with driver.session(database=database) as session:
            return session.execute_write(transaction_work)

    except (ValidationError, NotFoundError, ConflictError, DatabaseError):
        raise

    except ConstraintError as exc:
        raise ConflictError(
            "The update conflicts with an existing database constraint."
        ) from exc

    except TransientError as exc:
        raise DatabaseError(
            "The Neo4j transaction could not be completed."
        ) from exc

    except Neo4jError as exc:
        raise DatabaseError(
            "An unexpected Neo4j database error occurred while updating the node."
        ) from exc

    except Exception as exc:
        raise DatabaseError(
            "An unexpected error occurred while updating the node."
        ) from exc


def _create_initial_relationship(
    tx,
    relationship_data,
    new_node_id,
    new_node_type,
):
    """Validate and create one initial relationship."""

    if not isinstance(relationship_data, dict):
        raise ValidationError(
            "Each initial relationship must be a JSON object."
        )

    allowed_keys = {"type", "source", "target", "properties"}

    if set(relationship_data) - allowed_keys:
        raise ValidationError(
            "Initial relationship contains unsupported fields."
        )

    required_keys = {"type", "source", "target"}
    missing_keys = required_keys - set(relationship_data)

    if missing_keys:
        raise ValidationError(
            "Initial relationship is missing: "
            + ", ".join(sorted(missing_keys))
        )

    relationship_type = relationship_data["type"]

    if relationship_type not in RELATIONSHIP_SCHEMAS:
        raise ValidationError(
            f"Unsupported relationship type: {relationship_type}"
        )

    source_ref = relationship_data["source"]
    target_ref = relationship_data["target"]
    properties = relationship_data.get("properties", {})

    if not isinstance(properties, dict):
        raise ValidationError(
            "Relationship properties must be a dictionary."
        )

    properties = dict(properties)

    # Resolve the source endpoint.
    if source_ref == "new_node":
        source_id = new_node_id
        source_type = new_node_type
    else:
        source_id = _validate_uuid(source_ref, "source")
        source_type, _, _ = _get_existing_node(tx, source_id)

    # Resolve the target endpoint.
    if target_ref == "new_node":
        target_id = new_node_id
        target_type = new_node_type
    else:
        target_id = _validate_uuid(target_ref, "target")
        target_type, _, _ = _get_existing_node(tx, target_id)

    # Normalize CONNECTED_TO direction using UUID ordering.
    if relationship_type == "CONNECTED_TO" and source_id > target_id:
        source_id, target_id = target_id, source_id
        source_type, target_type = target_type, source_type

    try:
        validate_relationship(
            relationship_type=relationship_type,
            source_type=source_type,
            target_type=target_type,
            properties=properties,
            source_id=source_id,
            target_id=target_id,
        )
    except RelationshipValidationError as exc:
        raise ValidationError(str(exc)) from exc

    # Prevent duplicate endpoint pairs where the graph model forbids them.
    if relationship_type not in {"CONNECTED_TO", "DEPENDS_ON"}:
        duplicate = tx.run(
            f"""
            MATCH (source:Entity {{id: $source_id}})
                  -[existing:{relationship_type}]->
                  (target:Entity {{id: $target_id}})
            RETURN existing.id AS id
            LIMIT 1
            """,
            source_id=source_id,
            target_id=target_id,
        ).single()

        if duplicate is not None:
            raise ConflictError(
                f"A {relationship_type} relationship already exists "
                "between these nodes."
            )

    # Prevent a DEPENDS_ON cycle.
    if relationship_type == "DEPENDS_ON":
        cycle = tx.run(
            """
            MATCH (source:Service {id: $source_id})
            MATCH (target:Service {id: $target_id})
            MATCH path = (target)-[:DEPENDS_ON*1..]->(source)
            RETURN path
            LIMIT 1
            """,
            source_id=source_id,
            target_id=target_id,
        ).single()

        if cycle is not None:
            raise ValidationError(
                "The DEPENDS_ON relationship would create a cycle."
            )

    relationship_id = _generate_uuid()

    query = f"""
    MATCH (source:Entity {{id: $source_id}})
    MATCH (target:Entity {{id: $target_id}})
    CREATE (source)-[rel:{relationship_type} {{
        id: $relationship_id
    }}]->(target)
    SET rel += $properties
    RETURN rel.id AS id
    """

    result = tx.run(
        query,
        source_id=source_id,
        target_id=target_id,
        relationship_id=relationship_id,
        properties=properties,
    ).single()

    if result is None:
        raise NotFoundError(
            "Could not create the relationship because an endpoint "
            "does not exist."
        )

    # The relationship and its registry entry belong to the same transaction.
    _create_registry_entry(
        tx,
        relationship_id,
        "relationship",
    )

    return _serialize_relationship(
        relationship_id,
        relationship_type,
        source_id,
        target_id,
        properties,
    )


def _validate_created_node_cardinality(tx, node_id, node_type, properties):
    """Check mandatory relationships for the newly created node."""

    cardinality_rules = {
        "Equipment": (
            """
            MATCH (n:Equipment {id: $id})
            OPTIONAL MATCH (n)-[r:LOCATED_AT]->(:Site)
            RETURN count(r) AS total
            """,
            1,
            1,
        ),
        "NetworkInterface": (
            """
            MATCH (n:NetworkInterface {id: $id})
            OPTIONAL MATCH (:Equipment)-[r:HAS_INTERFACE]->(n)
            RETURN count(r) AS total
            """,
            1,
            1,
        ),
        "VLAN": (
            """
            MATCH (n:VLAN {id: $id})
            OPTIONAL MATCH (n)-[r:BELONGS_TO]->(:Network)
            RETURN count(r) AS total
            """,
            1,
            1,
        ),
        "IPSubnet": (
            """
            MATCH (n:IPSubnet {id: $id})
            OPTIONAL MATCH (:Network)-[r:CONTAINS]->(n)
            RETURN count(r) AS total
            """,
            1,
            1,
        ),
        "Service": (
            """
            MATCH (n:Service {id: $id})
            OPTIONAL MATCH (:Equipment)-[r:HOSTS]->(n)
            RETURN count(r) AS total
            """,
            1,
            None,
        ),
    }

    rule = cardinality_rules.get(node_type)

    if rule is not None:
        query, minimum, maximum = rule

        result = tx.run(query, id=node_id).single()
        total = result["total"]

        if total < minimum or (
            maximum is not None and total > maximum
        ):
            raise ValidationError(
                f"{node_type} must have between {minimum} and "
                f"{maximum if maximum is not None else 'unlimited'} "
                "required relationships."
            )

    # An interface with an IP address must have exactly one subnet.
    if node_type == "NetworkInterface":
        result = tx.run(
            """
            MATCH (n:NetworkInterface {id: $id})
            OPTIONAL MATCH (n)-[r:ASSIGNED_TO]->(:IPSubnet)
            RETURN count(r) AS total
            """,
            id=node_id,
        ).single()

        assigned_subnets = result["total"]
        has_ip = properties.get("ip_address") is not None

        if has_ip and assigned_subnets != 1:
            raise ValidationError(
                "A NetworkInterface with an IP address must be "
                "assigned to exactly one IPSubnet."
            )

        if not has_ip and assigned_subnets != 0:
            raise ValidationError(
                "A NetworkInterface without an IP address cannot "
                "have an ASSIGNED_TO relationship."
            )

def _validate_relationship_consistency(
    tx,
    relationship_type,
    source_id,
    target_id,
    source_type,
    target_type,
):
    """Validate cross-node consistency after creating a relationship."""

    # Equipment management IP must match one of its interfaces.
    if relationship_type == "HAS_INTERFACE":
        result = tx.run(
            """
            MATCH (e:Equipment {id: $equipment_id})
            OPTIONAL MATCH (e)-[:HAS_INTERFACE]->(i:NetworkInterface)
            WHERE i.ip_address = e.management_ip
            RETURN
                e.management_ip AS management_ip,
                count(i) AS matching_interfaces
            """,
            equipment_id=source_id,
        ).single()

        if (
            result["management_ip"] is not None
            and result["matching_interfaces"] != 1
        ):
            raise ValidationError(
                "Equipment management_ip must match one of its interfaces."
            )

    # An assigned interface IP must belong to its subnet.
    if relationship_type == "ASSIGNED_TO":
        result = tx.run(
            """
            MATCH (i:NetworkInterface {id: $interface_id})
            MATCH (i)-[:ASSIGNED_TO]->(s:IPSubnet {id: $subnet_id})
            RETURN
                i.ip_address AS ip_address,
                s.network_address AS network_address,
                s.prefix_length AS prefix_length
            """,
            interface_id=source_id,
            subnet_id=target_id,
        ).single()

        if result is None or result["ip_address"] is None:
            raise ValidationError(
                "An interface must have an IP address before subnet assignment."
            )

        try:
            address = ipaddress.ip_address(result["ip_address"])
            network = ipaddress.ip_network(
                f"{result['network_address']}/"
                f"{result['prefix_length']}",
                strict=True,
            )
        except ValueError as exc:
            raise ValidationError(
                "The interface IP or assigned subnet is invalid."
            ) from exc

        if address.version != network.version or address not in network:
            raise ValidationError(
                "The interface IP address must belong to its assigned subnet."
            )

        if (
            isinstance(address, ipaddress.IPv4Address)
            and address in (
                network.network_address,
                network.broadcast_address,
            )
        ):
            raise ValidationError(
                "An interface cannot use a subnet network or broadcast address."
            )

    # An interface's VLAN network and subnet network must match.
    if relationship_type in {"ASSIGNED_TO", "BELONGS_TO", "CONTAINS"}:
        interface_id = None
        vlan_id = None
        subnet_id = None

        if relationship_type == "ASSIGNED_TO":
            interface_id = source_id

        elif relationship_type == "CONTAINS":
            subnet_id = target_id

        elif relationship_type == "BELONGS_TO":
            if source_type == "NetworkInterface":
                interface_id = source_id
            elif source_type == "VLAN":
                vlan_id = source_id

        result = tx.run(
            """
            MATCH (i:NetworkInterface)-[:ASSIGNED_TO]->(s:IPSubnet)
            MATCH (i)-[:BELONGS_TO]->(:VLAN)
                  -[:BELONGS_TO]->(vlan_network:Network)
            MATCH (subnet_network:Network)-[:CONTAINS]->(s)
            WHERE
                ($interface_id IS NULL OR i.id = $interface_id)
                AND ($vlan_id IS NULL OR EXISTS {
                    MATCH (i)-[:BELONGS_TO]->(v:VLAN)
                    WHERE v.id = $vlan_id
                })
                AND ($subnet_id IS NULL OR s.id = $subnet_id)
                AND vlan_network.id <> subnet_network.id
            RETURN count(DISTINCT i) AS inconsistent_interfaces
            """,
            interface_id=interface_id,
            vlan_id=vlan_id,
            subnet_id=subnet_id,
        ).single()

        if result["inconsistent_interfaces"] > 0:
            raise ValidationError(
                "An interface VLAN and its assigned subnet must belong "
                "to the same Network."
            )

def create_node(
    node_type,
    properties,
    device_type=None,
    initial_relationships=None,
):
    """
    Create a business node and its initial relationships atomically.

    The node, relationships, and registry entries are created in
    one Neo4j transaction.
    """

    if node_type not in NODE_LABELS:
        raise ValidationError(f"Unsupported node type: {node_type}")

    if node_type != "Equipment" and device_type is not None:
        raise ValidationError(
            "device_type must be None for non-Equipment nodes."
        )

    if node_type == "Equipment" and device_type not in EQUIPMENT_DEVICE_TYPES:
        raise ValidationError(
            "Equipment requires a valid device_type."
        )

    if not isinstance(properties, dict):
        raise ValidationError("Node properties must be a dictionary.")

    # Copy before validation because validators may normalize values.
    properties = dict(properties)

    try:
        validate_node(
            node_type,
            properties,
            device_type=device_type,
        )
    except NodeValidationError as exc:
        raise ValidationError(str(exc)) from exc

    if initial_relationships is None:
        initial_relationships = []

    if not isinstance(initial_relationships, list):
        raise ValidationError(
            "initial_relationships must be a list."
        )

    node_id = _generate_uuid()

    labels = ["Entity", node_type]

    if node_type == "Equipment":
        labels.append(device_type)

    driver, database = _get_database_config()

    def transaction_work(tx):
        # Create the business node.
        label_clause = ":".join(labels)

        query = f"""
        CREATE (n:{label_clause} {{
            id: $node_id
        }})
        SET n += $properties
        RETURN labels(n) AS labels, properties(n) AS properties
        """

        result = tx.run(
            query,
            node_id=node_id,
            properties=properties,
        ).single()

        if result is None:
            raise DatabaseError("Failed to create the business node.")

        created_node = _serialize_node(
            node_id,
            node_type,
            result["labels"],
            {
                key: value
                for key, value in result["properties"].items()
                if key != "id"
            },
        )

        # Register the new business node.
        _create_registry_entry(tx, node_id, "node")

        # Create all initial relationships.
        created_relationships = []

        for relationship_data in initial_relationships:
            created_relationships.append(
                _create_initial_relationship(
                    tx,
                    relationship_data,
                    node_id,
                    node_type,
                )
            )

        # Validate mandatory relationships after all initial relationships
        # have been created.
        _validate_created_node_cardinality(
            tx,
            node_id,
            node_type,
            properties,
        )

        return {
            "node": created_node,
            "created_relationships": created_relationships,
        }

    try:
        with driver.session(database=database) as session:
            return session.execute_write(transaction_work)

    except (ValidationError, NotFoundError, ConflictError):
        raise

    except ConstraintError as exc:
        raise ConflictError(
            "A uniqueness or graph constraint was violated."
        ) from exc

    except TransientError as exc:
        raise DatabaseError(
            "Neo4j transaction failed. Please retry the operation."
        ) from exc

    except Neo4jError as exc:
        raise DatabaseError(
            "An unexpected Neo4j database error occurred."
        ) from exc

    except Exception as exc:
        raise DatabaseError(
            "An unexpected error occurred during node creation."
        ) from exc

def create_relationship(
    relationship_type,
    source_id,
    target_id,
    properties=None,
):
    """
    Create a relationship between two existing nodes atomically.
    """

    driver, database = _get_database_config()

    def transaction_work(tx):
        # Resolve and validate both endpoints.
        source_id_valid = _validate_uuid(source_id, "source")
        target_id_valid = _validate_uuid(target_id, "target")

        source_type, _, source_properties = _get_existing_node(
            tx, source_id_valid
        )
        target_type, _, target_properties = _get_existing_node(
            tx, target_id_valid
        )

        # Create the relationship using the existing validated helper.
        relationship_data = {
            "type": relationship_type,
            "source": source_id_valid,
            "target": target_id_valid,
            "properties": properties if properties is not None else {},
        }

        relationship = _create_initial_relationship(
            tx,
            relationship_data,
            None,
            None,
        )

        # Preserve mandatory relationship cardinalities.
        _validate_created_node_cardinality(
            tx,
            source_id_valid,
            source_type,
            source_properties,
        )

        _validate_created_node_cardinality(
            tx,
            target_id_valid,
            target_type,
            target_properties,
        )

        # Validate consistency between related nodes.
        _validate_relationship_consistency(
            tx,
            relationship_type,
            source_id_valid,
            target_id_valid,
            source_type,
            target_type,
        )

        return relationship

    try:
        with driver.session(database=database) as session:
            return session.execute_write(transaction_work)

    except (ValidationError, NotFoundError, ConflictError, DatabaseError):
        raise

    except ConstraintError as exc:
        raise ConflictError(
            "The relationship conflicts with an existing database constraint."
        ) from exc

    except TransientError as exc:
        raise DatabaseError(
            "The Neo4j transaction could not be completed."
        ) from exc

    except Neo4jError as exc:
        raise DatabaseError(
            "An unexpected Neo4j database error occurred while "
            "creating the relationship."
        ) from exc

    except Exception as exc:
        raise DatabaseError(
            "An unexpected error occurred while creating the relationship."
        ) from exc

def delete_node(node_id):
    """
    Delete a business node while preserving graph integrity.

    The operation is atomic. Business relationships are removed
    according to the node deletion policy, but registry entries
    are always preserved.
    """

    node_id = _validate_uuid(node_id, "node_id")
    driver, database = _get_database_config()

    def transaction_work(tx):
        node_type, labels, properties = _get_existing_node(
            tx, node_id
        )

        # Site cannot be deleted while Equipment remains located there.
        if node_type == "Site":
            result = tx.run(
                """
                MATCH (e:Equipment)-[:LOCATED_AT]->(s:Site {id: $id})
                RETURN count(e) AS total
                """,
                id=node_id,
            ).single()

            if result["total"] > 0:
                raise ConflictError(
                    "Cannot delete a Site while Equipment is still located there."
                )

        # Network cannot be deleted while it contains VLANs or IPSubnets.
        elif node_type == "Network":
            result = tx.run(
                """
                MATCH (n:Network {id: $id})
                OPTIONAL MATCH (n)-[:BELONGS_TO]-(v:VLAN)
                OPTIONAL MATCH (n)-[:CONTAINS]->(s:IPSubnet)
                RETURN count(DISTINCT v) AS vlans,
                       count(DISTINCT s) AS subnets
                """,
                id=node_id,
            ).single()

            if result["vlans"] > 0 or result["subnets"] > 0:
                raise ConflictError(
                    "Cannot delete a Network while VLANs or IPSubnets remain connected."
                )

        # Equipment must not leave interfaces or orphaned Services.
        elif node_type == "Equipment":
            result = tx.run(
                """
                MATCH (e:Equipment {id: $id})
                OPTIONAL MATCH (e)-[:HAS_INTERFACE]->(i:NetworkInterface)
                OPTIONAL MATCH (e)-[:HOSTS]->(s:Service)
                WITH count(DISTINCT i) AS interfaces,
                     collect(DISTINCT s) AS services
                RETURN interfaces, services
                """,
                id=node_id,
            ).single()

            if result["interfaces"] > 0:
                raise ConflictError(
                    "Cannot delete Equipment while NetworkInterfaces remain. "
                    "Delete its interfaces first."
                )

            for service in result["services"]:
                if service is None:
                    continue

                service_id = service["id"]

                host_result = tx.run(
                    """
                    MATCH (e:Equipment)-[:HOSTS]->(s:Service {id: $id})
                    RETURN count(e) AS hosts
                    """,
                    id=service_id,
                ).single()

                if host_result["hosts"] <= 1:
                    raise ConflictError(
                        "Cannot delete Equipment because one of its Services "
                        "would have no remaining host. Handle that Service first."
                    )

                # An IP-bearing interface must retain its subnet assignment.
        elif node_type == "IPSubnet":
            result = tx.run(
                """
                MATCH (i:NetworkInterface)-[:ASSIGNED_TO]->(s:IPSubnet {id: $id})
                WHERE i.ip_address IS NOT NULL
                RETURN count(i) AS total
                """,
                id=node_id,
            ).single()

            if result["total"] > 0:
                raise ConflictError(
                    "Cannot delete this IPSubnet while IP-bearing "
                    "NetworkInterfaces are assigned to it."
                )

        # Delete only relationships attached to this node.
        # The UUID registry entry is intentionally untouched.
        tx.run(
            """
            MATCH (n:Entity {id: $id})
            DETACH DELETE n
            """,
            id=node_id,
        ).consume()

        return {
            "id": node_id,
            "node_type": node_type,
            "deleted": True,
            "message": f"{node_type} deleted successfully.",
        }

    try:
        with driver.session(database=database) as session:
            return session.execute_write(transaction_work)

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ):
        raise

    except ConstraintError as exc:
        raise ConflictError(
            "The deletion conflicts with a database constraint."
        ) from exc

    except TransientError as exc:
        raise DatabaseError(
            "Neo4j transaction failed. Please retry the operation."
        ) from exc

    except Neo4jError as exc:
        raise DatabaseError(
            "An unexpected Neo4j database error occurred during deletion."
        ) from exc

    except Exception as exc:
        raise DatabaseError(
            "An unexpected error occurred during node deletion."
        ) from exc

