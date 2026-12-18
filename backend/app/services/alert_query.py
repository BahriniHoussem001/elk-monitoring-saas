
import json

from elasticsearch import Elasticsearch
from flask import current_app


MAX_QUERY_LENGTH = 5000
FORBIDDEN_KEYS = {"script", "script_score", "percolate"}


def validate_alert_query(query):
    """Validate a read-only Elasticsearch Query DSL object."""

    if isinstance(query, str):
        if len(query) > MAX_QUERY_LENGTH:
            raise ValueError("Requete trop longue.")

        try:
            query = json.loads(query)
        except json.JSONDecodeError:
            raise ValueError("JSON invalide.")

    if not isinstance(query, dict) or not query:
        raise ValueError("La requete doit etre un objet JSON.")

    if len(json.dumps(query)) > MAX_QUERY_LENGTH:
        raise ValueError("Requete trop longue.")

    if "query" in query or "aggs" in query or "size" in query:
        raise ValueError(
            "Saisir uniquement la condition Query DSL, "
            "sans query, aggs ou size."
        )

    def check(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in FORBIDDEN_KEYS:
                    raise ValueError(
                        f"Operateur non autorise : {key}"
                    )
                check(value)

        elif isinstance(node, list):
            for value in node:
                check(value)

    check(query)
    return query


def count_custom_query(query, window_minutes, service=""):
    """Count logs matching a custom Query DSL condition."""

    query = validate_alert_query(query)

    if (
        type(window_minutes) is not int
        or window_minutes not in (5, 15, 60, 1440)
    ):
        raise ValueError("Fenetre temporelle invalide.")

    filters = [
        {
            "range": {
                "timestamp": {
                    "gte": f"now-{window_minutes}m",
                    "lte": "now",
                }
            }
        },
        query,
    ]

    if service:
        filters.append({"term": {"service": service}})

    es = Elasticsearch(
        current_app.config["ELASTICSEARCH_URL"],
        request_timeout=10,
    )

    try:
        response = es.search(
            index="logs-*",
            query={"bool": {"filter": filters}},
            size=0,
            track_total_hits=True,
        )

        return int(response["hits"]["total"]["value"])

    finally:
        es.close()
