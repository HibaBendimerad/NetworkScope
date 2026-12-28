

# NetworkScope — Graph Data Model

## 1. Purpose

This document defines the initial Neo4j graph data model for NetworkScope: node types, properties, relationships, directions, integrity constraints, and deletion policies.

The model is extensible. Additional node and relationship types may be introduced when required.

## 2. Node types

The initial business model contains eight node types.

| Node label | Properties |
|---|---|
| `Site` | `id`, `name`, `location`, `address`, `description` |
| `Equipment` | `id`, `name`, `vendor`, `model`, `serial_number`, `mac_address`, `management_ip`, `status`, `description` |
| `NetworkInterface` | `id`, `name`, `ip_address`, `mac_address`, `bandwidth`, `status` |
| `Network` | `id`, `name`, `network_type`, `description` |
| `VLAN` | `id`, `vlan_id`, `name`, `description` |
| `IPSubnet` | `id`, `network_address`, `prefix_length`, `subnet_mask`, `description` |
| `Service` | `id`, `name`, `type`, `criticality`, `status`, `description` |
| `Application` | `id`, `name`, `version`, `status`, `description` |

All business nodes carry the common `Entity` label.

### 2.1 Equipment subtypes

Every equipment node must have:
- The common `Equipment` label.
- At least one specific device-type label.

Examples:

- `:Entity:Equipment:Router`
- `:Entity:Equipment:Switch`
- `:Entity:Equipment:Firewall`
- `:Entity:Equipment:AccessPoint`

The specific device type is represented by a label, not by a `type` property.

### 2.2 Mandatory properties

| Node | Mandatory properties |
|---|---|
| Site | `id`, `name`, `location` |
| Equipment | `id`, `name`, `vendor`, `model`, `mac_address` |
| NetworkInterface | `id`, `name`, `mac_address`, `status` |
| Network | `id`, `name`, `network_type` |
| VLAN | `id`, `vlan_id`, `name` |
| IPSubnet | `id`, `network_address`, `prefix_length` |
| Service | `id`, `name`, `type`, `criticality`, `status` |
| Application | `id`, `name`, `status` |

Other properties are optional unless a more specific rule is defined below.

## 3. Relationship types

The model contains ten business relationship types.

| Relationship | Direction | Meaning |
|---|---|---|
| `CONNECTED_TO` | NetworkInterface → NetworkInterface | Connects two interfaces |
| `BELONGS_TO` | NetworkInterface → VLAN | Associates an interface with a VLAN |
| `BELONGS_TO` | VLAN → Network | Associates a VLAN with a network |
| `CONTAINS` | Network → IPSubnet | A network contains a subnet |
| `HOSTS` | Equipment → Service | Equipment hosts a service |
| `USES` | Application → Service | Application uses a service |
| `DEPENDS_ON` | Service → Service | Service depends on another service |
| `LOCATED_AT` | Equipment → Site | Equipment is located at a site |
| `HAS_INTERFACE` | Equipment → NetworkInterface | Equipment owns an interface |
| `ASSIGNED_TO` | NetworkInterface → IPSubnet | Interface IP belongs to a subnet |

`BELONGS_TO` is intentionally reused for two different source/destination node combinations.

## 4. Relationship properties

Every relationship has a mandatory UUID property named `id`.

### 4.1 CONNECTED_TO

| Property | Type | Rule |
|---|---|---|
| `id` | UUID string | Mandatory, globally unique |
| `bandwidth` | Numeric | Mandatory, greater than 0, Mbps |
| `latency` | Numeric | Mandatory, greater than or equal to 0, ms |
| `status` | String | Mandatory; accepted values defined below |
| `type` | String | Mandatory; accepted values defined below |
| `cost` | Numeric | Mandatory, greater than or equal to 0, DZD |

`cost` means the one-time physical connection installation cost. Recurring maintenance costs are excluded from the current scope.

A physical bidirectional connection is represented by one relationship, not two opposite relationships.

To obtain a deterministic stored direction, the interface with the lexicographically smaller UUID is the source. The Flask API must normalize the endpoints before creating the relationship.

Multiple distinct connections between the same two interfaces are allowed when they have different relationship IDs.

### 4.2 DEPENDS_ON

| Property | Type | Rule |
|---|---|---|
| `id` | UUID string | Mandatory, globally unique |
| `dependency_type` | String | Mandatory |

Accepted `dependency_type` values:
- `mandatory`
- `optional`
- `conditional`

### 4.3 Other relationships

All other business relationships have only the mandatory `id` property.

## 5. Direction convention

Relationship direction follows the logical meaning of the relationship.

For example:

`(Equipment)-[:LOCATED_AT]->(Site)`

means that the equipment is located at the site.

Relationship direction does not necessarily represent network packet flow.

`CONNECTED_TO` is the exception: its stored direction is determined by the sorted interface UUIDs and represents a bidirectional connection.

## 6. Identifiers and global uniqueness

All node and relationship IDs must:

- Be UUIDs generated automatically by Flask.
- Be non-empty strings.
- Be globally unique across the entire database.
- Remain immutable after creation.
- Never be reused after deletion.

### 6.1 Global ID registry

A shared internal ID registry guarantees uniqueness across nodes and relationships.

Each registry entry contains:
- `id`: the UUID being registered.
- `entity_kind`: either `node` or `relationship`.

The registry has a uniqueness constraint on `id`.

A node or relationship must be created in the same Neo4j transaction as its registry entry. If either operation fails, the entire transaction must roll back.

Registry entries are permanent and must never be deleted, even when the associated node or relationship is deleted.

The registry is an internal technical mechanism, not a business node type, and should not appear in the user-facing network visualization.

## 7. Accepted values

### 7.1 Status

For `Equipment.status`, `NetworkInterface.status`, `Service.status`, `Application.status`, and `CONNECTED_TO.status`:

- `active`
- `inactive`
- `maintenance`
- `failed`

The property is optional on Equipment, but mandatory on the other listed elements.

### 7.2 Connection type

For `CONNECTED_TO.type`:

- `fiber`
- `ethernet`
- `wireless`
- `other`

### 7.3 Service criticality

For `Service.criticality`:

- `low`
- `medium`
- `high`
- `critical`

### 7.4 Service dependency type

For `DEPENDS_ON.dependency_type`:

- `mandatory`
- `optional`
- `conditional`

### 7.5 Network type

For `Network.network_type`:

- `LAN`
- `WAN`
- `WLAN`
- `MAN`
- `VPN`

### 7.6 Service type

For `Service.type`:

- `DNS`
- `DHCP`
- `HTTP`
- `HTTPS`
- `SSH`
- `FTP`
- `EMAIL`
- `DATABASE`
- `OTHER`

## 8. Data validation rules

### 8.1 General rules

- IDs must be valid, non-empty UUID strings.
- Names and mandatory text properties must not be empty or whitespace-only.
- Numeric properties must use numeric values, not strings.
- `IPSubnet.prefix_length` must be an integer.
- Properties with predefined vocabularies must use the accepted values defined in this document.

### 8.2 MAC addresses

`Equipment.mac_address` and `NetworkInterface.mac_address` are mandatory.

MAC addresses must be valid 48-bit addresses and stored in normalized uppercase hexadecimal notation with colon separators.

Example: `AA:BB:CC:DD:EE:FF`

Interface MAC addresses must be globally unique across all NetworkInterface nodes.

An equipment MAC address may be equal to one of its interface MAC addresses.

### 8.3 Equipment properties

- `vendor` and `model` are mandatory, non-empty strings.
- `serial_number` is optional but must be non-empty when provided and unique across Equipment nodes.
- `management_ip` is optional and must be a valid IPv4 or IPv6 address.
- If provided, `management_ip` must match the IP address of one of the equipment's interfaces.
- Equipment names may be duplicated, including within the same Site.

### 8.4 IP addresses and subnets

`NetworkInterface.ip_address` is optional and supports IPv4 and IPv6.

If an interface has an IP address:
- It must have exactly one `ASSIGNED_TO` relationship.
- Its IP address must belong to the assigned subnet.
- Its IP version must match the subnet's IP version.
- IPv4 network and broadcast addresses cannot be assigned to ordinary host interfaces.

If an interface has no IP address, it must have no `ASSIGNED_TO` relationship.

Only one IP address per interface is supported in the current model.

`IPSubnet.network_address` must be a valid network address consistent with `prefix_length`.

Prefix length:
- IPv4: 0–32.
- IPv6: 0–128.

`subnet_mask` is optional, must match the IPv4 prefix length when provided, and must be absent for IPv6.

IP addresses must be globally unique across the NetworkScope database.

### 8.5 VLAN identifiers

`VLAN.vlan_id` must be an integer from 1 to 4094 inclusive.

It must be unique within its Network. Different Networks may reuse the same VLAN ID.

VLAN names may be duplicated, including within the same Network.

### 8.6 Bandwidth and latency

- `CONNECTED_TO.bandwidth`: numeric, greater than zero, in Mbps.
- `CONNECTED_TO.latency`: numeric, greater than or equal to zero, in milliseconds.
- `NetworkInterface.bandwidth`: optional numeric value, greater than zero when provided.

## 9. Relationship cardinalities and integrity

### 9.1 Equipment and Site

- Every Equipment must be located at exactly one Site.
- A Site may contain multiple Equipment nodes.
- Equipment must be relocated or deleted before its Site can be deleted.

### 9.2 Equipment and NetworkInterface

- Every NetworkInterface belongs to exactly one Equipment.
- Equipment may have multiple interfaces.
- An interface cannot belong to two Equipment nodes simultaneously.

### 9.3 CONNECTED_TO

- A connection links two different interfaces.
- Self-connections are forbidden.
- The two interfaces must belong to different Equipment nodes.
- An interface may have multiple connections.
- Multiple distinct connections between the same pair are allowed if their IDs differ.

### 9.4 NetworkInterface and VLAN

- An interface may belong to zero or multiple VLANs.
- A VLAN may contain multiple interfaces.
- Duplicate associations between the same interface and VLAN are forbidden.

### 9.5 VLAN and Network

- Every VLAN belongs to exactly one Network.
- A Network may contain multiple VLANs.
- A VLAN cannot belong to two Networks.
- Duplicate associations are forbidden.

### 9.6 Network and IPSubnet

- Every IPSubnet belongs to exactly one Network.
- A Network may contain multiple IPSubnets.
- An IPSubnet cannot belong to two Networks.
- Duplicate associations are forbidden.

### 9.7 NetworkInterface and IPSubnet

- An interface may be assigned to at most one subnet.
- An interface without an IP address must not have an `ASSIGNED_TO` relationship.
- An interface with an IP address must have exactly one.
- Duplicate assignments are forbidden.

### 9.8 Equipment and Service

- Equipment may host multiple Services.
- A Service may be hosted by multiple Equipment.
- Every Service must be hosted by at least one Equipment.
- Duplicate `HOSTS` relationships between the same pair are forbidden.

### 9.9 Application and Service

- An Application may use multiple Services.
- A Service may be used by multiple Applications.
- An Application may use zero Services.
- A Service does not have to be used by an Application.
- Duplicate `USES` relationships between the same pair are forbidden.

### 9.10 Service dependencies

- A Service may depend on multiple Services.
- A Service may be a dependency for multiple Services.
- Self-dependencies are forbidden.
- Circular dependencies are forbidden: the dependency graph must be a directed acyclic graph (DAG).
- Multiple `DEPENDS_ON` relationships between the same ordered pair are allowed when their IDs differ.

## 10. Cross-node consistency rules

The following rules must be checked when creating or updating graph data:

1. If an interface belongs to a VLAN and is assigned to a subnet, the VLAN's Network and the subnet's Network must be the same.
2. An Equipment management IP, when provided, must match one of its interface IP addresses.
3. An interface IP must belong to its assigned subnet and have the same IP version.
4. Interface IP addresses must be globally unique.
5. Interface MAC addresses must be globally unique.
6. Equipment serial numbers must be unique when provided.
7. The Service dependency graph must not contain cycles.

## 11. Deletion policies

All deletion operations must be transactional and must not cause unintended cascading deletion.

| Element | Deletion policy |
|---|---|
| Site | Cannot be deleted while Equipment remains located there. Relocate or explicitly delete the Equipment first. |
| Equipment | Remove its relationships and handle its interfaces and hosted Services according to their own policies before deletion. |
| NetworkInterface | Remove `CONNECTED_TO`, interface-to-VLAN `BELONGS_TO`, `ASSIGNED_TO`, and `HAS_INTERFACE` relationships, then delete the interface. |
| VLAN | Remove its interface associations and its Network association, then delete the VLAN. |
| Network | Cannot be deleted while it still contains VLANs or IPSubnets. |
| IPSubnet | Remove `ASSIGNED_TO` and `CONTAINS` relationships, then delete the subnet. |
| Service | Remove its `HOSTS`, `USES`, and connected `DEPENDS_ON` relationships, then delete the Service. |
| Application | Remove its `USES` relationships, then delete the Application. |
| Relationship | May be deleted independently without deleting its endpoint nodes, provided graph integrity is preserved. |

Deleting a node or relationship must never delete its ID registry entry.

Required relationships and cardinalities must be preserved by validating the resulting graph within the deletion transaction.

## 12. Reassignment policies

Reassignment preserves the UUID of the node being reassigned but creates a new UUID for the replacement relationship.

Examples:

- Moving Equipment to another Site: replace `LOCATED_AT`.
- Moving an interface to another Equipment: replace `HAS_INTERFACE`.
- Moving a VLAN to another Network: replace its Network `BELONGS_TO`.
- Moving an IPSubnet to another Network: replace `CONTAINS`.
- Changing a Service dependency: replace `DEPENDS_ON` and check for cycles.
- Moving an interface from one VLAN to another: replace the relevant interface-to-VLAN `BELONGS_TO`; preserve other VLAN associations.
- Assigning an interface to a different subnet: replace `ASSIGNED_TO` and update its IP address so that it is valid in the new subnet.

Each reassignment must be performed in one atomic transaction.

## 13. Technical enforcement

Neo4j constraints and indexes should enforce the rules they support, including:

- Global uniqueness of IDs through the shared ID registry.
- Uniqueness of applicable node properties.
- Required property existence and property types where supported.
- Appropriate indexes for frequently queried properties.

The Flask API must enforce rules that cannot be guaranteed by standard Neo4j constraints alone, including:

- Correct equipment subtype labels.
- Relationship endpoint types and cardinalities.
- VLAN ID uniqueness within a Network.
- IP address validity, subnet membership, and global uniqueness.
- Cross-node consistency.
- Dependency cycle prevention.
- Duplicate relationship prevention where required.
- Deletion and reassignment policies.

The exact constraint syntax and capabilities must be verified against the installed Neo4j Enterprise version before implementation.

## 14. Architecture responsibilities

- **Laravel:** authentication and application-level coordination.
- **Flask API:** UUID generation, graph business rules, validation, and Cypher operations.
- **Neo4j:** graph storage, indexes, constraints, and graph queries.
- **React/Cytoscape.js:** user interface and graph visualization.

The internal ID registry is not displayed as a business element in the network visualization.

## 15. Future extensions

The initial model is not exhaustive. New node types, relationship types, properties, and validation rules may be added when required by NetworkScope functionality.

Any extension must be documented and validated before implementation.

