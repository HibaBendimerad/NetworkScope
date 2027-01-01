"""
Validation functions for NetworkScope business nodes.
"""

import math
from numbers import Real
import ipaddress
import re

from validators.schema import (
    NODE_SCHEMAS,
    EQUIPMENT_DEVICE_TYPES,
    STATUS_VALUES,
    NETWORK_TYPES,
    SERVICE_TYPES,
    SERVICE_CRITICALITY_VALUES,
)


class NodeValidationError(ValueError):
    """Raised when node data does not respect the graph model."""

def validate_mac_address(value, property_name):
    """Validate a MAC address using the colon-separated hexadecimal format."""

    pattern = r"^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$"

    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise NodeValidationError(
            f"Property '{property_name}' must be a valid MAC address "
            "in the format AA:BB:CC:DD:EE:FF."
        )


def validate_ip_address(value, property_name):
    """Validate an IPv4 or IPv6 address."""

    try:
        ipaddress.ip_address(value)
    except ValueError:
        raise NodeValidationError(
            f"Property '{property_name}' must be a valid IPv4 or IPv6 address."
        )


def validate_subnet(properties):
    """Validate subnet address, prefix length and optional subnet mask."""

    address = properties.get("network_address")
    prefix = properties.get("prefix_length")
    mask = properties.get("subnet_mask")

    # Validate only when both required properties are available.
    if address is None or prefix is None:
        return

    try:
        network = ipaddress.ip_network(
            f"{address}/{prefix}",
            strict=True
        )
    except ValueError:
        raise NodeValidationError(
            "Invalid network address or prefix length."
        )

    # IPv6 subnets must not have an IPv4 subnet mask.
    if mask is not None:
        if network.version == 6:
            raise NodeValidationError(
                "subnet_mask must not be provided for IPv6 subnets."
            )

        try:
            expected_mask = str(
                ipaddress.IPv4Network(f"0.0.0.0/{prefix}").netmask
            )
        except ValueError:
            raise NodeValidationError(
                "Invalid IPv4 prefix length."
            )

        if mask != expected_mask:
            raise NodeValidationError(
                "subnet_mask does not match prefix_length."
            )

        
# Properties that must contain text.
TEXT_PROPERTIES = {
    "name",
    "location",
    "address",
    "description",
    "vendor",
    "model",
    "serial_number",
    "mac_address",
    "management_ip",
    "ip_address",
    "network_type",
    "network_address",
    "subnet_mask",
    "type",
    "criticality",
    "version",
    "status",
}

# Properties that must contain integers.
INTEGER_PROPERTIES = {
    "vlan_id",
    "prefix_length",
}

# Properties that must contain numeric values.
NUMERIC_PROPERTIES = {
    "bandwidth",
}


def validate_node(node_type, properties, device_type=None, partial=False):
    """
    Validate node type, properties, data types and required fields.

    partial=False: validate a new node.
    partial=True: validate a partial update.
    """

    # Validate node type.
    if node_type not in NODE_SCHEMAS:
        raise NodeValidationError(
            f"Unsupported node type: {node_type}"
        )

    if not isinstance(properties, dict):
        raise NodeValidationError(
            "Node properties must be a JSON object."
        )

    schema = NODE_SCHEMAS[node_type]

    allowed_properties = set(schema["properties"])
    required_properties = set(schema["required"])

    # Reject unknown properties.
    unknown_properties = set(properties) - allowed_properties

    if unknown_properties:
        raise NodeValidationError(
            f"Unknown properties for {node_type}: "
            f"{', '.join(sorted(unknown_properties))}"
        )

    # Check required properties during node creation.
    if not partial:
        missing_properties = required_properties - set(properties)

        if missing_properties:
            raise NodeValidationError(
                f"Missing required properties for {node_type}: "
                f"{', '.join(sorted(missing_properties))}"
            )

    # Validate property values and data types.
    for name, value in properties.items():

        # Null is allowed only for optional properties.
        if value is None:
            if name in required_properties:
                raise NodeValidationError(
                    f"Property '{name}' cannot be null."
                )
            continue

        # Validate text properties.
        if name in TEXT_PROPERTIES:
            if not isinstance(value, str):
                raise NodeValidationError(
                    f"Property '{name}' must be a string."
                )

            if not value.strip() and name in required_properties:
                raise NodeValidationError(
                    f"Property '{name}' cannot be empty."
                )

        # Validate integer properties.
        elif name in INTEGER_PROPERTIES:
            if isinstance(value, bool) or not isinstance(value, int):
                raise NodeValidationError(
                    f"Property '{name}' must be an integer."
                )

        # Validate numeric properties.
        elif name in NUMERIC_PROPERTIES:
            if (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(value)
            ):
                raise NodeValidationError(
                    f"Property '{name}' must be a finite number."
                )

    # Validate VLAN ID range.
    if "vlan_id" in properties and properties["vlan_id"] is not None:
        vlan_id = properties["vlan_id"]

        if isinstance(vlan_id, int) and not isinstance(vlan_id, bool):
            if not 1 <= vlan_id <= 4094:
                raise NodeValidationError(
                    "vlan_id must be between 1 and 4094."
                )

    # Validate prefix length range.
    if "prefix_length" in properties and properties["prefix_length"] is not None:
        prefix_length = properties["prefix_length"]

        if isinstance(prefix_length, int) and not isinstance(prefix_length, bool):
            if not 0 <= prefix_length <= 128:
                raise NodeValidationError(
                    "prefix_length must be between 0 and 128."
                )

    # Validate bandwidth.
    if "bandwidth" in properties and properties["bandwidth"] is not None:
        bandwidth = properties["bandwidth"]

        if isinstance(bandwidth, Real) and not isinstance(bandwidth, bool):
            if math.isfinite(bandwidth) and bandwidth <= 0:
                raise NodeValidationError(
                    "bandwidth must be greater than zero."
                )

            # Validate and normalize MAC addresses.
    for property_name in ("mac_address",):
        if property_name in properties and properties[property_name] is not None:
            validate_mac_address(
                properties[property_name],
                property_name
            )

            properties[property_name] = properties[property_name].upper()

    # Validate IP addresses.
    for property_name in ("ip_address", "management_ip"):
        if property_name in properties and properties[property_name] is not None:
            validate_ip_address(
                properties[property_name],
                property_name
            )

    # Validate IP subnet properties.
    if node_type == "IPSubnet":
        validate_subnet(properties)


    # Validate equipment subtype.
    if node_type == "Equipment":
        if device_type is None and not partial:
            raise NodeValidationError(
                "Equipment requires a device_type."
            )

        if device_type is not None:
            if device_type not in EQUIPMENT_DEVICE_TYPES:
                raise NodeValidationError(
                    f"Unsupported equipment device_type: {device_type}"
                )

    # Validate accepted status values.
    if "status" in properties and properties["status"] is not None:
        if properties["status"] not in STATUS_VALUES:
            raise NodeValidationError(
                f"Invalid status: {properties['status']}"
            )

    # Validate network type.
    if "network_type" in properties and properties["network_type"] is not None:
        if properties["network_type"] not in NETWORK_TYPES:
            raise NodeValidationError(
                f"Invalid network_type: {properties['network_type']}"
            )

    # Validate service type.
    if node_type == "Service" and "type" in properties:
        if properties["type"] not in SERVICE_TYPES:
            raise NodeValidationError(
                f"Invalid service type: {properties['type']}"
            )

    # Validate service criticality.
    if "criticality" in properties and properties["criticality"] is not None:
        if properties["criticality"] not in SERVICE_CRITICALITY_VALUES:
            raise NodeValidationError(
                f"Invalid criticality: {properties['criticality']}"
            )

    return True
