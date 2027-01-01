"""
Central schema definitions for the NetworkScope graph model.

This module describes allowed node types, relationship types,
properties, and accepted values.
"""

# Business node types and their properties.
# The "id" property is generated internally by the application.
NODE_SCHEMAS = {
    "Site": {
        "properties": [
            "name", "location", "address", "description"
        ],
        "required": [
            "name", "location"
        ]
    },

    "Equipment": {
        "properties": [
            "name", "vendor", "model", "serial_number",
            "mac_address", "management_ip", "status", "description"
        ],
        "required": [
            "name", "vendor", "model", "mac_address"
        ],
        "device_types": [
            "Router", "Switch", "Firewall", "AccessPoint"
        ]
    },

    "NetworkInterface": {
        "properties": [
            "name", "ip_address", "mac_address", "bandwidth", "status"
        ],
        "required": [
            "name", "mac_address", "status"
        ]
    },

    "Network": {
        "properties": [
            "name", "network_type", "description"
        ],
        "required": [
            "name", "network_type"
        ]
    },

    "VLAN": {
        "properties": [
            "vlan_id", "name", "description"
        ],
        "required": [
            "vlan_id", "name"
        ]
    },

    "IPSubnet": {
        "properties": [
            "network_address", "prefix_length",
            "subnet_mask", "description"
        ],
        "required": [
            "network_address", "prefix_length"
        ]
    },

    "Service": {
        "properties": [
            "name", "type", "criticality", "status", "description"
        ],
        "required": [
            "name", "type", "criticality", "status"
        ]
    },

    "Application": {
        "properties": [
            "name", "version", "status", "description"
        ],
        "required": [
            "name", "status"
        ]
    }
}


# Supported equipment subtype labels.
EQUIPMENT_DEVICE_TYPES = [
    "Router",
    "Switch",
    "Firewall",
    "AccessPoint"
]


# Relationship types and their allowed endpoint directions.
# BELONGS_TO has two valid endpoint combinations.
RELATIONSHIP_SCHEMAS = {
    "CONNECTED_TO": {
        "directions": [
            ("NetworkInterface", "NetworkInterface")
        ],
        "properties": [
            "bandwidth", "latency", "status", "type", "cost"
        ],
        "required": [
            "bandwidth", "latency", "status", "type", "cost"
        ]
    },

    "BELONGS_TO": {
        "directions": [
            ("NetworkInterface", "VLAN"),
            ("VLAN", "Network")
        ],
        "properties": [],
        "required": []
    },

    "CONTAINS": {
        "directions": [
            ("Network", "IPSubnet")
        ],
        "properties": [],
        "required": []
    },

    "HOSTS": {
        "directions": [
            ("Equipment", "Service")
        ],
        "properties": [],
        "required": []
    },

    "USES": {
        "directions": [
            ("Application", "Service")
        ],
        "properties": [],
        "required": []
    },

    "DEPENDS_ON": {
        "directions": [
            ("Service", "Service")
        ],
        "properties": [
            "dependency_type"
        ],
        "required": [
            "dependency_type"
        ]
    },

    "LOCATED_AT": {
        "directions": [
            ("Equipment", "Site")
        ],
        "properties": [],
        "required": []
    },

    "HAS_INTERFACE": {
        "directions": [
            ("Equipment", "NetworkInterface")
        ],
        "properties": [],
        "required": []
    },

    "ASSIGNED_TO": {
        "directions": [
            ("NetworkInterface", "IPSubnet")
        ],
        "properties": [],
        "required": []
    }
}


# Accepted status values.
STATUS_VALUES = [
    "active",
    "inactive",
    "maintenance",
    "failed"
]


# Accepted network types.
NETWORK_TYPES = [
    "LAN",
    "WAN",
    "WLAN",
    "MAN",
    "VPN"
]


# Accepted service types.
SERVICE_TYPES = [
    "DNS",
    "DHCP",
    "HTTP",
    "HTTPS",
    "SSH",
    "FTP",
    "EMAIL",
    "DATABASE",
    "OTHER"
]


# Accepted service criticality levels.
SERVICE_CRITICALITY_VALUES = [
    "low",
    "medium",
    "high",
    "critical"
]


# Accepted connection types.
CONNECTION_TYPES = [
    "fiber",
    "ethernet",
    "wireless",
    "other"
]


# Accepted service dependency types.
DEPENDENCY_TYPES = [
    "mandatory",
    "optional",
    "conditional"
]


# Common UUID property name.
ID_PROPERTY = "id"
