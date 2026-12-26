from flask import Blueprint, jsonify, request

# Create a Blueprint for equipment-related routes.
equipment_bp = Blueprint('equipment', __name__)

# Temporary equipment data.
# This data will later be replaced by Neo4j queries.
equipments = [
    {
        "id": 1,
        "name": "Router-Oran",
        "status": "active",
        "ip": "192.168.1.1",
        "model": "Cisco ISR"
    },
    {
        "id": 2,
        "name": "Switch-Alger",
        "status": "active",
        "ip": "192.168.1.2",
        "model": "Cisco Catalyst"
    },
    {
        "id": 3,
        "name": "Server-Oran",
        "status": "active",
        "ip": "192.168.1.10",
        "model": "Dell PowerEdge"
    }
]


# Get all equipment.
@equipment_bp.route('/api/v1/equipment', methods=['GET'])
def get_equipments():
    return jsonify(equipments), 200


# Get one equipment by its ID.
@equipment_bp.route('/api/v1/equipment/<int:equipment_id>', methods=['GET'])
def get_equipment(equipment_id):
    for equipment in equipments:
        if equipment["id"] == equipment_id:
            return jsonify(equipment), 200

    return jsonify({
        "status": "error",
        "message": "Equipment not found"
    }), 404


# Add a new equipment.
@equipment_bp.route('/api/v1/equipment', methods=['POST'])
def add_equipment():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "A valid JSON object is required"
        }), 400

    required_fields = ["name", "status", "ip", "model"]

    for field in required_fields:
        if field not in data or not isinstance(data[field], str) or not data[field].strip():
            return jsonify({
                "status": "error",
                "message": f"Missing or invalid field: {field}"
            }), 400

    new_equipment = {
        "id": max([equipment["id"] for equipment in equipments], default=0) + 1,
        "name": data["name"],
        "status": data["status"],
        "ip": data["ip"],
        "model": data["model"]
    }

    equipments.append(new_equipment)

    return jsonify(new_equipment), 201


# Update an existing equipment.
@equipment_bp.route('/api/v1/equipment/<int:equipment_id>', methods=['PUT'])
def update_equipment(equipment_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "A valid JSON object is required"
        }), 400

    for equipment in equipments:
        if equipment["id"] == equipment_id:

            for field in ["name", "status", "ip", "model"]:
                if field in data:
                    if not isinstance(data[field], str) or not data[field].strip():
                        return jsonify({
                            "status": "error",
                            "message": f"Invalid field: {field}"
                        }), 400

            for field in ["name", "status", "ip", "model"]:
                if field in data:
                    equipment[field] = data[field]

            return jsonify(equipment), 200

    return jsonify({
        "status": "error",
        "message": "Equipment not found"
    }), 404


# Delete an equipment.
@equipment_bp.route('/api/v1/equipment/<int:equipment_id>', methods=['DELETE'])
def delete_equipment(equipment_id):
    for equipment in equipments:
        if equipment["id"] == equipment_id:
            equipments.remove(equipment)

            return jsonify({
                "status": "success",
                "message": "Equipment deleted successfully"
            }), 200

    return jsonify({
        "status": "error",
        "message": "Equipment not found"
    }), 404

