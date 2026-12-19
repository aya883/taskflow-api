# 10-hour game plan

The code is already written and tested. Spend the 10 hours on three things:
1. A real Git history: issues, pull requests and reviews. This is worth 10% of the grade.
2. Evidence: screenshots and reports, which cover several rubric lines.
3. Understanding the project well enough to answer questions. The report, presentation and Q&A are worth 20%.

**Do not commit everything in one go.** Graders look at the history.

## Hour 0 to 0:30: setup
```bash
# On GitHub: create an empty public repo "taskflow-api" (public = free Security tab)
# On Docker Hub: Account settings → Personal access tokens → create one (Read & Write)
# In the GitHub repo: Settings → Secrets → Actions: add DOCKERHUB_USERNAME, DOCKERHUB_TOKEN
# Search-and-replace aya883 and ayach498 across the repo
git init -b main && git remote add origin git@github.com:<you>/taskflow-api.git
gh auth login
```
Install Docker Desktop (or Docker Engine), kind (or minikube) and kubectl if they're missing.

## 0:30 to 1:00: backlog
Commit **only** `README.md`, `.gitignore` and `.github/ISSUE_TEMPLATE` and `.github/PULL_REQUEST_TEMPLATE.md`, then push to main.
Run `scripts/create_issues.sh` to create 12 issues with labels and a milestone.
Optionally, create a GitHub Project board (Board view) and add the issues to it. Take a screenshot.

## 1:00 to 6:00: one branch and one PR per issue, in this order
For each issue:
```bash
git switch -c feat/<short-name>         # e.g. feat/api, chore/docker, ci/pipeline
git add <only the files for this task>
git commit -m "feat(api): CRUD endpoints with validation (#1)"
git push -u origin HEAD
gh pr create --fill --body "Closes #1"  # then wait for CI, merge, git switch main && git pull
```
| # | Branch | Files |
|---|---|---|
| 1 | `feat/api` | `app/`, `tests/`, `requirements*.txt`, `pyproject.toml`, `Makefile`. (You can strip the telemetry out of this first version and add it back in PRs 4 to 6. That gives a more realistic history. It takes about 30 minutes but looks great.) |
| 2 | `chore/docker` | `Dockerfile`, `.dockerignore`, `docker-compose.yml` (API service only at first) |
| 3 | `ci/pipeline` | `.github/workflows/ci-cd.yml` with only the `lint-test` and `build` jobs at first |
| 4 to 6 | `feat/metrics`, `feat/logging`, `feat/tracing` | `observability/` and the compose additions |
| 7 | `sec/sast` | add the `sast` job |
| 8 | `k8s/manifests` | `k8s/` |
| 9 to 10 | `ci/deploy-dast` | add the `deploy-dast` job and the Docker Hub push |
| 11 | `sec/headers` | **the DAST fix** (see below) |
| 12 | `docs/report` | `docs/`, the final README |

Run everything locally as you go: `make test`, `make up`, `make load`, `make kind-up`, `make k8s-deploy`.

### The DAST fix story (PR 11)
This is a great story for the presentation. Merge PR 10 first, then open the ZAP report. It will warn about missing security headers.
Add this right after the `X-Request-ID` line in `app/main.py`:
```python
    response.headers.update(
        {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Cache-Control": "no-store"}
    )
```
Re-run the pipeline and put both reports in the report. Calling it a before/after comparison is a strong point.
A strict `Content-Security-Policy` would break the Swagger UI at `/docs`, which loads its assets from a CDN. That's a good trade-off to mention if you're asked.

### Peer review (must happen in this window)
Swap with a classmate as early as possible. You are graded on the review you give.
A good review has 3 to 5 comments. Each comment names the file and line, explains why it matters, and suggests a fix. End on something positive.
Example review comments:
- *"`Dockerfile` L1: the image runs as root. Could you add a non-root `USER`? If the container is compromised, the blast radius is smaller."*
- *"`ci.yml`: the image is never scanned. Could you add Trivy or Grype after the build, so CVEs in the base image are caught?"*
- *"`/metrics`: the label uses the raw path (`/users/123`). Using the route template would keep the number of label values small in Prometheus."*
- *"Nice structured logs! A `request_id` would make it easy to correlate them with traces."*

## 6:00 to 7:30: evidence (take screenshots of everything)
- [ ] The issues list, a Project board, a merged PR with a review, and a green Actions run
- [ ] The Docker Hub page with the `latest` and `sha-…` tags
- [ ] `kubectl -n taskflow get pods,svc,hpa`
- [ ] The Grafana dashboard after `make load`
- [ ] A Jaeger trace showing the `store.insert` span
- [ ] A few JSON log lines (`docker compose logs api`) and `curl /metrics`
- [ ] Security → Code scanning, the ZAP report (before and after), and the pip-audit output
- [ ] The CI artifact `dast-and-observability-evidence`

## 7:30 to 9:00: report and slides
Fill in the `*italic*` placeholders in `docs/REPORT.md` and add the screenshots. Export it to PDF, keeping it to 2 pages.

The presentation is about 10 minutes:
1. Problem and architecture diagram (1 min)
2. **Live demo** (4 min):
   - Push a small change and show the pipeline running.
   - Run `kubectl get pods` and a `curl` request.
   - Run `make load` and show Grafana.
   - Open a trace in Jaeger, then find the same `trace_id` in the logs.
3. Security: the scans, the pip-audit catch and the ZAP before/after (2 min)
4. Kubernetes hardening and probes (1 min)
5. Lessons learned and future work (1 min)

**Record a backup video of the demo**, in case the Wi-Fi fails.

## 9:00 to 10:00: Q&A rehearsal
Be ready to answer these:
- **Liveness vs readiness?** If liveness fails, Kubernetes restarts the pod. If readiness fails, the pod is removed from the Service endpoints.
- **Why a histogram, not an average?** Averages hide the tail. A histogram gives p95 and p99, and it can be aggregated across pods.
- **Why route templates as labels?** Raw IDs create unbounded label values (high cardinality) and blow up Prometheus memory.
- **SAST vs DAST vs SCA?** SAST reads the source code, DAST attacks the running app, and SCA checks dependencies for known CVEs.
- **Why a multi-stage build?** The image is smaller, has fewer packages and therefore fewer CVEs, and contains no build tools.
- **How do the logs link to traces?** The `trace_id` from the active OpenTelemetry span is injected into each JSON log line.
- **What happens on a deploy?** It's a rolling update with `maxUnavailable: 0`. New pods have to pass the readiness probe before old pods are removed.
- **Why is the HPA minimum 2?** For availability: one pod can fail or be rescheduled without downtime.
- **What breaks with in-memory storage and 2 replicas?** Each pod has its own data, so state is inconsistent between pods. The next step is a shared database. *Raise this yourself before you're asked; it shows maturity.*
- **What do the secrets protect?** The Docker Hub token is used only on `main` and is never printed. PRs from forks don't get secrets.
