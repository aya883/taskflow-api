#!/usr/bin/env bash
# Creates labels, a milestone and one issue per project task with the GitHub CLI.
# Prereq: `gh auth login`, run from inside the repo.  Usage: scripts/create_issues.sh
set -euo pipefail
for l in "api:1d76db" "docker:0db7ed" "ci-cd:5319e7" "observability:fbca04" "security:d93f0b" "kubernetes:326ce5" "docs:0e8a16"; do
  gh label create "${l%%:*}" --color "${l##*:}" --force >/dev/null
done
MS="v1.0 - DevOps project"
gh api "repos/{owner}/{repo}/milestones" -f title="$MS" >/dev/null 2>&1 || true

issue () { gh issue create --title "$1" --label "$2" --milestone "$MS" --body "$3"; }

issue "Build the TaskFlow REST API (CRUD + health)" api \
"- [ ] CRUD on /tasks (create, list, filter, get, update, delete)
- [ ] /health (liveness) and /ready (readiness)
- [ ] Input validation (422) and 404 handling
- [ ] Unit tests with >90% coverage"
issue "Containerize the API (multi-stage, non-root Dockerfile + compose)" docker \
"- [ ] Multi-stage Dockerfile, non-root user, HEALTHCHECK
- [ ] .dockerignore
- [ ] docker-compose with API + Prometheus + Grafana + Jaeger"
issue "CI pipeline: lint, test, build" ci-cd \
"- [ ] Ruff lint/format, pytest + coverage gate
- [ ] Docker build + container smoke test"
issue "Observability: Prometheus metrics endpoint + Grafana dashboard" observability \
"- [ ] /metrics with request count, latency histogram, in-flight, business gauge
- [ ] Provisioned Grafana RED dashboard"
issue "Observability: structured JSON logs" observability \
"- [ ] One JSON object per request: method, route, status, duration, request_id
- [ ] Errors logged with stack trace; X-Request-ID header"
issue "Observability: distributed tracing with OpenTelemetry + Jaeger" observability \
"- [ ] Auto-instrument FastAPI, export OTLP to Jaeger
- [ ] Custom span on task creation; trace_id in logs"
issue "Security: SAST (Bandit, Semgrep, pip-audit, Hadolint) in CI" security \
"- [ ] Scans run on every PR, results uploaded as SARIF
- [ ] Pipeline fails on medium+ findings"
issue "Kubernetes: manifests + deploy to kind/minikube" kubernetes \
"- [ ] Namespace, ConfigMap, Deployment (probes, limits, securityContext), Service, HPA
- [ ] Jaeger in-cluster; kustomization"
issue "CD: deploy to kind in CI and publish image to Docker Hub" ci-cd \
"- [ ] Push image (latest + sha) on main
- [ ] Spin up kind, deploy, rollout status, smoke test"
issue "Security: DAST with OWASP ZAP against the deployed API" security \
"- [ ] ZAP API scan driven by /openapi.json after deployment
- [ ] Report uploaded as artifact + job summary"
issue "Security: fix ZAP findings (security response headers)" security \
"- [ ] Add X-Content-Type-Options, X-Frame-Options, Cache-Control, CSP headers
- [ ] Re-run ZAP and compare before/after"
issue "Docs: README, final report and presentation" docs \
"- [ ] README: setup, local run, Docker, K8s, API examples
- [ ] 1-2 page report with evidence screenshots
- [ ] 10-minute presentation"
echo "Issues created. Optional: add them to a GitHub Project board (gh project create / web UI)."
