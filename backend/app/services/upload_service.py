
from datetime import datetime, timezone

from flask import current_app
from pymongo import MongoClient, ASCENDING


def get_upload_collection():
    """Récupérer la collection MongoDB des importations."""

    mongo_uri = current_app.config["MONGO_URI"]

    client = MongoClient(
        mongo_uri,
        serverSelectionTimeoutMS=3000
    )

    database = client["elk_monitoring"]

    collection = database["uploads"]

    return collection

    database = client.get_default_database()

    if database is None:
        database = client["elk_monitoring"]

    collection = database["uploads"]

    return collection


def initialize_upload_indexes():
    """Créer les index utiles à la recherche des imports."""

    collection = get_upload_collection()

    collection.create_index(
        [("upload_id", ASCENDING)],
        unique=True
    )

    collection.create_index(
        [("sha256", ASCENDING)],
        unique=True
    )


def find_existing_upload(sha256):
    """Rechercher un fichier déjà importé."""

    collection = get_upload_collection()

    return collection.find_one({"sha256": sha256})


def save_upload_metadata(
    upload_id,
    original_filename,
    stored_filename,
    sha256,
    file_format,
    size_bytes,
    expected_count,
):
    """Enregistrer les métadonnées d'une importation."""

    collection = get_upload_collection()

    document = {
        "upload_id": upload_id,
        "original_filename": original_filename,
        "stored_filename": stored_filename,
        "sha256": sha256,
        "format": file_format,
        "size_bytes": size_bytes,
        "created_at": datetime.now(timezone.utc),
        "status": "saved",
        "expected_count": expected_count,
    }

    collection.insert_one(document)

    return document
