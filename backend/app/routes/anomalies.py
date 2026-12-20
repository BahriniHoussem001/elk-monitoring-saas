
"""API de detection des anomalies ML."""

from flask import Blueprint, current_app, jsonify, request

from app.services.anomaly_service import detect_elasticsearch_anomalies


anomalies_bp = Blueprint(
    "anomalies",
    __name__,
    url_prefix="/api/anomalies",
)


@anomalies_bp.get("")
def get_anomalies():
    """Analyser les latences des logs Elasticsearch."""

    try:
        limit = int(request.args.get("limit", "500"))
    except ValueError:
        return jsonify({"error": "Limite invalide."}), 400

    try:
        result = detect_elasticsearch_anomalies(limit=limit)
        return jsonify(result), 200

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    except Exception:
        current_app.logger.exception(
            "Echec de la detection des anomalies"
        )
        return jsonify({
            "error": "Detection ML indisponible."
        }), 503
