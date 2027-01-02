
from flask import Blueprint, jsonify, request

from database.operations import (
    create_relationship,
    update_relationship,
    delete_relationship,
)

from database.exceptions import (
    ValidationError,
    NotFoundError,
    ConflictError,
    DatabaseError,
)


# Blueprint for relationship-related API routes.
relationships_bp = Blueprint("relationships", __name__)


# ---------------------------------------------------------
# Helper function
# ---------------------------------------------------------

def error_response(error):
    """Convert database exceptions into consistent HTTP responses."""

    if isinstance(error, ValidationError):
        status_code = 400

    elif isinstance(error, NotFoundError):
        status_code = 404

    elif isinstance(error, ConflictError):
        status_code = 409

    elif isinstance(error, DatabaseError):
        status_code = 500

    else:
        status_code = 500

    return jsonify({
        "status": "error",
        "message": str(error),
    }), status_code


# ---------------------------------------------------------
# POST /api/v1/relationships
# Create a relationship between two existing nodes.
# ---------------------------------------------------------

@relationships_bp.route("/api/v1/relationships", methods=["POST"])
def add_relationship():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "A valid JSON object is required.",
        }), 400

    allowed_fields = {
        "type",
        "source_id",
        "target_id",
        "properties",
    }

    unknown_fields = set(data) - allowed_fields

    if unknown_fields:
        return jsonify({
            "status": "error",
            "message": (
                "Unsupported request fields: "
                + ", ".join(sorted(unknown_fields))
            ),
        }), 400

    relationship_type = data.get("type")

    if isinstance(relationship_type, str):
        relationship_type = relationship_type.strip()


    source_id = data.get("source_id")
    target_id = data.get("target_id")

    if isinstance(source_id, str):
      source_id = source_id.strip()

    if isinstance(target_id, str):
      target_id = target_id.strip()

    properties = data.get("properties", {})

    if not isinstance(relationship_type, str) or not relationship_type.strip():
        return jsonify({
            "status": "error",
            "message": "type is required and must be a string.",
        }), 400

    if not isinstance(source_id, str) or not source_id.strip():
        return jsonify({
            "status": "error",
            "message": "source_id is required.",
        }), 400

    if not isinstance(target_id, str) or not target_id.strip():
        return jsonify({
            "status": "error",
            "message": "target_id is required.",
        }), 400

    if not isinstance(properties, dict):
        return jsonify({
            "status": "error",
            "message": "properties must be a JSON object.",
        }), 400

    try:
        result = create_relationship(
            relationship_type=relationship_type,
            source_id=source_id,
            target_id=target_id,
            properties=properties,
        )

        return jsonify({
            "status": "success",
            "data": result,
        }), 201

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ) as exc:
        return error_response(exc)


# ---------------------------------------------------------
# PUT /api/v1/relationships/<relationship_id>
# Partially update relationship properties.
# ---------------------------------------------------------

@relationships_bp.route(
    "/api/v1/relationships/<string:relationship_id>",
    methods=["PUT"],
)
def edit_relationship(relationship_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "A valid JSON object is required.",
        }), 400

    if set(data) != {"properties"}:
        return jsonify({
            "status": "error",
            "message": (
                "The request must contain only a properties object."
            ),
        }), 400

    properties = data["properties"]

    if not isinstance(properties, dict) or not properties:
        return jsonify({
            "status": "error",
            "message": (
                "properties must be a non-empty JSON object."
            ),
        }), 400

    try:
        result = update_relationship(
            relationship_id=relationship_id,
            properties=properties,
        )

        return jsonify({
            "status": "success",
            "data": result,
        }), 200

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ) as exc:
        return error_response(exc)


# ---------------------------------------------------------
# DELETE /api/v1/relationships/<relationship_id>
# Delete a relationship while preserving graph integrity.
# ---------------------------------------------------------

@relationships_bp.route(
    "/api/v1/relationships/<string:relationship_id>",
    methods=["DELETE"],
)
def remove_relationship(relationship_id):

    try:
        result = delete_relationship(relationship_id)

        return jsonify({
            "status": "success",
            "data": result,
        }), 200

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ) as exc:
        return error_response(exc)
