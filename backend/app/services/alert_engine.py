"""Evaluation des règles d'alerte sur les logs Elasticsearch."""

from datetime import datetime, timedelta, timezone

from elasticsearch import Elasticsearch
from flask import current_app
from pymongo import MongoClient


def now_utc():
    return datetime.now(timezone.utc)


def mongo_collections():
    client = MongoClient(
        current_app.config["MONGO_URI"],
        serverSelectionTimeoutMS=3000,
    )
    database = client["elk_monitoring"]
    return client, database["alert_rules"], database["alert_events"]


def as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def serialize_event(event):
    return {
        "id": str(event["_id"]),
        "rule_id": event["rule_id"],
        "rule_name": event["rule_name"],
        "severity": event["severity"],
        "status": event["status"],
        "matched_logs": event["matched_logs"],
        "threshold": event["threshold"],
        "rule_type": event["rule_type"],
        "snoozed_until": (
            as_utc(event["snoozed_until"]).isoformat()
            if event.get("snoozed_until") else None
        ),
        "created_at": as_utc(event["created_at"]).isoformat(),
        "last_triggered_at": as_utc(
            event["last_triggered_at"]
        ).isoformat(),
    }


def elasticsearch_match_count(rule):
    """Compter les événements répondant à une règle."""

    if rule["rule_type"] == "custom_query":
        from app.services.alert_query import count_custom_query

        return count_custom_query(
            rule["query"],
            rule["window_minutes"],
            rule.get("service", ""),
        )

    end = now_utc()
    start = end - timedelta(minutes=rule["window_minutes"])

    filters = [
        {
            "range": {
                "timestamp": {
                    "gte": start.isoformat(),
                    "lte": end.isoformat(),
                }
            }
        }
    ]

    if rule.get("service"):
        filters.append({
            "term": {"service": rule["service"]}
        })

    if rule["rule_type"] == "response_time":
        filters.append({
            "range": {
                "response_time_ms": {
                    "gt": rule["threshold"]
                }
            }
        })

    elif rule["rule_type"] == "error_count":
        filters.append({
            "bool": {
                "should": [
                    {
                        "terms": {
                            "level": ["ERROR", "CRITICAL"]
                        }
                    },
                    {
                        "range": {
                            "status_code": {"gte": 500}
                        }
                    },
                ],
                "minimum_should_match": 1,
            }
        })

    elif rule["rule_type"] == "regex":
        filters.append({
            "regexp": {
                "message.keyword": {
                    "value": ".*(" + rule["pattern"] + ").*",
                    "case_insensitive": True,
                }
            }
        })

    elif rule["rule_type"] == "silence":
        pass

    else:
        raise ValueError("Type de règle inconnu.")

    query = {"bool": {"filter": filters}}

    es = Elasticsearch(
        current_app.config["ELASTICSEARCH_URL"],
        request_timeout=10,
    )

    try:
        response = es.search(
            index="logs-*",
            query=query,
            size=0,
            track_total_hits=True,
        )
        return int(response["hits"]["total"]["value"])
    finally:
        es.close()


def evaluate_rule(rule, dry_run=False):
    """Tester ou évaluer une règle et enregistrer un incident."""
    if not dry_run and not rule.get("enabled", False):
        return {
            "triggered": False,
            "reason": "rule_disabled",
            "matched_logs": 0,
            "incident": None,
        }

    count = elasticsearch_match_count(rule)

    if rule["rule_type"] == "response_time":
        triggered = count > 0
    elif rule["rule_type"] in ("error_count", "custom_query"):
        triggered = count >= rule["threshold"]
    elif rule["rule_type"] == "regex":
        triggered = count > 0
    elif rule["rule_type"] == "silence":
        triggered = count == 0
    else:
        raise ValueError("Type de regle inconnu.")

    result = {
        "triggered": triggered,
        "matched_logs": count,
        "threshold": rule["threshold"],
        "rule_type": rule["rule_type"],
        "dry_run": dry_run,
        "incident": None,
    }

    if not triggered or dry_run:
        return result

    client, _, events = mongo_collections()

    try:
        rule_id = str(rule["_id"])

        # Suspension : ne pas recreer un incident suspendu.
        snoozed = events.find_one(
            {"rule_id": rule_id, "status": "snoozed"},
            sort=[("last_triggered_at", -1)],
        )

        if snoozed is not None:
            until = as_utc(snoozed["snoozed_until"])
            current_time = now_utc()

            if current_time < until:
                result["reason"] = "snoozed"
                result["incident"] = serialize_event(snoozed)
                return result

            resumed = events.find_one_and_update(
                {
                    "_id": snoozed["_id"],
                    "status": "snoozed",
                },
                {
                    "$set": {
                        "status": "active",
                        "status_updated_at": current_time,
                    },
                    "$unset": {"snoozed_until": ""},
                    "$push": {
                        "transitions": {
                            "status": "active",
                            "at": current_time,
                            "actor": "alert_worker",
                            "reason": "snooze_expired",
                        }
                    },
                },
                return_document=True,
            )

            if resumed is not None:
                result["reason"] = "snooze_expired"
                result["incident"] = serialize_event(resumed)
                return result

        existing = events.find_one({
            "rule_id": rule_id,
            "status": {"$in": ["active", "acknowledged"]},
        })

        if existing is not None:
            result["incident"] = serialize_event(existing)
            result["reason"] = "incident_already_active"
            return result

        last = events.find_one(
            {"rule_id": rule_id},
            sort=[("last_triggered_at", -1)],
        )

        now = now_utc()
        cooldown = timedelta(
            minutes=rule.get("cooldown_minutes", 15)
        )

        if last is not None:
            elapsed = now - as_utc(last["last_triggered_at"])

            if elapsed < cooldown:
                result["reason"] = "cooldown"
                return result

        event = {
            "rule_id": rule_id,
            "rule_name": rule["name"],
            "severity": rule["severity"],
            "rule_type": rule["rule_type"],
            "threshold": rule["threshold"],
            "matched_logs": count,
            "status": "active",
            "created_at": now,
            "last_triggered_at": now,
        }

        insert = events.insert_one(event)
        event["_id"] = insert.inserted_id

        result["incident"] = serialize_event(event)
        result["reason"] = "incident_created"

        return result

    finally:
        client.close()
