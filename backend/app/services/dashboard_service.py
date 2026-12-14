
from datetime import datetime, timezone

from app.services.mongo_service import get_mongo_database
from app.services.search_service import get_elasticsearch_client



def get_dashboard_summary():
    """Récupérer les quatre indicateurs du Dashboard."""

    es = get_elasticsearch_client()

    # 1. Total de logs
    total_logs = es.count(
        index="logs-*",
        query={"match_all": {}},
    )["count"]

    # 2. Logs datant d'aujourd'hui (UTC)
    today = datetime.now(timezone.utc).date().isoformat()

    today_logs = es.count(
        index="logs-*",
        query={
            "range": {
                "@timestamp": {
                    "gte": f"{today}T00:00:00Z",
                    "lte": "now",
                }
            }
        },
    )["count"]

    # 3. Logs ERROR ou CRITICAL
    error_logs = es.count(
        index="logs-*",
        query={
            "terms": {
                "level": ["ERROR", "CRITICAL"]
            }
        },
    )["count"]

    # 4. Nombre d'imports MongoDB
    database = get_mongo_database()

    imported_files = database[
        "uploads"
    ].count_documents({})

    return {
        "total_logs": total_logs,
        "today_logs": today_logs,
        "error_logs": error_logs,
        "imported_files": imported_files,
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

def get_recent_imports(limit=5):
    """Récupérer les derniers fichiers importés depuis MongoDB."""

    database = get_mongo_database()
    collection = database["uploads"]

    documents = collection.find(
        {},
        {
            "_id": 0,
            "upload_id": 1,
            "original_filename": 1,
            "format": 1,
            "expected_count": 1,
            "status": 1,
            "created_at": 1,
        },
    ).sort("created_at", -1).limit(limit)

    results = []

    for document in documents:
        created_at = document.get("created_at")

        results.append({
            "upload_id": document.get("upload_id", ""),
            "filename": document.get("original_filename", ""),
            "format": document.get("format", ""),
            "logs": document.get("expected_count", 0),
            "status": document.get("status", "unknown"),
            "created_at": (
                created_at.isoformat() + "Z"
                if created_at
                else None
            ),
        })

    return {
        "count": len(results),
        "results": results,
    }


def get_dashboard_charts():
    """Calculer les statistiques quotidiennes des logs."""

    es = get_elasticsearch_client()

    response = es.search(
        index="logs-*",
        size=0,
        aggs={
            "daily_stats": {
                "date_histogram": {
                    "field": "@timestamp",
                    "calendar_interval": "day",
                    "format": "yyyy-MM-dd",
                    "time_zone": "UTC",
                    "min_doc_count": 0,
                },
                "aggs": {
                    "average_response_time": {
                        "avg": {
                            "field": "response_time_ms"
                        }
                    },
                    "http_5xx": {
                        "filter": {
                            "range": {
                                "status_code": {
                                    "gte": 500,
                                    "lte": 599,
                                }
                            }
                        }
                    },
                    "unique_users": {
                        "cardinality": {
                            "field": "user_id"
                        }
                    },
                },
            }
        },
    )

    results = []

    buckets = response["aggregations"]["daily_stats"]["buckets"]

    for bucket in buckets:
        average = bucket["average_response_time"]["value"]

        results.append({
            "date": bucket["key_as_string"],
            "total_logs": bucket["doc_count"],
            "average_response_ms": (
                round(average, 2)
                if average is not None
                else None
            ),
            "http_5xx": bucket["http_5xx"]["doc_count"],
            "unique_users": bucket["unique_users"]["value"],
        })

    return {
        "granularity": "day",
        "timezone": "UTC",
        "count": len(results),
        "results": results,
    }
