
import json
from urllib.request import urlopen

import redis
from flask import current_app
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from app.services.mongo_service import get_mongo_database
from app.services.search_service import get_elasticsearch_client


def check_elasticsearch():
    """Vérifier la santé du cluster Elasticsearch."""

    es = get_elasticsearch_client()
    health = es.cluster.health()

    cluster_status = health["status"]

    if cluster_status in ("green", "yellow"):
        return {
            "name": "Elasticsearch",
            "status": "online",
            "detail": f"Cluster {cluster_status}",
        }

    return {
        "name": "Elasticsearch",
        "status": "degraded",
        "detail": f"Cluster {cluster_status}",
    }


def check_logstash():
    """Vérifier l'API Logstash et ses pipelines déclarés."""

    with urlopen(
        "http://logstash:9600/_node/pipelines",
        timeout=3,
    ) as response:
        data = json.load(response)

    pipelines = list(data.get("pipelines", {}).keys())

    if pipelines:
        return {
            "name": "Logstash",
            "status": "online",
            "detail": f"Pipelines : {', '.join(pipelines)}",
        }

    return {
        "name": "Logstash",
        "status": "degraded",
        "detail": "Aucun pipeline déclaré",
    }


def check_kibana():
    """Vérifier l'état général de Kibana."""

    with urlopen(
        "http://kibana:5601/api/status",
        timeout=3,
    ) as response:
        data = json.load(response)

    level = (
        data.get("status", {})
        .get("overall", {})
        .get("level", "unknown")
    )

    return {
        "name": "Kibana",
        "status": (
            "online" if level == "available"
            else "degraded"
        ),
        "detail": f"État : {level}",
    }


def check_mongodb():
    """Vérifier la connexion MongoDB."""

    database = get_mongo_database()

    database.client.admin.command("ping")

    return {
        "name": "MongoDB",
        "status": "online",
        "detail": "Connexion opérationnelle",
    }


def check_redis():
    """Vérifier la connexion Redis."""

    client = redis.Redis(
        host=current_app.config["REDIS_HOST"],
        port=6379,
        socket_connect_timeout=2,
        socket_timeout=2,
    )

    try:
        client.ping()
    finally:
        client.close()

    return {
        "name": "Redis",
        "status": "online",
        "detail": "Connexion opérationnelle",
    }


def check_flask():
    """Confirmer que Flask exécute les contrôles."""

    return {
        "name": "Flask (Web)",
        "status": "online",
        "detail": "API opérationnelle",
    }


def get_services_health():
    """Récupérer l'état des six services."""

    checks = [
        ("Elasticsearch", check_elasticsearch),
        ("Logstash", check_logstash),
        ("Kibana", check_kibana),
        ("MongoDB", check_mongodb),
        ("Redis", check_redis),
        ("Flask (Web)", check_flask),
    ]

    results = []

    for name, check_function in checks:
        try:
            result = check_function()

        except Exception:
            current_app.logger.exception(
                "Contrôle du service %s impossible.",
                name,
            )

            result = {
                "name": name,
                "status": "offline",
                "detail": "Contrôle indisponible",
            }

        results.append(result)

    return {
        "count": len(results),
        "services": results,
    }

