import base64
import json

from flask import current_app
from elasticsearch import Elasticsearch
from elasticsearch.helpers import scan



EXPORT_FIELDS = [
    "@timestamp",
    "level",
    "service",
    "endpoint",
    "status_code",
    "response_time_ms",
    "user_id",
    "message",
    "file_format",
    "source_file",
]

MAX_EXPORT_ROWS = 5000


def get_elasticsearch_client():
    """Créer un client Elasticsearch."""
    es_url = current_app.config["ELASTICSEARCH_URL"]

    return Elasticsearch(es_url, request_timeout=10)


def build_search_query(
    q=None,
    level=None,
    service=None,
    status_code=None,
    start_date=None,
    end_date=None,
):
    """Construire les filtres communs à la recherche et à l'export."""

    filters = []

    if q:
        filters.append({"match": {"message": q}})

    if level:
        filters.append({"term": {"level": level}})

    if service:
        filters.append({"term": {"service": service}})

    if status_code is not None:
        filters.append({"term": {"status_code": status_code}})

    if start_date or end_date:
        date_range = {}

        if start_date:
            date_range["gte"] = start_date

        if end_date:
            date_range["lte"] = end_date

        filters.append({
            "range": {"@timestamp": date_range}
        })

    if not filters:
        return {"match_all": {}}

    return {"bool": {"filter": filters}}


def search_logs(
    page=1,
    per_page=50,
    q=None,
    level=None,
    service=None,
    status_code=None,
    start_date=None,
    end_date=None,
):
    """Rechercher les logs avec pagination."""

    es = get_elasticsearch_client()

    query = build_search_query(
        q=q,
        level=level,
        service=service,
        status_code=status_code,
        start_date=start_date,
        end_date=end_date,
    )

    response = es.search(
        index="logs-*",
        from_=(page - 1) * per_page,
        size=per_page,
        track_total_hits=True,
        sort=[{"@timestamp": {"order": "desc"}}],
        query=query,
    )

    hits = response["hits"]

    logs = [
        {"id": hit["_id"], **hit["_source"]}
        for hit in hits["hits"]
    ]

    return {
        "total": hits["total"]["value"],
        "page": page,
        "per_page": per_page,
        "results": logs,
    }


def export_logs(
    q=None,
    level=None,
    service=None,
    status_code=None,
    start_date=None,
    end_date=None,
):
    """Récupérer les logs filtrés pour l'export CSV."""

    es = get_elasticsearch_client()

    query = build_search_query(
        q=q,
        level=level,
        service=service,
        status_code=status_code,
        start_date=start_date,
        end_date=end_date,
    )

    records = []

    for hit in scan(
        client=es,
        index="logs-*",
        query={
            "query": query,
            "_source": EXPORT_FIELDS,
        },
        size=500,
        scroll="2m",
    ):
        if len(records) >= MAX_EXPORT_ROWS:
            raise ValueError(
                "Export limité à 5000 logs. "
                "Veuillez affiner les filtres."
            )

        source = hit["_source"]

        records.append({
            field: source.get(field, "")
            for field in EXPORT_FIELDS
        })

    return records

def _encode_cursor(data):
    payload = json.dumps(data).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii")


def _decode_cursor(cursor):
    try:
        payload = base64.urlsafe_b64decode(cursor.encode("ascii"))
        return json.loads(payload)
    except (ValueError, TypeError, UnicodeDecodeError) as error:
        raise ValueError("Curseur de pagination invalide.") from error


def search_logs_cursor(
    per_page=5,
    cursor=None,
    q=None,
    level=None,
    service=None,
    status_code=None,
    start_date=None,
    end_date=None,
):
    es = get_elasticsearch_client()

    filters = {
        "q": q,
        "level": level,
        "service": service,
        "status_code": status_code,
        "start_date": start_date,
        "end_date": end_date,
    }

    query = build_search_query(**filters)

    if cursor:
        state = _decode_cursor(cursor)

        if state.get("filters") != filters:
            raise ValueError(
                "Les filtres doivent rester identiques entre les pages."
            )

        pit_id = state["pit_id"]
        search_after = state["search_after"]
    else:
        pit = es.open_point_in_time(
            index="logs-*",
            keep_alive="2m",
        )
        pit_id = pit["id"]
        search_after = None

    search_options = {
        "pit": {
            "id": pit_id,
            "keep_alive": "2m",
        },
        "query": query,
        "size": per_page,
        "sort": [
            {"@timestamp": {"order": "desc"}},
            {"_shard_doc": "asc"},
        ],
        "track_total_hits": True,
    }

    if search_after is not None:
        search_options["search_after"] = search_after

    response = es.search(**search_options)
    pit_id = response.get("pit_id", pit_id)

    hits = response["hits"]["hits"]

    results = [
        {"id": hit["_id"], **hit["_source"]}
        for hit in hits
    ]

    next_cursor = None

    if hits:
        next_cursor = _encode_cursor({
            "pit_id": pit_id,
            "search_after": hits[-1]["sort"],
            "filters": filters,
        })
    else:
        es.close_point_in_time(id=pit_id)

    return {
        "total": response["hits"]["total"]["value"],
        "count": len(results),
        "results": results,
        "next_cursor": next_cursor,
    }

