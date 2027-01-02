from flask import Flask, jsonify

# Import the application routes.
from routes.health import health_bp
from routes.equipment import equipment_bp
from routes.relationships import relationships_bp
from dotenv import load_dotenv

# Create the Flask application.
app = Flask(__name__)

from database.neo4j_connection import Neo4jConnection
load_dotenv()
neo4j_connection = Neo4jConnection()

app.config["NEO4J_DRIVER"] = neo4j_connection.driver
app.config["NEO4J_DATABASE"] = neo4j_connection.database


# Register application routes.
app.register_blueprint(health_bp)
app.register_blueprint(equipment_bp)
app.register_blueprint(relationships_bp)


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
