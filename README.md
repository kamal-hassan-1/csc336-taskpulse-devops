# TaskPulse — Automated, Scalable & Resilient Microservices DevOps System

**COMSATS University Islamabad — CSC336: Parallel and Distributed Computing (DevOps)**  
**Class:** BSE VIIA | **Instructor:** Dr. Muhammad Imran | **Marks:** 50

An end-to-end automated CI/CD, containerization, Kubernetes orchestration, autoscaling, fault recovery, rolling update, and Prometheus/Grafana monitoring solution built around **TaskPulse**, a distributed task management and workload analytics web application.

## Architecture

| Component | Technology | Port | Role |
| --- | --- | --- | --- |
| `frontend` | Nginx + Vanilla HTML/CSS/JS | `8080` (NodePort `30080`) | Accessible SPA UI + reverse proxy to microservices |
| `auth-service` | Python Flask + Gunicorn + PyJWT | `5001` | User registration, login, password hashing, JWT issuance & verification |
| `task-service` | Python Flask + Gunicorn + Requests | `5002` | Task CRUD, filtering, SLA priority tracking (v2.0.0); verifies tokens via `auth-service` |
| `analytics-service` | Python Flask + Gunicorn + Requests | `5003` | Aggregates `task-service` & `auth-service`, persists snapshots, exposes CPU-bound `/api/analytics/workload-score` for HPA testing |
| `postgres` | PostgreSQL 16 Alpine | `5432` | Persistent database backed by Kubernetes `PersistentVolume` + `PersistentVolumeClaim` |
| `prometheus` | Prometheus v2.55.1 | `9090` (NodePort `30090`) | Scrapes app `/metrics`, `kube-state-metrics`, cAdvisor, and nodes |
| `grafana` | Grafana 11.3.1 | `3000` (NodePort `30030`) | Auto-provisioned Prometheus datasource & TaskPulse dashboard |

## Repository Layout

- `services/` — Individual microservices (`auth-service`, `task-service`, `analytics-service`, `frontend`), Dockerfiles, and `pytest` unit tests
- `k8s/` — Kubernetes Deployments, Services, ConfigMap, Secret, PV/PVC, HPA (`autoscaling/v2`), and `monitoring/` stack
- `tests/functional/` — Headless Selenium WebDriver E2E tests with HTML/JUnit reports and automatic failure screenshots
- `loadtest/` — Locust workload generator and scripted before/after HPA comparison harness
- `scripts/` — Deployment, fault recovery, rolling update, screenshot capture, chart generation, and cleanup automation
- `Jenkinsfile` — Full 8-stage Jenkins declarative CI/CD pipeline
- `jenkins/` — Jenkins LTS Dockerfile with Git, Pipeline, Docker Pipeline, GitHub, and JUnit plugins
- `docs/` — Technical report (`TECHNICAL_REPORT.md`), AWS EC2 Jenkins guide (`AWS_EC2_JENKINS_GUIDE.md`), real charts, and screenshots

## Quick Start

### 1. Run Locally with Docker Compose
```bash
docker compose up -d --build
# Open http://127.0.0.1:18080
```

### 2. Run Unit Tests (Docker Build Agent)
```bash
for svc in auth-service task-service analytics-service; do
  docker run --rm -v "$PWD/services/${svc}:/src" -w /src python:3.12-slim \
    sh -c "pip install -q -r requirements.txt && pytest tests/ -v"
done
```

### 3. Run Functional Tests (Selenium WebDriver)
```bash
pip install -r tests/functional/requirements.txt
APP_BASE_URL=http://127.0.0.1:18080 pytest tests/functional/test_e2e_selenium.py -v \
  --html=reports/functional-report.html --self-contained-html
```

### 4. Deploy to Minikube + Monitoring
```bash
minikube start --driver=docker --cpus=2 --memory=4096 --addons=metrics-server
bash scripts/deploy-k8s.sh
kubectl apply -f k8s/monitoring/namespace.yaml
kubectl apply -f k8s/monitoring/
```

### 5. Run Experiments & Cleanup
```bash
bash loadtest/run_load_experiments.sh
bash scripts/test-fault-recovery.sh task-service
bash scripts/test-rolling-update.sh
CLEANUP_DELAY_SECONDS=60 bash scripts/cleanup.sh
```

See [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md) for the complete 10-section technical report and experimental evaluation, and [docs/AWS_EC2_JENKINS_GUIDE.md](docs/AWS_EC2_JENKINS_GUIDE.md) for AWS EC2 Jenkins + GitHub Webhook setup.
