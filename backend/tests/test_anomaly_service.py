
"""Tests automatises du module de detection ML."""

import pytest
from unittest.mock import patch

from app import create_app
from app.services.anomaly_service import detect_anomalies


def test_isolation_forest_detects_outlier():
    values = [180 + ((i * 7) % 13) for i in range(49)]
    values.append(9000)

    result = detect_anomalies(values)

    assert result["model"] == "IsolationForest"
    assert result["total_analyzed"] == 50
    assert result["anomaly_count"] >= 1

    assert any(
        item["response_time_ms"] == 9000
        for item in result["anomalies"]
    )


def test_insufficient_samples():
    with pytest.raises(ValueError):
        detect_anomalies([100, 200, 300])


@pytest.mark.parametrize(
    "invalid_value",
    [-1, float("nan"), float("inf"), True, "invalid"],
)
def test_invalid_latency_values(invalid_value):
    values = [200] * 19 + [invalid_value]

    with pytest.raises(ValueError):
        detect_anomalies(values)


def test_anomalies_api_success():
    app = create_app()
    app.testing = True

    fake_result = {
        "model": "IsolationForest",
        "source": "logs-*",
        "total_analyzed": 50,
        "median_response_time_ms": 200,
        "anomaly_count": 1,
        "anomalies": [
            {
                "document_id": "test-001",
                "service": "payment-api",
                "response_time_ms": 9000,
                "anomaly_score": 0.31,
            }
        ],
    }

    with patch(
        "app.routes.anomalies.detect_elasticsearch_anomalies",
        return_value=fake_result,
    ):
        response = app.test_client().get(
            "/api/anomalies?limit=50"
        )

    assert response.status_code == 200

    data = response.get_json()
    assert data["total_analyzed"] == 50
    assert data["anomaly_count"] == 1


def test_anomalies_api_invalid_limit():
    app = create_app()
    app.testing = True

    response = app.test_client().get(
        "/api/anomalies?limit=invalid"
    )

    assert response.status_code == 400
