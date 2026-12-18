"""Livraison des notifications avec suivi MongoDB."""

import logging
import os
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.services.alert_engine import (
    evaluate_rule,
    mongo_collections,
)
from app.services.alert_notifications import (
    send_email,
    send_webhook,
)

logger = logging.getLogger(__name__)

COLLECTION_NAME = "alert_notification_deliveries"


def utcnow():
    return datetime.now(timezone.utc)


def configured_channels():
    webhook = bool(
        os.environ.get("ALERT_WEBHOOK_URL", "").strip()
    )

    email = any(
        os.environ.get(key, "").strip()
        for key in (
            "ALERT_SMTP_HOST",
            "ALERT_EMAIL_FROM",
            "ALERT_EMAIL_TO",
        )
    )

    return {"webhook": webhook, "email": email}


def dispatch_notifications(incident):
    """Une seule tentative par incident et par canal."""

    event_id = str(incident.get("id", "")).strip()

    if not event_id:
        raise ValueError("Identifiant incident manquant")

    channels = configured_channels()
    results = {
        "webhook": "not_configured",
        "email": "not_configured",
    }

    if not any(channels.values()):
        return results

    client = None

    try:
        client, _, events = mongo_collections()
        deliveries = events.database[COLLECTION_NAME]

        deliveries.create_index(
            [("event_id", 1), ("channel", 1)],
            unique=True,
            name="unique_event_channel",
        )

        senders = {
            "webhook": send_webhook,
            "email": send_email,
        }

        for channel, enabled in channels.items():
            if not enabled:
                continue

            try:
                inserted = deliveries.insert_one({
                    "event_id": event_id,
                    "rule_id": str(
                        incident.get("rule_id", "")
                    ),
                    "channel": channel,
                    "status": "pending",
                    "created_at": utcnow(),
                })
            except DuplicateKeyError:
                results[channel] = "already_recorded"
                continue

            try:
                status = senders[channel](incident)

                deliveries.update_one(
                    {"_id": inserted.inserted_id},
                    {"$set": {
                        "status": status,
                        "finished_at": utcnow(),
                    }},
                )

                results[channel] = status

            except Exception as exc:
                deliveries.update_one(
                    {"_id": inserted.inserted_id},
                    {"$set": {
                        "status": "failed",
                        "finished_at": utcnow(),
                        "error_type": type(exc).__name__,
                    }},
                )

                results[channel] = "failed"

                logger.warning(
                    "Notification %s echouee pour %s",
                    channel, event_id,
                )

        return results

    finally:
        if client is not None:
            client.close()


def evaluate_rule_with_notifications(*args, **kwargs):
    """Notifier uniquement les nouveaux incidents."""

    result = evaluate_rule(*args, **kwargs)

    if (
        isinstance(result, dict)
        and result.get("reason") == "incident_created"
        and isinstance(result.get("incident"), dict)
    ):
        try:
            result["notification_results"] = (
                dispatch_notifications(result["incident"])
            )
        except Exception:
            logger.exception(
                "Impossible de traiter les notifications"
            )

    return result
