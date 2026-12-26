
from flask import Flask, jsonify

# Create the Flask application.
app = Flask(__name__)


# Health check route.
@app.route('/api/v1/health', methods=['GET'])
def health():
    return jsonify({
        "status": "success",
        "message": "NetworkScope API is running",
        "version": "1.0"
    }), 200


# Start the Flask development server.
if __name__ == '__main__':
    app.run(debug=True, port=5000)
