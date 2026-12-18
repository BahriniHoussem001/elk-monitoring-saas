

from collections import Counter
from datetime import datetime, timedelta, timezone

from app.services.alert_engine import mongo_collections


def to_utc(value):
    if not isinstance(value, datetime):
        return None

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def calculate_statistics(incidents, now=None):
    """Calculate dashboard statistics from alert incidents."""

    now = to_utc(now) or datetime.now(timezone.utc)

    today = now.date()
    start_day = today - timedelta(days=6)

    daily_counts = Counter()
    rule_counts = Counter()
    resolution_times = []

    total = 0
    active = 0
    resolved = 0

    for incident in incidents:
        total += 1

        name = incident.get("rule_name") or "Sans nom"
        rule_counts[name] += 1

        status = incident.get("status")

        if status in ("active", "acknowledged", "snoozed"):
            active += 1

        created_at = to_utc(incident.get("created_at"))

        if created_at:
            day = created_at.date()

            if start_day <= day <= today:
                daily_counts[day.isoformat()] += 1

        if status == "resolved":
            resolved += 1

            resolved_at = to_utc(
                incident.get("resolved_at")
                or incident.get("status_updated_at")
            )

            if created_at and resolved_at:
                minutes = (
                    resolved_at - created_at
                ).total_seconds() / 60

                if minutes >= 0:
                    resolution_times.append(minutes)

    alerts_per_day = []

    for offset in range(7):
        day = start_day + timedelta(days=offset)
        key = day.isoformat()

        alerts_per_day.append({
            "date": key,
            "count": daily_counts[key],
        })

    top_rules = [
        {"name": name, "count": count}
        for name, count in rule_counts.most_common(10)
    ]

    mttr = None

    if resolution_times:
        mttr = round(
            sum(resolution_times) / len(resolution_times),
            2,
        )

    return {
        "total_alerts": total,
        "active_alerts": active,
        "resolved_alerts": resolved,
        "alerts_per_day": alerts_per_day,
        "top_rules": top_rules,
        "mttr_minutes": mttr,
        "mttr_sample_size": len(resolution_times),
    }


def get_alert_statistics():
    """Read alert history from MongoDB."""

    client, _, events = mongo_collections()

    try:
        incidents = events.find(
            {},
            {
                "rule_name": 1,
                "status": 1,
                "created_at": 1,
                "resolved_at": 1,
                "status_updated_at": 1,
            },
        )

        return calculate_statistics(incidents)

    finally:
        client.close()
