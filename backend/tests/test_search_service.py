
"""Tests de recherche avec Elasticsearch simule."""

import base64
from unittest.mock import MagicMock

import pytest

from app import create_app
from app.services import search_service as service


def test_build_search_query_with_all_filters():
    assert service.build_search_query() == {
        "match_all": {}
    }

    query = service.build_search_query(
        q="failure",
        level="ERROR",
        service="payment",
        status_code=500,
        start_date="2026-12-01",
        end_date="2026-12-21",
    )

    filters = query["bool"]["filter"]

    assert {"match": {"message": "failure"}} in filters
    assert {"term": {"level": "ERROR"}} in filters
    assert {"term": {"service": "payment"}} in filters
    assert {"term": {"status_code": 500}} in filters

    assert {
        "range": {
            "@timestamp": {
                "gte": "2026-12-01",
                "lte": "2026-12-21",
            }
        }
    } in filters


def test_get_elasticsearch_client(monkeypatch):
    factory = MagicMock()

    monkeypatch.setattr(
        service, "Elasticsearch", factory
    )

    app = create_app()
    app.config["ELASTICSEARCH_URL"] = "http://es:9200"

    with app.app_context():
        service.get_elasticsearch_client()

    factory.assert_called_once_with(
        "http://es:9200",
        request_timeout=10,
    )


def test_search_logs_pagination(monkeypatch):
    es = MagicMock()

    es.search.return_value = {
        "hits": {
            "total": {"value": 1},
            "hits": [{
                "_id": "log-1",
                "_source": {
                    "message": "failed",
                    "level": "ERROR",
                },
            }],
        }
    }

    monkeypatch.setattr(
        service,
        "get_elasticsearch_client",
        lambda: es,
    )

    result = service.search_logs(
        page=2,
        per_page=10,
        level="ERROR",
    )

    assert result["total"] == 1
    assert result["results"][0]["id"] == "log-1"
    assert result["results"][0]["message"] == "failed"

    assert es.search.call_args.kwargs["from_"] == 10

    assert es.search.call_args.kwargs["query"] == {
        "bool": {
            "filter": [
                {"term": {"level": "ERROR"}}
            ]
        }
    }


def test_export_logs_and_limit(monkeypatch):
    es = MagicMock()

    scan_mock = MagicMock(return_value=[
        {
            "_source": {
                "message": "first",
                "level": "INFO",
            }
        },
        {
            "_source": {
                "message": "second",
                "level": "ERROR",
            }
        },
    ])

    monkeypatch.setattr(
        service,
        "get_elasticsearch_client",
        lambda: es,
    )
    monkeypatch.setattr(
        service, "scan", scan_mock
    )

    result = service.export_logs(level="INFO")

    assert len(result) == 2
    assert result[0]["message"] == "first"
    assert result[0]["service"] == ""

    assert scan_mock.call_args.kwargs["query"]["query"] == {
        "bool": {
            "filter": [
                {"term": {"level": "INFO"}}
            ]
        }
    }

    # Simuler une limite plus petite pour tester
    # le refus sans generer 5001 documents.
    monkeypatch.setattr(
        service, "MAX_EXPORT_ROWS", 1
    )

    with pytest.raises(ValueError, match="Export"):
        service.export_logs()


def test_search_cursor_first_and_last_page(monkeypatch):
    es = MagicMock()

    es.open_point_in_time.return_value = {
        "id": "pit-original"
    }

    es.search.return_value = {
        "pit_id": "pit-updated",
        "hits": {
            "total": {"value": 1},
            "hits": [{
                "_id": "log-1",
                "_source": {
                    "message": "warning"
                },
                "sort": [
                    "2026-12-21T10:00:00Z",
                    1,
                ],
            }],
        },
    }

    monkeypatch.setattr(
        service,
        "get_elasticsearch_client",
        lambda: es,
    )

    first = service.search_logs_cursor(
        per_page=1,
        level="WARNING",
    )

    assert first["count"] == 1
    assert first["results"][0]["id"] == "log-1"
    assert first["next_cursor"]

    assert service._decode_cursor(
        first["next_cursor"]
    )["pit_id"] == "pit-updated"

    es.open_point_in_time.assert_called_once()

    es.search.return_value = {
        "hits": {
            "total": {"value": 1},
            "hits": [],
        }
    }

    last = service.search_logs_cursor(
        per_page=1,
        level="WARNING",
        cursor=first["next_cursor"],
    )

    assert last["count"] == 0
    assert last["next_cursor"] is None

    assert es.search.call_args.kwargs[
        "search_after"
    ] == [
        "2026-12-21T10:00:00Z",
        1,
    ]

    es.close_point_in_time.assert_called_once_with(
        id="pit-updated"
    )


def test_search_cursor_rejects_changed_filters(
    monkeypatch
):
    es = MagicMock()

    monkeypatch.setattr(
        service,
        "get_elasticsearch_client",
        lambda: es,
    )

    cursor = service._encode_cursor({
        "pit_id": "pit-1",
        "search_after": [1],
        "filters": {"level": "ERROR"},
    })

    with pytest.raises(ValueError, match="filtres"):
        service.search_logs_cursor(
            cursor=cursor,
            level="INFO",
        )

    malformed = base64.urlsafe_b64encode(
        b"not-json"
    ).decode("ascii")

    with pytest.raises(ValueError, match="Curseur"):
        service._decode_cursor(malformed)
