
from flask import Blueprint, jsonify, request

from database.operations import (
    create_node,
    delete_node,
    get_node,
    list_nodes,
    update_node,
)

from database.exceptions import (
    ValidationError,
    NotFoundError,
    ConflictError,
    DatabaseError,
)


# Blueprint for equipment-related API routes.
equipment_bp = Blueprint("equipment", __name__)


# ---------------------------------------------------------
# Helper functions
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


def get_equipment_or_raise(equipment_id):
    """Retrieve a node and ensure that it is an Equipment."""

    equipment = get_node(equipment_id)

    if equipment["node_type"] != "Equipment":
        raise NotFoundError("Equipment not found.")

    return equipment


# ---------------------------------------------------------
# GET /api/v1/equipment
# Retrieve all equipment with pagination.
# ---------------------------------------------------------

@equipment_bp.route("/api/v1/equipment", methods=["GET"])
def get_equipments():

    try:
        page = request.args.get("page", default="1")
        page_size = request.args.get("page_size", default="20")

        try:
            page = int(page)
            page_size = int(page_size)
        except (TypeError, ValueError):
            raise ValidationError(
                "page and page_size must be integers."
            )

        result = list_nodes(
            label="Equipment",
            page=page,
            page_size=page_size,
        )

        return jsonify({
            "status": "success",
            "data": result["items"],
            "pagination": result["pagination"],
        }), 200

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ) as exc:
        return error_response(exc)


# ---------------------------------------------------------
# GET /api/v1/equipment/<equipment_id>
# Retrieve one equipment by UUID.
# ---------------------------------------------------------

@equipment_bp.route(
    "/api/v1/equipment/<string:equipment_id>",
    methods=["GET"],
)
def get_equipment(equipment_id):

    try:
        equipment = get_equipment_or_raise(equipment_id)

        return jsonify({
            "status": "success",
            "data": equipment,
        }), 200

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ) as exc:
        return error_response(exc)


# ---------------------------------------------------------
# POST /api/v1/equipment
# Create a new equipment with its mandatory Site relation.
# ---------------------------------------------------------

@equipment_bp.route("/api/v1/equipment", methods=["POST"])
def add_equipment():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "A valid JSON object is required.",
        }), 400

    allowed_fields = {
        "properties",
        "device_type",
        "site_id",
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

    properties = data.get("properties")
    device_type = data.get("device_type")
    site_id = data.get("site_id")

    if not isinstance(properties, dict):
        return jsonify({
            "status": "error",
            "message": "properties must be a JSON object.",
        }), 400

    if not isinstance(device_type, str):
        return jsonify({
            "status": "error",
            "message": "device_type is required.",
        }), 400

    if not isinstance(site_id, str) or not site_id.strip():
        return jsonify({
            "status": "error",
            "message": "site_id is required.",
        }), 400

    try:
        result = create_node(
            node_type="Equipment",
            properties=properties,
            device_type=device_type,
            initial_relationships=[
                {
                    "type": "LOCATED_AT",
                    "source": "new_node",
                    "target": site_id,
                }
            ],
        )

        return jsonify({
            "status": "success",
            "data": result["node"],
            "created_relationships": result["created_relationships"],
        }), 201

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ) as exc:
        return error_response(exc)


# ---------------------------------------------------------
# PUT /api/v1/equipment/<equipment_id>
# Partially update an equipment.
# ---------------------------------------------------------

@equipment_bp.route(
    "/api/v1/equipment/<string:equipment_id>",
    methods=["PUT"],
)
def update_equipment(equipment_id):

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
        get_equipment_or_raise(equipment_id)

        updated_equipment = update_node(
            equipment_id,
            properties,
        )

        return jsonify({
            "status": "success",
            "data": updated_equipment,
        }), 200

    except (
        ValidationError,
        NotFoundError,
        ConflictError,
        DatabaseError,
    ) as exc:
        return error_response(exc)


# ---------------------------------------------------------
# DELETE /api/v1/equipment/<equipment_id>
# Delete an equipment while preserving graph integrity.
# ---------------------------------------------------------

@equipment_bp.route(
    "/api/v1/equipment/<string:equipment_id>",
    methods=["DELETE"],
)
def delete_equipment(equipment_id):

    try:
        get_equipment_or_raise(equipment_id)

        result = delete_node(equipment_id)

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
