import json

import pytest
from fastapi.testclient import TestClient

from app import main, telemetry


@pytest.fixture(autouse=True)
def clean_db():
    main._db.clear()
    yield
    main._db.clear()


client = TestClient(main.app)


def create(title="Write Dockerfile", **extra):
    r = client.post("/tasks", json={"title": title, **extra})
    assert r.status_code == 201
    return r.json()


def test_health_and_ready():
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/ready").json()["status"] == "ready"


def test_create_and_get_task():
    task = create(description="multi-stage, non-root")
    assert task["done"] is False and len(task["id"]) == 8
    assert client.get(f"/tasks/{task['id']}").json()["title"] == "Write Dockerfile"


def test_list_and_filter():
    a, _ = create("a"), create("b")
    client.patch(f"/tasks/{a['id']}", json={"done": True})
    assert len(client.get("/tasks").json()) == 2
    assert [t["title"] for t in client.get("/tasks?done=true").json()] == ["a"]


def test_update_task():
    task = create()
    r = client.patch(f"/tasks/{task['id']}", json={"title": "Write K8s manifests", "done": True})
    assert r.status_code == 200
    assert r.json()["title"] == "Write K8s manifests" and r.json()["done"] is True


def test_delete_task():
    task = create()
    assert client.delete(f"/tasks/{task['id']}").status_code == 204
    assert client.get(f"/tasks/{task['id']}").status_code == 404


@pytest.mark.parametrize("payload", [{}, {"title": ""}, {"title": "x" * 121}])
def test_validation_errors(payload):
    assert client.post("/tasks", json=payload).status_code == 422


def test_unknown_task_returns_404():
    assert client.get("/tasks/nope").status_code == 404
    assert client.patch("/tasks/nope", json={"done": True}).status_code == 404


def test_request_id_is_propagated():
    assert client.get("/health", headers={"X-Request-ID": "abc"}).headers["X-Request-ID"] == "abc"
    assert len(client.get("/health").headers["X-Request-ID"]) == 32


def test_metrics_endpoint_exposes_red_metrics():
    create()
    body = client.get("/metrics").text
    assert 'http_requests_total{method="POST",route="/tasks",status="201"}' in body
    assert "http_request_duration_seconds_bucket" in body
    assert 'taskflow_tasks{done="false"} 1.0' in body


def test_structured_log_is_json(caplog):
    with caplog.at_level("INFO", logger=telemetry.SERVICE):
        create("log me")
    record = [r for r in caplog.records if r.getMessage() == "request"][-1]
    entry = json.loads(telemetry.JsonFormatter().format(record))
    assert entry["method"] == "POST" and entry["status"] == 201 and "duration_ms" in entry
    assert entry["level"] == "INFO" and entry["service"] == "taskflow-api"


def test_unhandled_error_returns_json_500():
    @main.app.get("/boom")
    def boom():
        raise RuntimeError("kaboom")

    r = client.get("/boom")
    assert r.status_code == 500 and r.json() == {"detail": "internal server error"}


def test_security_headers_and_iso_timestamp():
    r = client.post("/tasks", json={"title": "headers"})
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert r.json()["created_at"].endswith(("Z", "+00:00"))  # ISO 8601, not a Unix timestamp
