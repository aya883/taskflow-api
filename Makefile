IMAGE ?= taskflow-api
TAG   ?= local

.PHONY: install run test lint sast docker-build docker-run up down load kind-up k8s-deploy k8s-forward k8s-down

install:        ## Install dev dependencies
	pip install -r requirements-dev.txt
run:            ## Run the API locally with auto-reload
	uvicorn app.main:app --reload --port 8000
test:           ## Unit tests + coverage
	pytest --cov --cov-report=term-missing
lint:           ## Ruff lint + format check
	ruff check app tests && ruff format --check app tests
sast:           ## Local SAST
	bandit -c pyproject.toml -r app -ll && pip-audit -r requirements.txt
docker-build:   ## Build the image
	docker build -t $(IMAGE):$(TAG) .
docker-run:     ## Run the image
	docker run --rm -p 8000:8000 $(IMAGE):$(TAG)
up:             ## Full stack: API + Prometheus + Grafana + Jaeger
	docker compose up -d --build
down:
	docker compose down
load:           ## Generate traffic for dashboards
	./scripts/load.sh http://localhost:8000 200
kind-up:        ## Local Kubernetes cluster
	kind create cluster --name taskflow
k8s-deploy: docker-build   ## Build, load into kind and deploy
	kind load docker-image $(IMAGE):$(TAG) --name taskflow
	kubectl apply -k k8s
	kubectl -n taskflow set image deployment/taskflow-api api=$(IMAGE):$(TAG)
	kubectl -n taskflow rollout status deployment/taskflow-api
k8s-forward:    ## Expose API on :8080 and Jaeger UI on :16686
	kubectl -n taskflow port-forward svc/taskflow-api 8080:80 & kubectl -n taskflow port-forward svc/jaeger 16686:16686
k8s-down:
	kind delete cluster --name taskflow
