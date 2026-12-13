
from datetime import datetime, timezone

from pymongo import DESCENDING

from app.services.mongo_service import get_mongo_database


def get_search_history_collection():
    """Accéder à la collection search_history."""
    return get_mongo_database()["search_history"]


def initialize_search_history_indexes():
    """Créer un index sur la date des recherches."""

    collection = get_search_history_collection()

    collection.create_index([
        ("created_at", DESCENDING)
    ])


def save_search_history(filters, total_results):
    """Enregistrer une recherche dans MongoDB."""

    collection = get_search_history_collection()

    document = {
        "filters": filters,
        "total_results": total_results,
        "created_at": datetime.now(timezone.utc),
    }

    result = collection.insert_one(document)

    return str(result.inserted_id)


def get_recent_searches(limit=20):
    """Récupérer les recherches les plus récentes."""

    collection = get_search_history_collection()

    cursor = collection.find(
        {},
        {"_id": 0}
    ).sort(
        "created_at",
        DESCENDING
    ).limit(limit)

    return list(cursor)
