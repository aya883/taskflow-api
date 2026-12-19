# TaskFlow API

![CI/CD](https://github.com/aya883/taskflow-api/actions/workflows/ci-cd.yml/badge.svg)
![Docker](https://img.shields.io/docker/v/ayach498/taskflow-api?label=docker%20hub)

A small task-management REST API, built to practise DevOps end to end: tests, containers, a CI/CD pipeline,
Kubernetes, observability (metrics, logs, traces) and security scanning (SAST and DAST).

```
 developer ──PR──▶ GitHub ──▶ GitHub Actions ─────────────────────────────────────────────────────┐
                              │ 1 lint+test │ 2 SAST │ 3 build+image scan+push │ 4 kind deploy+DAST │
                              └─────────────────────────────┬───────────────────────────────────────┘
                                                            ▼
                                                     Docker Hub image
                                                            ▼
   ┌──────────────── Kubernetes (namespace: taskflow) ────────────────┐
   │  Service ──▶ Deployment (2+ pods, HPA, probes) ──OTLP──▶ Jaeger    │
   └──────────────────────────────┬─────────────────────────────────────┘
                                  │ /metrics          stdout (JSON logs)
                                  ▼
                       Prometheus ──▶ Grafana dashboard
```

## Stack

| Concern | Tool |
|---|---|
| API | Python 3.12, FastAPI, Pydantic |
| Tests | pytest, coverage (gate: 90%) |
| Lint | Ruff |
| Container | Docker (multi-stage, non-root), Docker Compose |
| CI/CD | GitHub Actions → Docker Hub → kind (Kubernetes) |
| Metrics | prometheus-client → Prometheus → Grafana |
| Logs | JSON on stdout, with `request_id` and `trace_id` |
| Tracing | OpenTelemetry → OTLP → Jaeger |
| SAST | Bandit, Semgrep (OWASP Top 10), pip-audit, Hadolint, Grype (image) |
| DAST | OWASP ZAP API scan driven by the OpenAPI spec |
| Kubernetes | kind or minikube, with Kustomize, HPA and hardened `securityContext` |

## Project layout

```
app/main.py            API: routes, models, middleware (metrics + logs)
app/telemetry.py       JSON log formatter, OpenTelemetry tracer, Prometheus metrics
tests/                 Unit tests (13 tests, ~98% coverage)
Dockerfile             Multi-stage, non-root image with HEALTHCHECK
docker-compose.yml     API + Prometheus + Grafana + Jaeger
observability/         Prometheus config, Grafana datasources and dashboard
k8s/                   Namespace, ConfigMap, Deployment, Service, HPA, Jaeger, kustomization
.github/workflows/     CI/CD pipeline
scripts/               smoke.sh, load.sh, create_issues.sh
docs/REPORT.md         Final report
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
make install      # pip install -r requirements-dev.txt
make test         # 13 tests + coverage
make run          # http://localhost:8000  (Swagger UI: /docs)
```

## Docker

```bash
make docker-build && make docker-run          # API only
make up                                       # Full stack (API + Prometheus + Grafana + Jaeger)
make load                                     # Generate traffic for the dashboards
```

| URL | What |
|---|---|
| http://localhost:8000/docs | Swagger UI |
| http://localhost:8000/metrics | Prometheus metrics |
| http://localhost:9090 | Prometheus |
| http://localhost:3000 | Grafana → dashboard *TaskFlow API - RED dashboard* |
| http://localhost:16686 | Jaeger → service `taskflow-api` |

Published image: `docker pull ayach498/taskflow-api:latest`

## Kubernetes (kind)

```bash
make kind-up        # kind create cluster --name taskflow
make k8s-deploy     # build, load the image into kind, apply manifests, wait for rollout
make k8s-forward    # API on :8080, Jaeger UI on :16686
kubectl -n taskflow get pods,svc,hpa
```

With minikube: run `minikube start`, then `minikube image load taskflow-api:local`, then `kubectl apply -k k8s`.
To pull the published Docker Hub image instead, set `newName` in `k8s/kustomization.yaml`.

## API examples

```bash
# Create
curl -s -X POST localhost:8000/tasks -H 'Content-Type: application/json' \
     -d '{"title":"Write Dockerfile","description":"multi-stage"}'
# → {"title":"Write Dockerfile","description":"multi-stage","id":"3f9a1c2b","done":false,"created_at":1766140000.1}

curl -s localhost:8000/tasks                       # List
curl -s "localhost:8000/tasks?done=true"           # Filter
curl -s localhost:8000/tasks/3f9a1c2b              # Get one
curl -s -X PATCH localhost:8000/tasks/3f9a1c2b -H 'Content-Type: application/json' -d '{"done":true}'
curl -s -X DELETE localhost:8000/tasks/3f9a1c2b -i # 204 No Content
curl -s localhost:8000/health                      # {"status":"ok","version":"..."}
```

| Method | Path | Description | Codes |
|---|---|---|---|
| GET | `/health` | Liveness probe | 200 |
| GET | `/ready` | Readiness probe | 200 |
| GET | `/metrics` | Prometheus metrics | 200 |
| GET | `/tasks?done=` | List tasks, optional filter | 200 |
| POST | `/tasks` | Create a task | 201, 422 |
| GET | `/tasks/{id}` | Get a task | 200, 404 |
| PATCH | `/tasks/{id}` | Partial update | 200, 404, 422 |
| DELETE | `/tasks/{id}` | Delete a task | 204, 404 |

## Observability

**Metrics** (`/metrics`). The API exposes the RED metrics: Rate, Errors and Duration.
- `http_requests_total{method,route,status}` counts requests.
- `http_request_duration_seconds` is a latency histogram, used for p50/p95/p99.
- `http_requests_in_flight` counts requests being served right now.
- `taskflow_tasks{done}` is a business gauge: how many tasks are stored, by state.

The `route` label uses the route template (`/tasks/{task_id}`), not the raw path, so the number of label values stays small.

**Logs.** Each request produces one JSON line. The `trace_id` field lets you jump from a log line to its trace in Jaeger:
```json
{"ts":"2026-12-19T12:34:27+0100","level":"INFO","service":"taskflow-api","msg":"request","trace_id":"31d4643c…","span_id":"c12011f9…","request_id":"90d6f8c3…","method":"POST","path":"/tasks","route":"/tasks","status":201,"duration_ms":1.13}
```
Requests that end in 4xx are logged at `WARNING`. Unhandled exceptions are logged at `ERROR` with the stack trace and return a JSON 500.
Probe and scrape endpoints are measured but not logged, to keep the logs readable.

**Tracing.** OpenTelemetry instruments FastAPI automatically. `POST /tasks` also creates a custom `store.insert` child span.
Spans are exported over OTLP/HTTP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set.

## Security

| Scan | Type | When | Gate |
|---|---|---|---|
| Bandit | SAST (Python) | every PR | fails on medium+ |
| Semgrep `p/python`, `p/owasp-top-ten`, `p/dockerfile` | SAST | every PR | fails on any finding |
| pip-audit | SCA (dependencies) | every PR | fails on known CVE |
| Hadolint | Dockerfile lint | every PR | fails on error |
| Grype | Image CVEs | after build | fails on fixable critical |
| OWASP ZAP API scan | DAST | after the deploy to kind | report attached to the run |

SARIF results show up in the repository's **Security → Code scanning** tab. This is free on public repositories.
ZAP reports are attached to each run as the `dast-and-observability-evidence` artifact.

Hardening in place:
- The container runs as a non-root user (UID 10001).
- The root filesystem is read-only, with all Linux capabilities dropped.
- No service-account token is mounted, and the default seccomp profile applies.
- Inputs are validated by Pydantic, with length limits.
- Dependencies are pinned and updated by Dependabot.

## CI/CD secrets

Set these under **Settings → Secrets and variables → Actions**:
- `DOCKERHUB_USERNAME`
- `DOCKERHUB_TOKEN` (an access token from Docker Hub, not your password)

Without them, the pipeline still runs everything except the push.

## Contributing

There is one issue per task and one branch and pull request per issue. CI must pass and at least one review is required before merging.
Run `scripts/create_issues.sh` to create the backlog with the GitHub CLI.
