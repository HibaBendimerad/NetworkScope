from flask import Flask, jsonify

# Import the application routes.
from routes.health import health_bp
from routes.equipment import equipment_bp


# Create the Flask application.
app = Flask(__name__)


# Register application routes.
app.register_blueprint(health_bp)
app.register_blueprint(equipment_bp)


# API welcome route.
@app.route('/', methods=['GET'])
def home():
    return jsonify({
        "message": "Welcome to NetworkScope API",
        "status": "success"
    }), 200


# Start the Flask development server.
if __name__ == '__main__':
    app.run(debug=True, port=5000)
