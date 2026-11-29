
from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/")
def home():
    return jsonify({
        "application": "ELK Monitoring SaaS",
        "message": "Backend Flask opérationnel",
        "status": "running"
    })


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "webapp"
    }), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
