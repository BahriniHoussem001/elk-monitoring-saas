
from datetime import datetime, timedelta, time, timezone

from pymongo import ASCENDING, DESCENDING

from app.services.mongo_service import get_mongo_database


def get_upload_collection():
    """Récupérer la collection MongoDB des importations."""

    return get_mongo_database()["uploads"]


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

def get_upload_history(
    page=1,
    per_page=10,
    status=None,
    date_from=None,
    date_to=None,
    sort_order="desc",
):
    """
    Récupérer l'historique des imports MongoDB.

    Fonctionnalités :
    - Pagination
    - Filtre par statut
    - Filtre par dates
    - Tri chronologique
    """

    collection = get_upload_collection()

    # 1. Construire les filtres MongoDB
    query = {}

    if status:
        query["status"] = status

    date_filter = {}

    if date_from:
        date_filter["$gte"] = datetime.combine(
            date_from,
            time.min,
            tzinfo=timezone.utc,
        )

    if date_to:
        date_filter["$lt"] = datetime.combine(
            date_to + timedelta(days=1),
            time.min,
            tzinfo=timezone.utc,
        )

    if date_filter:
        query["created_at"] = date_filter

    # 2. Nombre total de résultats
    total = collection.count_documents(query)

    # 3. Pagination
    skip = (page - 1) * per_page

    sort_direction = (
        ASCENDING if sort_order == "asc"
        else DESCENDING
    )

    # 4. Récupérer les documents
    documents = (
        collection.find(
            query,
            {
                "_id": 0,
                "upload_id": 1,
                "original_filename": 1,
                "format": 1,
                "size_bytes": 1,
                "created_at": 1,
                "status": 1,
                "expected_count": 1,
                "indexed_count": 1,
            },
        )
        .sort([
            ("created_at", sort_direction),
            ("upload_id", sort_direction),
        ])
        .skip(skip)
        .limit(per_page)
    )

    # 5. Préparer la réponse JSON
    results = []

    for document in documents:
        created_at = document.get("created_at")

        results.append({
            "upload_id": document.get("upload_id", ""),
            "filename": document.get(
                "original_filename", ""
            ),
            "format": document.get("format", ""),
            "size_bytes": document.get("size_bytes", 0),
            "created_at": (
                created_at.isoformat() + "Z"
                if created_at
                else None
            ),
            "status": document.get("status", "unknown"),
            "expected_count": document.get(
                "expected_count"
            ),
            "indexed_count": document.get(
                "indexed_count", 0
            ),
        })

    # 6. Résultat paginé
    return {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": (
            (total + per_page - 1) // per_page
        ),
        "results": results,
    }
