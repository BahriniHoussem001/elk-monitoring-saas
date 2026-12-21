
"""Tests des regles et incidents sans MongoDB reel."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from bson import ObjectId
from pymongo.errors import PyMongoError

from app import create_app
from app.routes import alerts as routes


@pytest.fixture
def client():
    app = create_app()
    app.testing = True
    return app.test_client()


@pytest.fixture
def database(monkeypatch):
    connection = MagicMock()
    rules = MagicMock()

    monkeypatch.setattr(
        routes,
        "collection",
        lambda: (connection, rules),
    )

    return connection, rules


@pytest.fixture
def event_database(monkeypatch):
    connection = MagicMock()
    events = MagicMock()

    monkeypatch.setattr(
        "app.services.alert_engine.mongo_collections",
        lambda: (connection, MagicMock(), events),
    )

    monkeypatch.setattr(
        "app.services.alert_engine.serialize_event",
        lambda event: {"status": event["status"]},
    )

    return connection, events


@pytest.fixture
def rule():
    now = datetime(2026, 12, 21, tzinfo=timezone.utc)

    return {
        "_id": ObjectId(),
        "name": "Latence API",
        "rule_type": "response_time",
        "threshold": 3000,
        "window_minutes": 5,
        "severity": "high",
        "created_at": now,
        "updated_at": now,
    }


# --------------------------------------------------
# VALIDATION DES REGLES
# --------------------------------------------------

def test_rule_defaults_and_partial_update(rule):
    created = routes.validate_payload({
        "name": "  API  "
    })

    assert created["name"] == "API"
    assert created["enabled"] is False
    assert created["query"] == {"match_all": {}}

    updated = routes.validate_payload(
        {"threshold": 4500},
        existing=rule,
    )

    assert updated["name"] == "Latence API"
    assert updated["threshold"] == 4500

    assert routes.serialize_rule(rule)["id"] == str(
        rule["_id"]
    )

    assert routes.get_object_id("invalid") is None

    assert routes.get_object_id(
        str(rule["_id"])
    ) == rule["_id"]


@pytest.mark.parametrize("payload", [
    None,
    [],
    {},
    {"name": "x", "unexpected": 1},
    {"name": 42},
    {"name": " "},
    {"name": "x" * 121},
    {"name": "x", "description": 12},
    {"name": "x", "description": "x" * 1001},
    {"name": "x", "service": 12},
    {"name": "x", "service": "x" * 121},
    {"name": "x", "rule_type": "invalid"},
    {"name": "x", "severity": "invalid"},
    {"name": "x", "threshold": True},
    {"name": "x", "threshold": 0},
    {"name": "x", "threshold": 100000001},
    {"name": "x", "window_minutes": 10},
    {"name": "x", "window_minutes": True},
    {"name": "x", "cooldown_minutes": 0},
    {"name": "x", "cooldown_minutes": True},
    {"name": "x", "enabled": "yes"},
    {
        "name": "x",
        "rule_type": "error_count",
        "threshold": 2.5,
    },
    {"name": "x", "pattern": 5},
    {"name": "x", "pattern": "x" * 121},
    {
        "name": "x",
        "rule_type": "regex",
        "pattern": " ",
    },
])
def test_invalid_rule_payloads(payload):
    with pytest.raises(ValueError):
        routes.validate_payload(payload)


def test_custom_query_validated(monkeypatch):
    validator = MagicMock(
        return_value={
            "term": {"level": "ERROR"}
        }
    )

    monkeypatch.setattr(
        "app.services.alert_query.validate_alert_query",
        validator,
    )

    result = routes.validate_payload({
        "name": "Erreurs",
        "rule_type": "custom_query",
        "query": {"match_all": {}},
    })

    assert result["query"] == {
        "term": {"level": "ERROR"}
    }

    validator.assert_called_once()


# --------------------------------------------------
# CRUD DES REGLES
# --------------------------------------------------

def test_rules_list_create_read_update_delete(
    client, database, rule
):
    connection, rules = database
    rule_id = str(rule["_id"])

    rules.find.return_value.sort.return_value.limit.return_value = [
        rule
    ]

    response = client.get("/api/alerts/rules")

    assert response.status_code == 200
    assert response.json["count"] == 1

    rules.insert_one.return_value.inserted_id = rule["_id"]

    response = client.post(
        "/api/alerts/rules",
        json={"name": "Nouvelle alerte"},
    )

    assert response.status_code == 201
    assert response.json["name"] == "Nouvelle alerte"

    rules.find_one.return_value = rule

    response = client.get(
        f"/api/alerts/rules/{rule_id}"
    )

    assert response.status_code == 200

    response = client.patch(
        f"/api/alerts/rules/{rule_id}",
        json={"threshold": 5000},
    )

    assert response.status_code == 200
    assert response.json["threshold"] == 5000

    rules.update_one.assert_called_once()

    rules.delete_one.return_value.deleted_count = 1

    response = client.delete(
        f"/api/alerts/rules/{rule_id}"
    )

    assert response.status_code == 200
    assert connection.close.call_count >= 5


def test_rule_invalid_requests(client, database, rule):
    _, rules = database
    rule_id = str(rule["_id"])

    assert client.post(
        "/api/alerts/rules",
        json={"threshold": 1},
    ).status_code == 400

    assert client.get(
        "/api/alerts/rules/invalid"
    ).status_code == 400

    assert client.delete(
        "/api/alerts/rules/invalid"
    ).status_code == 400

    assert client.patch(
        "/api/alerts/rules/invalid",
        json={"name": "X"},
    ).status_code == 400

    assert client.patch(
        f"/api/alerts/rules/{rule_id}",
        json={},
    ).status_code == 400

    rules.find_one.return_value = None

    assert client.get(
        f"/api/alerts/rules/{rule_id}"
    ).status_code == 404

    assert client.patch(
        f"/api/alerts/rules/{rule_id}",
        json={"name": "X"},
    ).status_code == 404

    rules.delete_one.return_value.deleted_count = 0

    assert client.delete(
        f"/api/alerts/rules/{rule_id}"
    ).status_code == 404

    rules.find_one.return_value = rule

    assert client.patch(
        f"/api/alerts/rules/{rule_id}",
        json={"enabled": 1},
    ).status_code == 400


@pytest.mark.parametrize("operation", [
    "list",
    "create",
    "read",
    "update",
    "delete",
])
def test_rules_mongo_unavailable(
    client, monkeypatch, rule, operation
):
    def unavailable():
        raise PyMongoError("offline")

    monkeypatch.setattr(
        routes,
        "collection",
        unavailable,
    )

    rule_id = str(rule["_id"])

    requests = {
        "list": lambda: client.get(
            "/api/alerts/rules"
        ),
        "create": lambda: client.post(
            "/api/alerts/rules",
            json={"name": "X"},
        ),
        "read": lambda: client.get(
            f"/api/alerts/rules/{rule_id}"
        ),
        "update": lambda: client.patch(
            f"/api/alerts/rules/{rule_id}",
            json={"name": "X"},
        ),
        "delete": lambda: client.delete(
            f"/api/alerts/rules/{rule_id}"
        ),
    }

    assert requests[operation]().status_code == 503


# --------------------------------------------------
# EVALUATION DES ALERTES
# --------------------------------------------------

@pytest.mark.parametrize("suffix,dry_run", [
    ("test", True),
    ("evaluate", False),
])
def test_rule_evaluation(
    client, database, rule, suffix, dry_run
):
    _, rules = database
    rule_id = str(rule["_id"])

    rules.find_one.return_value = rule

    with patch(
        "app.services.alert_engine.evaluate_rule",
        return_value={"triggered": True},
    ) as evaluate:

        response = client.post(
            f"/api/alerts/rules/{rule_id}/{suffix}"
        )

    assert response.status_code == 200
    assert response.json["triggered"] is True

    evaluate.assert_called_once_with(
        rule,
        dry_run=dry_run,
    )

    rules.find_one.return_value = None

    assert client.post(
        f"/api/alerts/rules/{rule_id}/{suffix}"
    ).status_code == 404

    assert client.post(
        f"/api/alerts/rules/invalid/{suffix}"
    ).status_code == 400


# --------------------------------------------------
# EVENEMENTS ET TRANSITIONS
# --------------------------------------------------

def test_events_list_and_transitions(
    client, event_database
):
    connection, events = event_database
    event_id = str(ObjectId())

    events.find.return_value.sort.return_value.limit.return_value = [
        {"status": "active"}
    ]

    response = client.get("/api/alerts/events")

    assert response.status_code == 200
    assert response.json["count"] == 1

    events.find_one.return_value = {
        "status": "active"
    }

    events.find_one_and_update.return_value = {
        "status": "acknowledged"
    }

    response = client.post(
        f"/api/alerts/events/{event_id}/acknowledge"
    )

    assert response.status_code == 200
    assert response.json["status"] == "acknowledged"

    events.find_one.return_value = {
        "status": "acknowledged"
    }

    events.find_one_and_update.return_value = {
        "status": "resolved"
    }

    assert client.post(
        f"/api/alerts/events/{event_id}/resolve"
    ).status_code == 200

    events.find_one.return_value = {
        "status": "resolved"
    }

    assert client.post(
        f"/api/alerts/events/{event_id}/resolve"
    ).status_code == 200

    assert client.post(
        f"/api/alerts/events/{event_id}/acknowledge"
    ).status_code == 409

    events.find_one.return_value = None

    assert client.post(
        f"/api/alerts/events/{event_id}/resolve"
    ).status_code == 404

    assert client.post(
        "/api/alerts/events/invalid/resolve"
    ).status_code == 400

    assert connection.close.call_count >= 5


def test_concurrent_event_transition(
    client, event_database
):
    _, events = event_database
    event_id = str(ObjectId())

    events.find_one.return_value = {
        "status": "active"
    }

    events.find_one_and_update.return_value = None

    response = client.post(
        f"/api/alerts/events/{event_id}/resolve"
    )

    assert response.status_code == 409


# --------------------------------------------------
# COMMENTAIRES ET SUSPENSION
# --------------------------------------------------

def test_event_comments(client, event_database):
    _, events = event_database
    event_id = str(ObjectId())

    url = f"/api/alerts/events/{event_id}/comments"

    assert client.post(
        "/api/alerts/events/invalid/comments",
        json={"comment": "ok"},
    ).status_code == 400

    for payload in (
        [],
        {},
        {"comment": 20},
        {"comment": " "},
        {"comment": "x" * 1001},
    ):
        assert client.post(
            url,
            json=payload,
        ).status_code == 400

    events.update_one.return_value.matched_count = 1

    response = client.post(
        url,
        json={"comment": "  Pris en charge  "},
    )

    assert response.status_code == 201
    assert response.json["comment"] == "Pris en charge"

    events.update_one.return_value.matched_count = 0

    assert client.post(
        url,
        json={"comment": "ok"},
    ).status_code == 404


def test_event_snooze(client, event_database):
    _, events = event_database
    event_id = str(ObjectId())

    url = f"/api/alerts/events/{event_id}/snooze"

    assert client.post(
        "/api/alerts/events/invalid/snooze",
        json={"minutes": 5},
    ).status_code == 400

    for payload in (
        [],
        {},
        {"minutes": 7},
        {"minutes": True},
    ):
        assert client.post(
            url,
            json=payload,
        ).status_code == 400

    events.find_one_and_update.return_value = {
        "status": "snoozed"
    }

    assert client.post(
        url,
        json={"minutes": 15},
    ).status_code == 200

    events.find_one_and_update.return_value = None
    events.find_one.return_value = None

    assert client.post(
        url,
        json={"minutes": 5},
    ).status_code == 404

    events.find_one.return_value = {
        "status": "resolved"
    }

    assert client.post(
        url,
        json={"minutes": 5},
    ).status_code == 409


def test_statistics_route(client, monkeypatch):
    monkeypatch.setattr(
        "app.services.alert_statistics.get_alert_statistics",
        lambda: {
            "active": 2,
            "resolved": 1,
        },
    )

    response = client.get(
        "/api/alerts/statistics"
    )

    assert response.status_code == 200
    assert response.json["active"] == 2
