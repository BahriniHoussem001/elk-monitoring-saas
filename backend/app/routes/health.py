
from flask import Blueprint, jsonify

health_bp = Blueprint("health", __name__)


@health_bp.get("/")
def home():
    return jsonify({
        "application": "ELK Monitoring SaaS",
        "message": "Backend Flask opérationnel",
        "status": "running"
    })


@health_bp.get("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "webapp"
    }), 200
