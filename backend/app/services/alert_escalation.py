
"""Automatic escalation rules for unresolved alert incidents."""

from datetime import datetime, timedelta, timezone


SEVERITY_ORDER = {
    "low": 0,
    "medium": 1,
    "high": 2,
    "critical": 3,
}


def as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def escalation_decision(incident, now=None):
    """
    Determine whether an incident needs escalation.

    Level 1: initial alert
    Level 2: unresolved after 15 minutes
    Level 3: unresolved after 60 minutes

    Returns None when no escalation is required.
    """

    status = incident.get("status")

    # Resolved and snoozed incidents are not escalated.
    if status not in ("active", "acknowledged"):
        return None

    created_at = incident.get("created_at")

    if not isinstance(created_at, datetime):
        raise ValueError("Incident creation date is missing.")

    now = as_utc(now or datetime.now(timezone.utc))
    created_at = as_utc(created_at)

    elapsed_minutes = (
        now - created_at
    ).total_seconds() / 60

    if elapsed_minutes >= 60:
        target_level = 3
        minimum_severity = "critical"

    elif elapsed_minutes >= 15:
        target_level = 2
        minimum_severity = "high"

    else:
        return None

    current_level = incident.get("escalation_level", 1)

    if target_level <= current_level:
        return None

    current_severity = incident.get("severity", "low")

    if SEVERITY_ORDER.get(current_severity, 0) >= (
        SEVERITY_ORDER[minimum_severity]
    ):
        new_severity = current_severity
    else:
        new_severity = minimum_severity

    return {
        "level": target_level,
        "severity": new_severity,
    }

def escalate_due_incidents(now=None, rule_id=None):
    """Apply escalation levels to unresolved MongoDB incidents."""

    from app.services.alert_engine import mongo_collections

    now = as_utc(now or datetime.now(timezone.utc))
    client, _, events = mongo_collections()

    query = {
        "status": {"$in": ["active", "acknowledged"]},
        "created_at": {
            "$lte": now - timedelta(minutes=15)
        },
    }

    if rule_id is not None:
        query["rule_id"] = rule_id

    updated = []

    try:
        for incident in events.find(query):
            decision = escalation_decision(incident, now)

            if decision is None:
                continue

            previous_level = incident.get(
                "escalation_level", 1
            )

            level_condition = (
                previous_level
                if "escalation_level" in incident
                else {"$exists": False}
            )

            result = events.update_one(
                {
                    "_id": incident["_id"],
                    "status": {
                        "$in": ["active", "acknowledged"]
                    },
                    "escalation_level": level_condition,
                },
                {
                    "$set": {
                        "escalation_level": decision["level"],
                        "severity": decision["severity"],
                        "escalation_updated_at": now,
                        "escalation_notification_pending": True,
                    },
                    "$push": {
                        "escalation_history": {
                            "level": decision["level"],
                            "at": now,
                        }
                    },
                },
            )

            if result.modified_count == 1:
                updated.append({
                    "incident_id": str(incident["_id"]),
                    "level": decision["level"],
                    "severity": decision["severity"],
                })

        return updated

    finally:
        client.close()

def notify_due_escalations():
    """Send pending escalation emails, without repeating successful sends."""

    import logging
    import os
    from datetime import timedelta

    from app.services.alert_engine import (
        mongo_collections,
        serialize_event,
    )
    from app.services.alert_notifications import send_email

    logger = logging.getLogger(__name__)
    client, _, events = mongo_collections()
    now = datetime.now(timezone.utc)

    stats = {"sent": 0, "failed": 0, "skipped": 0}

    try:
        pending = events.find({
            "escalation_notification_pending": True,
            "status": {"$in": ["active", "acknowledged"]},
            "$or": [
                {"escalation_next_retry_at": {"$exists": False}},
                {"escalation_next_retry_at": {"$lte": now}},
            ],
        })

        for incident in pending:
            level = incident.get("escalation_level", 1)

            recipients = (
                os.environ.get(
                    f"ALERT_ESCALATION_EMAIL_L{level}", ""
                ).strip()
                or os.environ.get("ALERT_EMAIL_TO", "").strip()
            )

            if not recipients:
                stats["skipped"] += 1
                continue

            notification = serialize_event(incident)
            notification["escalation_level"] = level

            try:
                result = send_email(
                    notification,
                    recipients_override=recipients,
                )

                if result != "sent":
                    stats["skipped"] += 1
                    continue

                updated = events.update_one(
                    {
                        "_id": incident["_id"],
                        "escalation_level": level,
                        "escalation_notification_pending": True,
                    },
                    {
                        "$set": {
                            "escalation_notification_pending": False,
                            "escalation_notified_level": level,
                            "escalation_notified_at": now,
                        },
                        "$unset": {
                            "escalation_next_retry_at": "",
                        },
                    },
                )

                stats["sent"] += updated.modified_count

            except Exception:
                logger.exception(
                    "Echec notification escalation incident %s",
                    incident["_id"],
                )

                events.update_one(
                    {
                        "_id": incident["_id"],
                        "escalation_level": level,
                    },
                    {
                        "$set": {
                            "escalation_next_retry_at":
                                now + timedelta(minutes=5),
                        }
                    },
                )

                stats["failed"] += 1

        return stats

    finally:
        client.close()
