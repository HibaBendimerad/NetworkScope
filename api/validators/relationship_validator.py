
"""
Validation functions for NetworkScope relationships.
"""

import math
from numbers import Real

from validators.schema import (
    RELATIONSHIP_SCHEMAS,
    STATUS_VALUES,
    CONNECTION_TYPES,
    DEPENDENCY_TYPES,
)


class RelationshipValidationError(ValueError):
    """Raised when relationship data violates the graph model."""


def validate_relationship(
    relationship_type,
    source_type,
    target_type,
    properties=None,
    source_id=None,
    target_id=None,
    partial=False
):
    """
    Validate relationship type, endpoint direction and properties.

    partial=False: validate a new relationship.
    partial=True: validate a partial relationship update.
    """

    # Validate relationship type.
    if relationship_type not in RELATIONSHIP_SCHEMAS:
        raise RelationshipValidationError(
            f"Unsupported relationship type: {relationship_type}"
        )

    schema = RELATIONSHIP_SCHEMAS[relationship_type]

    # Validate endpoint direction.
    valid_directions = schema["directions"]

    if (source_type, target_type) not in valid_directions:
        raise RelationshipValidationError(
            f"Invalid direction for {relationship_type}: "
            f"{source_type} -> {target_type}"
        )

    # Validate properties object.
    if properties is None:
        properties = {}

    if not isinstance(properties, dict):
        raise RelationshipValidationError(
            "Relationship properties must be a JSON object."
        )

    allowed_properties = set(schema["properties"])
    required_properties = set(schema["required"])

    # Reject unknown properties.
    unknown_properties = set(properties) - allowed_properties

    if unknown_properties:
        raise RelationshipValidationError(
            f"Unknown properties for {relationship_type}: "
            f"{', '.join(sorted(unknown_properties))}"
        )

    # Check mandatory properties during creation.
    if not partial:
        missing_properties = required_properties - set(properties)

        if missing_properties:
            raise RelationshipValidationError(
                f"Missing required properties for {relationship_type}: "
                f"{', '.join(sorted(missing_properties))}"
            )

    # Validate individual property values.
    for name, value in properties.items():

        if value is None:
            raise RelationshipValidationError(
                f"Relationship property '{name}' cannot be null."
            )

        if name in {"bandwidth", "latency", "cost"}:
            if (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(value)
            ):
                raise RelationshipValidationError(
                    f"Property '{name}' must be a finite number."
                )

            if name == "bandwidth" and value <= 0:
                raise RelationshipValidationError(
                    "bandwidth must be greater than zero."
                )

            if name in {"latency", "cost"} and value < 0:
                raise RelationshipValidationError(
                    f"{name} must be greater than or equal to zero."
                )

        elif name == "status":
            if not isinstance(value, str) or value not in STATUS_VALUES:
                raise RelationshipValidationError(
                    f"Invalid connection status: {value}"
                )

        elif name == "type":
            if not isinstance(value, str) or value not in CONNECTION_TYPES:
                raise RelationshipValidationError(
                    f"Invalid connection type: {value}"
                )

        elif name == "dependency_type":
            if not isinstance(value, str) or value not in DEPENDENCY_TYPES:
                raise RelationshipValidationError(
                    f"Invalid dependency_type: {value}"
                )

    # Reject self-connections and self-dependencies.
    if relationship_type in {"CONNECTED_TO", "DEPENDS_ON"}:
        if source_id is not None and target_id is not None:
            if source_id == target_id:
                raise RelationshipValidationError(
                    f"{relationship_type} cannot connect a node to itself."
                )

    # CONNECTED_TO uses a normalized UUID direction.
    if (
        relationship_type == "CONNECTED_TO"
        and source_id is not None
        and target_id is not None
    ):
        if source_id > target_id:
            raise RelationshipValidationError(
                "CONNECTED_TO source_id must be lexicographically "
                "smaller than target_id."
            )

    return True
