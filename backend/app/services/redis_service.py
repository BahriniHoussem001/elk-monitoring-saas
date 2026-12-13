

import hashlib
import json

import redis
from flask import current_app


CACHE_TTL_SECONDS = 60
CACHE_PREFIX = "elk:search:v1:"


def get_redis_client():
    """Créer un client Redis avec des délais de connexion limités."""

    return redis.Redis(
        host=current_app.config["REDIS_HOST"],
        port=6379,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def make_search_cache_key(filters):
    """Construire une clé unique à partir des paramètres de recherche."""

    serialized = json.dumps(
        filters,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    digest = hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()

    return f"{CACHE_PREFIX}{digest}"


def get_cached_search(filters):
    """Lire un résultat de recherche depuis Redis."""

    client = get_redis_client()

    try:
        key = make_search_cache_key(filters)
        cached = client.get(key)

        if cached is None:
            return None

        return json.loads(cached)
    finally:
        client.close()


def cache_search_result(filters, result):
    """Mettre un résultat de recherche en cache pendant 60 secondes."""

    client = get_redis_client()

    try:
        key = make_search_cache_key(filters)

        client.setex(
            key,
            CACHE_TTL_SECONDS,
            json.dumps(result, ensure_ascii=False),
        )
    finally:
        client.close()
