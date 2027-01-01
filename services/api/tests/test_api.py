from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready_endpoint():
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_environment_endpoint_has_expected_fields():
    response = client.get("/env")
    assert response.status_code == 200
    body = response.json()
    assert {"environment", "version", "uptime_seconds"} <= body.keys()
    assert body["uptime_seconds"] >= 0


def test_request_id_is_returned():
    response = client.get("/health", headers={"X-Request-ID": "test-request-123"})
    assert response.headers["X-Request-ID"] == "test-request-123"


def test_request_id_is_generated_when_missing():
    response = client.get("/health")
    assert response.headers.get("X-Request-ID")


def test_metrics_endpoint_uses_prometheus_format():
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "terraguard_http_requests_total" in response.text


def test_unknown_route_is_404():
    response = client.get("/does-not-exist")
    assert response.status_code == 404
