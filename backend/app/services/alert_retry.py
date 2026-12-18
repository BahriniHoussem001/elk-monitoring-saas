"""Reprise controlee des notifications d'alerte.

Reprise des etats failed et pending expires.
Maximum trois nouvelles tentatives par notification.
Reservation MongoDB atomique par worker.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from pymongo import ReturnDocument

from app.services import alert_delivery
from app.services.alert_engine import (
    mongo_collections,
    serialize_event,
)

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
LEASE_MINUTES = 5
COLLECTION_NAME = "alert_notification_deliveries"


def utcnow():
    return datetime.now(timezone.utc)


def due_condition(status, now):
    if status == "failed":
        return {
            "$or": [
                {"next_retry_at": {"$lte": now}},
                {"next_retry_at": {"$exists": False}},
            ]
        }

    return {
        "$or": [
            {"lease_until": {"$lte": now}},
            {
                "lease_until": {"$exists": False},
                "created_at": {
                    "$lte": now - timedelta(minutes=LEASE_MINUTES)
                },
            },
        ]
    }


def retry_due_notifications(limit=20):
    """Reprendre les notifications eligibles sans doublon concurrent."""

    channels = alert_delivery.configured_channels()

    stats = {
        "sent": 0,
        "failed": 0,
        "skipped": 0,
        "claimed": 0,
    }

    if not any(channels.values()):
        return stats

    client = None

    try:
        client, _, events = mongo_collections()
        deliveries = events.database[COLLECTION_NAME]

        deliveries.create_index(
            [("status", 1), ("next_retry_at", 1)],
            name="notification_retry_queue",
        )

        now = utcnow()

        attempt_filter = {
            "$or": [
                {"retry_count": {"$exists": False}},
                {"retry_count": {"$lt": MAX_RETRIES}},
            ]
        }

        due_filter = {
            "$or": [
                {"$and": [
                    {"status": "failed"},
                    due_condition("failed", now),
                ]},
                {"$and": [
                    {"status": "pending"},
                    due_condition("pending", now),
                ]},
            ]
        }

        candidates = list(
            deliveries.find({
                "$and": [attempt_filter, due_filter]
            })
            .sort("created_at", 1)
            .limit(limit)
        )

        senders = {
            "webhook": alert_delivery.send_webhook,
            "email": alert_delivery.send_email,
        }

        for document in candidates:
            channel = document.get("channel")

            if not channels.get(channel, False):
                continue

            token = uuid.uuid4().hex
            status = document["status"]
            claim_time = utcnow()

            # Le verrou est reserve atomiquement.
            claimed = deliveries.find_one_and_update(
                {
                    "$and": [
                        {"_id": document["_id"]},
                        {"status": status},
                        attempt_filter,
                        due_condition(status, claim_time),
                    ]
                },
                {
                    "$set": {
                        "status": "pending",
                        "lease_token": token,
                        "lease_until": (
                            claim_time
                            + timedelta(minutes=LEASE_MINUTES)
                        ),
                        "last_retry_at": claim_time,
                    },
                    "$inc": {"retry_count": 1},
                    "$unset": {"next_retry_at": ""},
                },
                return_document=ReturnDocument.AFTER,
            )

            if claimed is None:
                continue

            stats["claimed"] += 1

            owned = {
                "_id": claimed["_id"],
                "status": "pending",
                "lease_token": token,
            }

            def finish(new_status, fields=None):
                values = {
                    "status": new_status,
                    "finished_at": utcnow(),
                }

                if fields:
                    values.update(fields)

                deliveries.update_one(
                    owned,
                    {
                        "$set": values,
                        "$unset": {
                            "lease_token": "",
                            "lease_until": "",
                        },
                    },
                )

            event_id = str(claimed.get("event_id", ""))

            if not ObjectId.is_valid(event_id):
                finish("skipped", {
                    "skip_reason": "invalid_incident_id",
                })
                stats["skipped"] += 1
                continue

            event = events.find_one({
                "_id": ObjectId(event_id)
            })

            if event is None:
                finish("skipped", {
                    "skip_reason": "incident_not_found",
                })
                stats["skipped"] += 1
                continue

            if event.get("status") == "resolved":
                finish("skipped", {
                    "skip_reason": "incident_resolved",
                })
                stats["skipped"] += 1
                continue

            # Ne pas envoyer une notification pendant un snooze.
            if event.get("status") == "snoozed":
                finish("failed", {
                    "next_retry_at": (
                        utcnow() + timedelta(minutes=5)
                    ),
                    "error_type": "IncidentSnoozed",
                })
                stats["failed"] += 1
                continue

            try:
                incident = serialize_event(event)
                result = senders[channel](incident)

                if result != "sent":
                    raise RuntimeError(
                        "Notification non envoyee."
                    )

                finish("sent")
                stats["sent"] += 1

            except Exception as exc:
                retries = claimed.get("retry_count", 1)

                # Delai : 60 s, 120 s, 240 s.
                delay = min(
                    3600,
                    60 * (2 ** max(0, retries - 1)),
                )

                finish("failed", {
                    "error_type": type(exc).__name__,
                    "next_retry_at": (
                        utcnow() + timedelta(seconds=delay)
                    ),
                })

                stats["failed"] += 1
                logger.warning(
                    "Retry %s failed for event %s",
                    channel,
                    event_id,
                )

        return stats

    finally:
        if client is not None:
            client.close()
