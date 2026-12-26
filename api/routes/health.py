
from flask import Blueprint, jsonify

# Create a Blueprint for health-related routes.
health_bp = Blueprint('health', __name__)


# Check if the API is running.
@health_bp.route('/api/v1/health', methods=['GET'])
def health():
    return jsonify({
        "status": "success",
        "message": "NetworkScope API is running",
        "version": "1.0"
    }), 200
