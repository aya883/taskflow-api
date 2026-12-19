# TaskFlow API: DevOps Project Report

**Author:** Aya Chokri · 3ING Info, ENICarthage · **Repository:** github.com/aya883/taskflow-api
**Docker image:** `ayach498/taskflow-api`

## 1. Goal and architecture
TaskFlow is a small task-management REST API: CRUD on `/tasks`, plus `/health`, `/ready` and `/metrics`. It is written in FastAPI.
The application code is deliberately small: `main.py` has 131 lines and `telemetry.py` has 60. The effort went into the delivery chain around it.
The API keeps its data in memory, so it is stateless across restarts. I made this choice to keep the project about operations. Adding Postgres would be the next step.

The flow is: Developer → pull request → **GitHub Actions** (lint/test → SAST → build, scan, push → deploy to kind → DAST) → **Docker Hub** → **Kubernetes**.
The service is a Deployment of 2 or more pods behind a Service, with an HPA and probes. The pods send traces to **Jaeger**, Prometheus scrapes them, and **Grafana** shows the dashboard.

## 2. Workflow
I split the work into 12 GitHub issues with labels and a milestone (`scripts/create_issues.sh`). Each task had its own branch and pull request, using a PR template.
CI had to pass on every PR before it could be merged. I exchanged peer reviews with *CLASSMATE_NAME*: I reviewed PR #__ on their repository, and they reviewed my PR #__.

## 3. CI/CD pipeline (`.github/workflows/ci-cd.yml`)
| Stage | What it does |
|---|---|
| lint-test | Ruff lint and format check. pytest with 13 tests; the build fails if coverage drops below 90% (it is about 98%). |
| sast | Bandit, Semgrep (OWASP Top 10), pip-audit and Hadolint. Results are uploaded as SARIF to the Security tab. |
| build | Multi-stage image build with a GitHub Actions cache. The container is smoke-tested, then scanned by Grype, which fails on fixable critical CVEs. On `main`, the image is pushed as `latest` and `sha-<commit>`. |
| deploy-dast | Creates a **kind** cluster, loads the image, runs `kubectl apply -k` and waits for `rollout status`. Then it runs a smoke and load test, an **OWASP ZAP** scan, and exports evidence (logs, metrics, traces). |

The image goes through the same checks on every PR. The deploy stage is a real end-to-end test: it runs on a real Kubernetes cluster, not only unit tests.

## 4. Containerization
The Dockerfile has two stages. The first builds the dependencies; the second is a slim runtime image that does not contain pip's build artefacts.
The runtime image runs as a non-root user (UID 10001) and has a `HEALTHCHECK` and OCI labels. `.dockerignore` keeps tests and docs out of the image.
`docker-compose.yml` starts the full local stack in one command: API, Prometheus, Grafana and Jaeger. Grafana's datasources and dashboard are provisioned as code.

## 5. Observability
- **Metrics:** the RED method. The API exposes `http_requests_total`, the `http_request_duration_seconds` histogram (p50/p95/p99), `http_requests_in_flight` and the business gauge `taskflow_tasks`. The `route` label uses the route template, which keeps the number of label values small.
- **Logs:** one JSON line per request, with `request_id`, method, route, status, `duration_ms` and **`trace_id`**. Requests that end in 4xx are logged at WARNING. Exceptions are logged at ERROR with the stack trace. The `X-Request-ID` header is propagated or generated.
- **Tracing:** OpenTelemetry instruments FastAPI automatically and adds a custom `store.insert` span. Spans are exported over OTLP to Jaeger. Because the `trace_id` is in every log line, you can go from a log line to its trace.

*Evidence: [screenshot of the Grafana dashboard] · [screenshot of a trace in Jaeger] · [sample of JSON logs] · [the /metrics output]*

## 6. Security
- **SAST:** Bandit and Semgrep found no medium or high issues. pip-audit flagged known CVEs in my first dependency pins (starlette 0.41, opentelemetry 1.29), and I fixed them by upgrading. This is a real case of shift-left security catching a problem early.
- **DAST:** ZAP crawled the API from `/openapi.json` against the deployed service. *First run: __ warnings (for example, missing `X-Content-Type-Options`). I fixed them in PR #__ by adding security headers. Second run: __.*
- **Kubernetes hardening:** `runAsNonRoot`, `readOnlyRootFilesystem`, all capabilities dropped, `allowPrivilegeEscalation: false`, the RuntimeDefault seccomp profile, no service-account token, and resource limits.

*Evidence: [screenshot of the Security tab] · [summary of the ZAP report]*

## 7. Kubernetes setup
The `k8s/` manifests are combined with Kustomize: a Namespace, a ConfigMap for twelve-factor configuration, and a Deployment.
The Deployment runs 2 replicas and does rolling updates with `maxUnavailable: 0`, so there is no downtime during a rollout.
It has a readiness probe on `/ready` and a liveness probe on `/health`, plus resource requests and limits.
The manifests also define a ClusterIP Service, an HPA that scales from 2 to 5 pods at 70% CPU, and an in-cluster Jaeger.
The same manifests run on kind in CI and on my laptop.

## 8. Lessons learned
- Pinning dependencies alone is not enough. Pinned versions become vulnerable over time, so scanning them (pip-audit, Dependabot) has to be continuous.
- Observability has to be designed in. Choosing metric labels (route templates rather than raw paths) and correlating logs with traces mattered more than which tools I picked.
- Running the real deployment on kind inside CI caught problems that unit tests cannot, such as probe settings, image pull policy and the read-only filesystem.
- *Add one or two lessons of your own here, such as something that broke and how you fixed it. Examiners value these.*

**Future work:** persistent storage (Postgres with a StatefulSet), GitOps with Argo CD, image signing with cosign and an SBOM, an Ingress with TLS, and alerting with Alertmanager.
