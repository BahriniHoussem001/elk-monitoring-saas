"""API de gestion des règles d'alerte ELK Monitoring SaaS."""

from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from flask import current_app, jsonify, request
from flask_smorest import Blueprint
from pymongo import MongoClient
from pymongo.errors import PyMongoError


alerts_bp = Blueprint(
    "Alerts",
    __name__,
    url_prefix="/api/alerts",
    description="Gestion des règles d'alerte",
)

SEVERITIES = {"low", "medium", "high", "critical"}
RULE_TYPES = {"response_time", "error_count"}
WINDOWS = {5, 15, 60, 1440}


def utc_now():
    return datetime.now(timezone.utc)


def collection():
    """Ouvrir une connexion MongoDB pour une opération."""
    client = MongoClient(
        current_app.config["MONGO_URI"],
        serverSelectionTimeoutMS=3000,
    )
    return client, client["elk_monitoring"]["alert_rules"]


def serialize_rule(rule):
    return {
        "id": str(rule["_id"]),
        "name": rule["name"],
        "description": rule.get("description", ""),
        "rule_type": rule["rule_type"],
        "threshold": rule["threshold"],
        "window_minutes": rule["window_minutes"],
        "severity": rule["severity"],
        "service": rule.get("service", ""),
        "enabled": rule.get("enabled", False),
        "cooldown_minutes": rule.get("cooldown_minutes", 15),
        "created_at": rule["created_at"].isoformat(),
        "updated_at": rule["updated_at"].isoformat(),
    }


def validate_payload(data, existing=None):
    if not isinstance(data, dict):
        raise ValueError("Un objet JSON est attendu.")

    allowed = {
        "name", "description", "rule_type", "threshold",
        "window_minutes", "severity", "service",
        "enabled", "cooldown_minutes",
    }

    unknown = set(data) - allowed
    if unknown:
        raise ValueError(
            "Champs inconnus : " + ", ".join(sorted(unknown))
        )

    values = {
        "name": "",
        "description": "",
        "rule_type": "response_time",
        "threshold": 3000,
        "window_minutes": 5,
        "severity": "high",
        "service": "",
        "enabled": False,
        "cooldown_minutes": 15,
    }

    if existing:
        for key in values:
            if key in existing:
                values[key] = existing[key]

    values.update(data)

    if not isinstance(values["name"], str):
        raise ValueError("Le nom doit être une chaîne.")

    values["name"] = values["name"].strip()

    if not values["name"] or len(values["name"]) > 120:
        raise ValueError("Le nom doit contenir entre 1 et 120 caractères.")

    for key in ("description", "service"):
        if not isinstance(values[key], str):
            raise ValueError(f"Le champ {key} doit être une chaîne.")
        values[key] = values[key].strip()

    if len(values["description"]) > 1000:
        raise ValueError("Description trop longue.")

    if len(values["service"]) > 120:
        raise ValueError("Nom du service trop long.")

    if values["rule_type"] not in RULE_TYPES:
        raise ValueError("Type de règle non pris en charge.")

    if values["severity"] not in SEVERITIES:
        raise ValueError("Gravité invalide.")

    if type(values["threshold"]) not in (int, float):
        raise ValueError("Le seuil doit être numérique.")

    if not (0 < values["threshold"] <= 100000000):
        raise ValueError("Le seuil doit être strictement positif.")

    if (
        type(values["window_minutes"]) is not int
        or values["window_minutes"] not in WINDOWS
    ):
        raise ValueError("Fenêtre autorisée : 5, 15, 60 ou 1440 minutes.")

    if (
        type(values["cooldown_minutes"]) is not int
        or not (1 <= values["cooldown_minutes"] <= 1440)
    ):
        raise ValueError("Cooldown compris entre 1 et 1440 minutes.")

    if type(values["enabled"]) is not bool:
        raise ValueError("Le champ enabled doit être un booléen.")

    if (
        values["rule_type"] == "error_count"
        and not float(values["threshold"]).is_integer()
    ):
        raise ValueError("Un nombre d'erreurs doit être entier.")

    return values


def get_object_id(value):
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


@alerts_bp.route("/rules", methods=["GET"])
def list_rules():
    client = None
    try:
        client, rules = collection()
        documents = list(
            rules.find().sort("created_at", -1).limit(500)
        )
        return jsonify({
            "rules": [serialize_rule(rule) for rule in documents],
            "count": len(documents),
        })
    except PyMongoError:
        current_app.logger.exception("Lecture des règles impossible")
        return jsonify({"error": "MongoDB indisponible."}), 503
    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/rules", methods=["POST"])
def create_rule():
    try:
        values = validate_payload(request.get_json(silent=True))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    now = utc_now()
    values["created_at"] = now
    values["updated_at"] = now

    client = None
    try:
        client, rules = collection()
        result = rules.insert_one(values)
        values["_id"] = result.inserted_id
        return jsonify(serialize_rule(values)), 201
    except PyMongoError:
        current_app.logger.exception("Création de règle impossible")
        return jsonify({"error": "MongoDB indisponible."}), 503
    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/rules/<rule_id>", methods=["GET"])
def get_rule(rule_id):
    oid = get_object_id(rule_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    client = None
    try:
        client, rules = collection()
        rule = rules.find_one({"_id": oid})
        if rule is None:
            return jsonify({"error": "Règle introuvable."}), 404
        return jsonify(serialize_rule(rule))
    except PyMongoError:
        return jsonify({"error": "MongoDB indisponible."}), 503
    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/rules/<rule_id>", methods=["PATCH"])
def update_rule(rule_id):
    oid = get_object_id(rule_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({"error": "Modifications JSON attendues."}), 400

    client = None
    try:
        client, rules = collection()
        existing = rules.find_one({"_id": oid})

        if existing is None:
            return jsonify({"error": "Règle introuvable."}), 404

        try:
            values = validate_payload(data, existing)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        values["updated_at"] = utc_now()
        rules.update_one({"_id": oid}, {"$set": values})
        values["_id"] = oid
        values["created_at"] = existing["created_at"]

        return jsonify(serialize_rule(values))
    except PyMongoError:
        return jsonify({"error": "MongoDB indisponible."}), 503
    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/rules/<rule_id>", methods=["DELETE"])
def delete_rule(rule_id):
    oid = get_object_id(rule_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    client = None
    try:
        client, rules = collection()
        result = rules.delete_one({"_id": oid})

        if result.deleted_count == 0:
            return jsonify({"error": "Règle introuvable."}), 404

        return jsonify({"message": "Règle supprimée."})
    except PyMongoError:
        return jsonify({"error": "MongoDB indisponible."}), 503
    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/rules/<rule_id>/test", methods=["POST"])
def test_alert_rule(rule_id):
    """Tester les conditions sans créer d'incident."""
    from app.services.alert_engine import evaluate_rule

    oid = get_object_id(rule_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    client = None
    try:
        client, rules = collection()
        rule = rules.find_one({"_id": oid})

        if rule is None:
            return jsonify({"error": "Règle introuvable."}), 404

        return jsonify(evaluate_rule(rule, dry_run=True))
    except Exception:
        current_app.logger.exception("Test de règle impossible")
        return jsonify({"error": "Evaluation indisponible."}), 503
    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/rules/<rule_id>/evaluate", methods=["POST"])
def evaluate_alert_rule(rule_id):
    """Evaluer une règle activée et créer un incident si besoin."""
    from app.services.alert_engine import evaluate_rule

    oid = get_object_id(rule_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    client = None
    try:
        client, rules = collection()
        rule = rules.find_one({"_id": oid})

        if rule is None:
            return jsonify({"error": "Règle introuvable."}), 404

        return jsonify(evaluate_rule(rule, dry_run=False))
    except Exception:
        current_app.logger.exception("Evaluation de règle impossible")
        return jsonify({"error": "Evaluation indisponible."}), 503
    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/events", methods=["GET"])
def list_alert_events():
    """Lister les derniers incidents enregistrés."""
    from app.services.alert_engine import (
        mongo_collections,
        serialize_event,
    )

    client = None
    try:
        client, _, events = mongo_collections()

        records = list(
            events.find().sort("created_at", -1).limit(100)
        )

        return jsonify({
            "events": [serialize_event(item) for item in records],
            "count": len(records),
        })
    except PyMongoError:
        current_app.logger.exception("Historique alertes indisponible")
        return jsonify({"error": "MongoDB indisponible."}), 503
    finally:
        if client is not None:
            client.close()
