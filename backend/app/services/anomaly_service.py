
"""Detection simple d'anomalies avec Isolation Forest."""

from math import isfinite
from statistics import median

from sklearn.ensemble import IsolationForest


def detect_anomalies(latencies_ms):
    """
    Detecter les temps de reponse inhabituels.

    latencies_ms : liste de temps de reponse en millisecondes.
    """

    if not isinstance(latencies_ms, list) or len(latencies_ms) < 20:
        raise ValueError(
            "Au moins 20 temps de reponse sont necessaires."
        )

    if any(
        type(value) not in (int, float)
        or not isfinite(value)
        or value < 0
        for value in latencies_ms
    ):
        raise ValueError(
            "Les temps de reponse doivent etre des nombres positifs."
        )

    values = [float(value) for value in latencies_ms]
    samples = [[value] for value in values]

    model = IsolationForest(
        n_estimators=100,
        contamination=0.05,
        random_state=42,
    )

    predictions = model.fit_predict(samples)
    scores = model.decision_function(samples)

    anomalies = []

    for index, prediction in enumerate(predictions):
        if prediction == -1:
            anomalies.append({
                "index": index,
                "response_time_ms": values[index],
                "anomaly_score": round(
                    max(0.0, -float(scores[index])), 4
                ),
            })

    return {
        "model": "IsolationForest",
        "total_analyzed": len(values),
        "median_response_time_ms": median(values),
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
    }


def detect_elasticsearch_anomalies(limit=500):
    """Detecter les anomalies dans les logs Elasticsearch."""

    import os
    from elasticsearch import Elasticsearch

    if type(limit) is not int or not 20 <= limit <= 1000:
        raise ValueError("Limite invalide (20 a 1000).")

    es = Elasticsearch(
        os.getenv(
            "ELASTICSEARCH_URL",
            "http://elasticsearch:9200",
        )
    )

    try:
        response = es.search(
            index="logs-*",
            size=limit,
            query={
                "exists": {"field": "response_time_ms"}
            },
            sort=[
                {
                    "@timestamp": {
                        "order": "desc",
                        "unmapped_type": "date",
                    }
                }
            ],
            source_includes=[
                "@timestamp",
                "response_time_ms",
                "service",
                "message",
            ],
        )
    finally:
        es.close()

    samples = []
    latencies = []

    for hit in response["hits"]["hits"]:
        source = hit.get("_source", {})
        raw_value = source.get("response_time_ms")

        try:
            if isinstance(raw_value, bool):
                continue

            value = float(raw_value)

            if not isfinite(value) or value < 0:
                continue

        except (ValueError, TypeError):
            continue

        samples.append(hit)
        latencies.append(value)

    if len(latencies) < 20:
        raise ValueError(
            "Pas assez de logs exploitables pour le modele."
        )

    result = detect_anomalies(latencies)
    enriched_anomalies = []

    for anomaly in result["anomalies"]:
        hit = samples[anomaly["index"]]
        source = hit["_source"]

        enriched_anomalies.append({
            "document_id": hit["_id"],
            "index_name": hit["_index"],
            "timestamp": source.get("@timestamp"),
            "service": source.get("service"),
            "response_time_ms": anomaly["response_time_ms"],
            "anomaly_score": anomaly["anomaly_score"],
            "message": str(source.get("message", ""))[:200],
        })

    result["source"] = "logs-*"
    result["anomalies"] = enriched_anomalies

    return result
