
"""Tests des imports de logs sans MongoDB ni Elasticsearch reels."""

import hashlib
import io
import json
from datetime import date
from unittest.mock import MagicMock

import pytest
from pymongo.errors import DuplicateKeyError, PyMongoError

from app import create_app
from app.routes import uploads as routes
from app.services import upload_service


CSV_HEADER = (
    "timestamp,level,service,endpoint,status_code,"
    "response_time_ms,user_id,message\n"
)
CSV_ROW = (
    "2026-12-21T10:00:00Z,ERROR,api,/login,500,250,u1,Echec\n"
)
CSV_DATA = (CSV_HEADER + CSV_ROW).encode("utf-8")

LOG = {
    "timestamp": "2026-12-21T10:00:00Z",
    "level": "INFO",
    "service": "api",
    "endpoint": "/health",
    "status_code": 200,
    "response_time_ms": 120,
    "user_id": "u1",
    "message": "OK",
}


@pytest.fixture
def client(tmp_path):
    app = create_app()
    app.testing = True
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    return app.test_client()


def post_file(client, endpoint, content, filename="logs.csv"):
    return client.post(
        endpoint,
        data={"file": (io.BytesIO(content), filename)},
        content_type="multipart/form-data",
    )


# --------------------------------------------------
# PREVISUALISATION ET VALIDATION
# --------------------------------------------------

@pytest.mark.parametrize("filename,content", [
    ("logs.csv", CSV_DATA),
    ("logs.json", (json.dumps(LOG) + "\n").encode()),
    (
        "logs.txt",
        b"2026-12-21T10:00:00Z | INFO | api | "
        b"/health | 200 | 120 | u1 | OK\n",
    ),
])
def test_preview_valid_formats(client, filename, content):
    response = post_file(
        client, "/api/uploads/preview", content, filename
    )

    assert response.status_code == 200
    assert response.json["filename"] == filename
    assert response.json["sha256"] == hashlib.sha256(
        content
    ).hexdigest()
    assert len(response.json["preview"]) == 1


@pytest.mark.parametrize("filename,content", [
    ("file.exe", b"not allowed"),
    ("logs.csv", b""),
    ("logs.csv", CSV_HEADER.encode()),
    ("logs.csv", b"abc,def\n1,2\n"),
    ("logs.csv", CSV_DATA.replace(b",500,", b",bad,")),
    ("logs.csv", CSV_DATA.replace(b",250,", b",inf,")),
    ("logs.csv", CSV_DATA.replace(b",u1,", b",,")),
    ("logs.csv", b"\xff\xfe"),
    ("logs.json", b"not-json\n"),
    ("logs.json", b"[1,2,3]\n"),
    ("logs.json", b'{"message":"only"}\n'),
    ("logs.txt", b"bad|line\n"),
    (
        "logs.txt",
        b"2026-12-21T10:00:00Z | DEBUG | api | "
        b"/ | 200 | 120 | u1 | OK\n",
    ),
    (
        "logs.txt",
        b"bad-date | INFO | api | / | 200 | "
        b"120 | u1 | OK\n",
    ),
    (
        "logs.txt",
        b"2026-12-21T10:00:00Z | INFO | api | "
        b"/ | 99 | 120 | u1 | OK\n",
    ),
])
def test_preview_rejects_invalid_files(
    client, filename, content
):
    response = post_file(
        client, "/api/uploads/preview", content, filename
    )

    assert response.status_code == 400


def test_preview_limits_size_and_rows(client, monkeypatch):
    monkeypatch.setattr(routes, "MAX_FILE_SIZE", 10)

    assert post_file(
        client, "/api/uploads/preview", CSV_DATA
    ).status_code == 413

    monkeypatch.setattr(
        routes, "MAX_FILE_SIZE", 100 * 1024 * 1024
    )

    data = (CSV_HEADER + CSV_ROW * 12).encode()

    response = post_file(
        client, "/api/uploads/preview", data
    )

    assert response.status_code == 200
    assert len(response.json["preview"]) == 10


# --------------------------------------------------
# CONFIRMATION D'IMPORT
# --------------------------------------------------

def test_confirm_success(client, tmp_path, monkeypatch):
    find = MagicMock(return_value=None)
    save = MagicMock()

    monkeypatch.setattr(
        routes, "find_existing_upload", find
    )
    monkeypatch.setattr(
        routes, "save_upload_metadata", save
    )

    sha = hashlib.sha256(CSV_DATA).hexdigest()

    response = post_file(
        client,
        f"/api/uploads/confirm?sha256={sha}",
        CSV_DATA,
    )

    assert response.status_code == 201
    assert response.json["status"] == "saved"

    saved_path = tmp_path / response.json["filename"]
    assert saved_path.read_bytes() == CSV_DATA
    assert list(tmp_path.glob("*.part")) == []

    find.assert_called_once_with(sha)
    assert save.call_args.kwargs["expected_count"] == 1


@pytest.mark.parametrize("case,expected", [
    ("invalid_sha", 400),
    ("mismatch", 400),
    ("duplicate", 409),
    ("lookup_error", 503),
    ("save_duplicate", 409),
    ("save_error", 503),
])
def test_confirm_rejects_invalid_import(
    client, tmp_path, monkeypatch, case, expected
):
    sha = hashlib.sha256(CSV_DATA).hexdigest()

    if case == "invalid_sha":
        sha = "invalid"

    elif case == "mismatch":
        sha = "0" * 64

    elif case == "duplicate":
        monkeypatch.setattr(
            routes,
            "find_existing_upload",
            lambda _: {"upload_id": "x"},
        )

    elif case == "lookup_error":
        monkeypatch.setattr(
            routes,
            "find_existing_upload",
            MagicMock(
                side_effect=PyMongoError("offline")
            ),
        )

    else:
        monkeypatch.setattr(
            routes, "find_existing_upload", lambda _: None
        )

        exception = (
            DuplicateKeyError("already exists")
            if case == "save_duplicate"
            else PyMongoError("offline")
        )

        monkeypatch.setattr(
            routes,
            "save_upload_metadata",
            MagicMock(side_effect=exception),
        )

    response = post_file(
        client,
        f"/api/uploads/confirm?sha256={sha}",
        CSV_DATA,
    )

    assert response.status_code == expected
    assert list(tmp_path.iterdir()) == []


def test_confirm_rolls_back_when_publication_fails(
    client, tmp_path, monkeypatch
):
    collection = MagicMock()

    monkeypatch.setattr(
        routes, "find_existing_upload", lambda _: None
    )
    monkeypatch.setattr(
        routes, "save_upload_metadata", MagicMock()
    )
    monkeypatch.setattr(
        routes,
        "get_upload_collection",
        lambda: collection,
    )
    monkeypatch.setattr(
        routes.os,
        "replace",
        MagicMock(side_effect=OSError("disk")),
    )

    sha = hashlib.sha256(CSV_DATA).hexdigest()

    response = post_file(
        client,
        f"/api/uploads/confirm?sha256={sha}",
        CSV_DATA,
    )

    assert response.status_code == 500
    collection.delete_one.assert_called_once()
    assert list(tmp_path.iterdir()) == []


# --------------------------------------------------
# STATUT D'INDEXATION
# --------------------------------------------------

@pytest.mark.parametrize("expected,indexed,status", [
    (4, 4, "indexed"),
    (4, 0, "saved"),
    (4, 2, "indexing"),
    (4, 5, "count_mismatch"),
    (None, 2, "unknown"),
])
def test_upload_status(
    client, monkeypatch, expected, indexed, status
):
    collection = MagicMock()
    collection.find_one.return_value = {
        "stored_filename": "stored.csv",
        "expected_count": expected,
    }

    es = MagicMock()
    es.count.return_value = {"count": indexed}

    monkeypatch.setattr(
        routes,
        "get_upload_collection",
        lambda: collection,
    )
    monkeypatch.setattr(
        routes, "Elasticsearch", lambda *_: es
    )

    response = client.get(
        "/api/uploads/upload-1/status"
    )

    assert response.status_code == 200
    assert response.json["status"] == status
    assert response.json["indexed_count"] == indexed

    es.count.assert_called_once()
    collection.update_one.assert_called_once()


def test_upload_status_missing_or_unavailable(
    client, monkeypatch
):
    collection = MagicMock()

    monkeypatch.setattr(
        routes,
        "get_upload_collection",
        lambda: collection,
    )

    collection.find_one.return_value = None

    assert client.get(
        "/api/uploads/missing/status"
    ).status_code == 404

    collection.find_one.side_effect = PyMongoError(
        "offline"
    )

    assert client.get(
        "/api/uploads/missing/status"
    ).status_code == 503

    collection.find_one.side_effect = None
    collection.find_one.return_value = {
        "stored_filename": "a.csv",
        "expected_count": 2,
    }

    collection.update_one.side_effect = PyMongoError(
        "offline"
    )

    es = MagicMock()
    es.count.return_value = {"count": 2}

    monkeypatch.setattr(
        routes, "Elasticsearch", lambda *_: es
    )

    assert client.get(
        "/api/uploads/upload-1/status"
    ).status_code == 503


# --------------------------------------------------
# HISTORIQUE D'IMPORTATION
# --------------------------------------------------

def test_upload_history_api(client, monkeypatch):
    lookup = MagicMock(return_value={
        "page": 2,
        "per_page": 5,
        "total": 0,
        "total_pages": 0,
        "results": [],
    })

    monkeypatch.setattr(
        routes, "get_upload_history", lookup
    )

    response = client.get(
        "/api/uploads/history"
        "?page=2&per_page=5&status=indexed"
        "&sort_order=asc"
        "&date_from=2026-12-01"
        "&date_to=2026-12-21"
    )

    assert response.status_code == 200
    assert response.json["page"] == 2

    kwargs = lookup.call_args.kwargs
    assert kwargs["status"] == "indexed"
    assert kwargs["sort_order"] == "asc"
    assert kwargs["date_from"] == date(2026, 12, 1)

    response = client.get(
        "/api/uploads/history"
        "?date_from=2026-12-21"
        "&date_to=2026-12-01"
    )

    assert response.status_code == 400


# --------------------------------------------------
# SERVICE DE STOCKAGE MONGODB
# --------------------------------------------------

def test_upload_service_mongo_metadata(monkeypatch):
    collection = MagicMock()

    monkeypatch.setattr(
        upload_service,
        "get_upload_collection",
        lambda: collection,
    )

    upload_service.initialize_upload_indexes()
    assert collection.create_index.call_count == 2

    collection.find_one.return_value = {
        "upload_id": "u1"
    }

    assert upload_service.find_existing_upload(
        "sha"
    ) == {"upload_id": "u1"}

    collection.find_one.assert_called_with({
        "sha256": "sha"
    })

    item = upload_service.save_upload_metadata(
        "u1",
        "original.csv",
        "stored.csv",
        "sha",
        "csv",
        100,
        3,
    )

    assert item["upload_id"] == "u1"
    assert item["expected_count"] == 3
    assert item["status"] == "saved"

    collection.insert_one.assert_called_once_with(
        item
    )


def test_upload_service_history_filters_and_pagination(
    monkeypatch
):
    collection = MagicMock()

    monkeypatch.setattr(
        upload_service,
        "get_upload_collection",
        lambda: collection,
    )

    collection.count_documents.return_value = 6

    collection.find.return_value.sort.return_value.skip.return_value.limit.return_value = [
        {
            "upload_id": "u2",
            "original_filename": "logs.csv",
            "format": "csv",
            "size_bytes": 20,
            "status": "indexed",
            "expected_count": 2,
            "indexed_count": 2,
        }
    ]

    result = upload_service.get_upload_history(
        page=2,
        per_page=5,
        status="indexed",
        date_from=date(2026, 12, 1),
        date_to=date(2026, 12, 21),
        sort_order="asc",
    )

    assert result["page"] == 2
    assert result["total_pages"] == 2
    assert result["results"][0]["filename"] == "logs.csv"

    query = collection.count_documents.call_args.args[0]

    assert query["status"] == "indexed"
    assert "$gte" in query["created_at"]
    assert "$lt" in query["created_at"]

    collection.find.return_value.sort.return_value.skip.assert_called_once_with(
        5
    )
