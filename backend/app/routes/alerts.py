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
        "pattern": rule.get("pattern", ""),
        "query": rule.get("query", {"match_all": {}}),
        "created_at": rule["created_at"].isoformat(),
        "updated_at": rule["updated_at"].isoformat(),
    }


def validate_payload(data, existing=None):
    if not isinstance(data, dict):
        raise ValueError("Un objet JSON est attendu.")

    allowed = {
        "name", "description", "rule_type",
        "threshold", "window_minutes", "severity",
        "service", "enabled", "cooldown_minutes",
        "pattern", "query",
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
        "pattern": "",
        "query": {"match_all": {}},
    }

    if existing:
        for key in values:
            if key in existing:
                values[key] = existing[key]

    values.update(data)

    if not isinstance(values["name"], str):
        raise ValueError("Le nom doit etre une chaine.")

    values["name"] = values["name"].strip()

    if not values["name"] or len(values["name"]) > 120:
        raise ValueError("Nom invalide : 1 a 120 caracteres.")

    for key in ("description", "service"):
        if not isinstance(values[key], str):
            raise ValueError(f"Le champ {key} doit etre un texte.")
        values[key] = values[key].strip()

    if len(values["description"]) > 1000:
        raise ValueError("Description trop longue.")

    if len(values["service"]) > 120:
        raise ValueError("Nom du service trop long.")

    supported_types = set(RULE_TYPES) | {
        "regex", "silence", "custom_query"
    }

    if values["rule_type"] not in supported_types:
        raise ValueError("Type de regle non pris en charge.")

    if values["severity"] not in SEVERITIES:
        raise ValueError("Gravite invalide.")

    if type(values["threshold"]) not in (int, float):
        raise ValueError("Le seuil doit etre numerique.")

    if not (0 < values["threshold"] <= 100000000):
        raise ValueError("Le seuil doit etre positif.")

    if (
        type(values["window_minutes"]) is not int
        or values["window_minutes"] not in WINDOWS
    ):
        raise ValueError(
            "Fenetre autorisee : 5, 15, 60 ou 1440 minutes."
        )

    if (
        type(values["cooldown_minutes"]) is not int
        or not (1 <= values["cooldown_minutes"] <= 1440)
    ):
        raise ValueError("Cooldown invalide.")

    if type(values["enabled"]) is not bool:
        raise ValueError("Le champ enabled doit etre un booleen.")

    if values["rule_type"] == "error_count":
        if not float(values["threshold"]).is_integer():
            raise ValueError("Le nombre d'erreurs doit etre entier.")

    if not isinstance(values["pattern"], str):
        raise ValueError("Le motif doit etre un texte.")

    values["pattern"] = values["pattern"].strip()

    if len(values["pattern"]) > 120:
        raise ValueError("Motif trop long.")

    if values["rule_type"] == "regex" and not values["pattern"]:
        raise ValueError("Motif Regex obligatoire.")

    if values["rule_type"] == "custom_query":
        from app.services.alert_query import validate_alert_query

        values["query"] = validate_alert_query(values["query"])

    else:
        values["query"] = {"match_all": {}}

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


def _get_event_id(event_id):
    """Convertir et verifier un identifiant d'incident."""
    return get_object_id(event_id)


def _update_event_status(event_id, target_status):
    """Changer le statut et conserver une trace de la transition."""
    from datetime import datetime, timezone

    from app.services.alert_engine import (
        mongo_collections,
        serialize_event,
    )

    oid = _get_event_id(event_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    client = None

    try:
        client, _, events = mongo_collections()
        now = datetime.now(timezone.utc)

        allowed_previous = {
            "acknowledged": ["active"],
            "resolved": ["active", "acknowledged", "snoozed"],
        }

        existing = events.find_one({"_id": oid})

        if existing is None:
            return jsonify({"error": "Incident introuvable."}), 404

        if existing.get("status") == target_status:
            return jsonify(serialize_event(existing)), 200

        if existing.get("status") not in allowed_previous[target_status]:
            return jsonify({
                "error": "Transition de statut non autorisee."
            }), 409

        change = events.find_one_and_update(
            {
                "_id": oid,
                "status": {"$in": allowed_previous[target_status]},
            },
            {
                "$set": {
                    "status": target_status,
                    "status_updated_at": now,
                },
                "$push": {
                    "transitions": {
                        "status": target_status,
                        "at": now,
                        "actor": "api_user",
                    }
                },
            },
            return_document=True,
        )

        if change is None:
            return jsonify({
                "error": "Incident modifie simultanement."
            }), 409

        return jsonify(serialize_event(change)), 200

    except PyMongoError:
        current_app.logger.exception(
            "Mise a jour du statut de l'alerte impossible"
        )
        return jsonify({"error": "MongoDB indisponible."}), 503

    finally:
        if client is not None:
            client.close()


@alerts_bp.route(
    "/events/<event_id>/acknowledge",
    methods=["POST"],
)
def acknowledge_alert_event(event_id):
    """Marquer une alerte active comme prise en charge."""
    return _update_event_status(event_id, "acknowledged")


@alerts_bp.route(
    "/events/<event_id>/resolve",
    methods=["POST"],
)
def resolve_alert_event(event_id):
    """Marquer une alerte comme resolue."""
    return _update_event_status(event_id, "resolved")


@alerts_bp.route(
    "/events/<event_id>/comments",
    methods=["POST"],
)
def comment_alert_event(event_id):
    """Ajouter un commentaire de suivi a un incident."""
    from datetime import datetime, timezone

    from app.services.alert_engine import mongo_collections

    oid = _get_event_id(event_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({"error": "Objet JSON attendu."}), 400

    comment = payload.get("comment")

    if not isinstance(comment, str):
        return jsonify({"error": "Commentaire invalide."}), 400

    comment = comment.strip()

    if not (1 <= len(comment) <= 1000):
        return jsonify({
            "error": "Commentaire entre 1 et 1000 caracteres."
        }), 400

    client = None

    try:
        client, _, events = mongo_collections()

        entry = {
            "text": comment,
            "at": datetime.now(timezone.utc),
            "actor": "api_user",
        }

        result = events.update_one(
            {"_id": oid},
            {"$push": {"comments": entry}},
        )

        if result.matched_count == 0:
            return jsonify({"error": "Incident introuvable."}), 404

        return jsonify({
            "message": "Commentaire enregistre.",
            "comment": comment,
        }), 201

    except PyMongoError:
        current_app.logger.exception(
            "Enregistrement du commentaire impossible"
        )
        return jsonify({"error": "MongoDB indisponible."}), 503

    finally:
        if client is not None:
            client.close()


@alerts_bp.route("/events/<event_id>/snooze", methods=["POST"])
def snooze_alert_event(event_id):
    """Suspendre un incident pour 5, 15 ou 60 minutes."""
    from datetime import datetime, timedelta, timezone
    from app.services.alert_engine import (
        mongo_collections,
        serialize_event,
    )

    oid = get_object_id(event_id)
    if oid is None:
        return jsonify({"error": "Identifiant invalide."}), 400

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Objet JSON attendu."}), 400

    minutes = payload.get("minutes")
    if type(minutes) is not int or minutes not in (5, 15, 60):
        return jsonify({
            "error": "Choisir 5, 15 ou 60 minutes."
        }), 400

    client = None
    try:
        client, _, events = mongo_collections()

        now = datetime.now(timezone.utc)
        until = now + timedelta(minutes=minutes)

        updated = events.find_one_and_update(
            {
                "_id": oid,
                "status": {"$in": ["active", "acknowledged"]},
            },
            {
                "$set": {
                    "status": "snoozed",
                    "snoozed_until": until,
                    "status_updated_at": now,
                },
                "$push": {
                    "transitions": {
                        "status": "snoozed",
                        "at": now,
                        "actor": "api_user",
                        "minutes": minutes,
                    }
                },
            },
            return_document=True,
        )

        if updated is None:
            if events.find_one({"_id": oid}) is None:
                return jsonify({
                    "error": "Incident introuvable."
                }), 404
            return jsonify({
                "error": "Suspension non autorisee."
            }), 409

        return jsonify(serialize_event(updated)), 200

    except PyMongoError:
        current_app.logger.exception("Erreur suspension alerte")
        return jsonify({"error": "MongoDB indisponible."}), 503
    finally:
        if client is not None:
            client.close()

# ============================================================
# GET /api/alerts/statistics
# Statistiques du dashboard des alertes
# ============================================================

@alerts_bp.route("/statistics", methods=["GET"])
def alert_statistics():
    """Retourner les statistiques des incidents."""

    from app.services.alert_statistics import get_alert_statistics

    return get_alert_statistics()
