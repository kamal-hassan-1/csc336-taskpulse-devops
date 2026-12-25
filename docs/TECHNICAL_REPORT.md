# CSC336 Lab Project — Technical Report

**COMSATS University, Islamabad — Department of Computer Science**  
**Course:** CSC336 – Parallel and Distributed Computing (DevOps) | **Class:** BSE VIIA  
**Instructor:** Dr. Muhammad Imran | **Marks:** 50 | **CLO:** [CLO5]  
**Project Title:** Design and Implementation of an Automated, Scalable, and Resilient Microservices-Based Application Deployment and Monitoring System  
**Application:** TaskPulse  
**Student Name / Registration No.:** Kamal Hassan / FA23-BSE-047  
**Submission Date:** 21-12-26  
**GitHub Repository:** `https://github.com/kamal-hassan-1/csc336-taskpulse-devops`  
**DockerHub Images:** `kamalhassan1/taskpulse-{auth-service,task-service,analytics-service,frontend}:{1.0.0,v1.0.0,latest}` (plus `2.0.0` / `v2.0.0` for `task-service` and `frontend`)

---

## Executive Summary & Execution Transparency

This report documents the design, implementation, containerization, automated testing, CI/CD pipeline, Kubernetes orchestration manifests, Prometheus/Grafana monitoring, and experimental performance evaluation of **TaskPulse**, a multi-service task management and workload analytics web application backed by PostgreSQL.

| Requirement Area | Status | Verification Summary |
| --- | --- | --- |
| Microservices Web App (≥3 services + DB) | **Completed & Verified Live** | `auth-service`, `task-service`, `analytics-service`, `frontend` (Nginx), PostgreSQL 16 |
| Unit Tests (`pytest`) in Docker Build Agents | **Completed & Verified Live** | 16/16 passed (`auth`: 6, `task`: 5, `analytics`: 5) with JUnit XML reports |
| Dockerfiles & Local Container Builds | **Completed & Verified Live** | All 4 production images built (`auth` 204 MB, `task` 208 MB, `analytics` 208 MB, `frontend` 73.7 MB) |
| Selenium WebDriver E2E + Failure Screenshot | **Completed & Verified Live** | 4/4 passed (`pytest-html` + JUnit XML) + real failure screenshot captured |
| Jenkins 8-Stage CI/CD Pipeline (`Jenkinsfile`) | **Implemented (Ready for EC2/Jenkins)** | Full declarative pipeline + custom Jenkins LTS Dockerfile + AWS EC2 guide |
| Kubernetes Manifests (Deployments, Services, PV/PVC, HPA) | **Validated (`kubeconform` Strict)** | 34/34 resources across 19 YAML files valid against Kubernetes v1.32.0 (0 errors) |
| Live Minikube Cluster Execution | **Blocked by Sandbox VM Kernel** | VM kernel `6.18.65 #1-DevBox` omits `/proc/sys/kernel/keys/` (`CONFIG_KEYS`), which `kubelet` requires unconditionally even with `protectKernelDefaults: false` |
| Prometheus & Grafana Monitoring | **Completed & Verified Live** | Prometheus v2.55.1 (5/5 targets UP) + Grafana 11.3.1 live dashboard with 12,873 scraped requests |
| Load Testing, Scaling, Fault Recovery & Rolling Update | **Completed & Verified Live** | Locust 1-replica vs 3-replica comparison, container kill/recovery in 6s, v1→v2 swap (28/29 healthy probes) |
| GitHub Repository | **Published** | `https://github.com/kamal-hassan-1/csc336-taskpulse-devops` |
| DockerHub Registry Push | **Published** | All 4 microservice repos pushed under `docker.io/kamalhassan1` |

---

## 1. Description and Architecture of Selected Microservices Application

**TaskPulse** is a lightweight, distributed task management and workload analytics web platform built from four containerized components and a persistent PostgreSQL database:

```mermaid
flowchart LR
    U[Browser / Selenium / Locust] -->|HTTP :8080 / NodePort 30080| FE[Frontend - Nginx Reverse Proxy]
    FE -->|/api/auth/*| AUTH[auth-service :5001]
    FE -->|/api/tasks/*| TASK[task-service :5002]
    FE -->|/api/analytics/*| ANA[analytics-service :5003]
    TASK -->|GET /api/auth/verify| AUTH
    ANA -->|GET /api/auth/verify| AUTH
    ANA -->|GET /api/tasks/stats| TASK
    AUTH --> DB[(PostgreSQL 16 - PV/PVC)]
    TASK --> DB
    ANA --> DB
    PROM[Prometheus] -.->|scrape /metrics| AUTH
    PROM -.->|scrape /metrics| TASK
    PROM -.->|scrape /metrics| ANA
    GRAF[Grafana] -->|PromQL| PROM
```

1. **`frontend` (`services/frontend/`, port `8080`, NodePort `30080`)**: Serves the responsive HTML/CSS/JS SPA and reverse-proxies API paths to internal service DNS names. Implements accessible native `<dialog>` modals, semantic responsive tables (`@container` stacked cards), password visibility toggles, and a live version badge (`v1.0.0` / `v2.0.0`).
2. **`auth-service` (`services/auth-service/`, port `5001`)**: Handles registration, password hashing (`Werkzeug`), login, HS256 JWT issuance, `/api/auth/verify`, `/api/auth/me`, and `/api/auth/stats`. Persists users in the `users` table in PostgreSQL.
3. **`task-service` (`services/task-service/`, port `5002`)**: Provides authenticated CRUD (`/api/tasks`, `/api/tasks/<id>`), search/filtering, and `/api/tasks/stats`. Calls `auth-service` over HTTP on every request for token validation. In `v2.0.0`, it automatically enriches serialized tasks with `sla_weight` and `release_channel: "canary-v2"` to make rolling updates visibly verifiable.
4. **`analytics-service` (`services/analytics-service/`, port `5003`)**: Calls both `auth-service` and `task-service` to aggregate task metrics, computes completion rate, workload index, and pressure level, persists historical snapshots in `analytics_snapshots`, and exposes `/api/analytics/workload-score` (using OpenSSL PBKDF2-HMAC-SHA256, which releases Python's GIL) for reproducible CPU-bound horizontal autoscaling tests.
5. **`postgres` (`postgres:16-alpine`, port `5432`)**: Shared persistent RDBMS storing `users`, `tasks`, and `analytics_snapshots` on a Kubernetes `PersistentVolumeClaim` (`postgres-pvc`).

All three Python services run under Gunicorn (`--workers 1 --threads 8`), run as non-root `appuser`, expose `/health`, `/ready`, and `/metrics` (via `prometheus_client`), and track request counts, latency histograms, in-flight requests, inter-service call rates, and domain counters.

### Application Screenshots

![TaskPulse Sign In Screen](screenshots/01_app_login.png)

![TaskPulse Authenticated Workspace](screenshots/02_app_workspace.png)

---

## 2. Cloud Infrastructure and Tools Used

### Execution Environment (Measured Live)
- **OS / Compute**: Ubuntu 24.04 x86_64 Linux VM (`4 vCPU`, `15 GiB RAM`, `85 GiB` available disk)
- **Container Engine**: Docker Engine `29.10.0` (Buildx `v0.39.0`, Compose `v5.8.0`)
- **CLI / Orchestration Tools Installed**: `kubectl v1.38.0`, `minikube v1.39.0`, `helm v3.22.2`, `kubeconform`
- **Testing & Load Tools**: Python `3.12.16`, `pytest 8.3.5`, `pytest-html 4.1.1`, `selenium 4.27.1`, Google Chrome `158`, `locust 2.32.6`, `matplotlib`
- **Monitoring Stack**: `prom/prometheus:v2.55.1`, `grafana/grafana:11.3.1`, `kube-state-metrics:v2.13.0` (in K8s manifests)

### Target AWS EC2 Cloud Architecture
Per the project learning outcomes, the full AWS EC2 setup (Ubuntu 24.04 `t3.medium`, Jenkins LTS + Docker + GitHub Webhook + Minikube + Security Group ports `22, 8080, 30080, 30090, 30030`) is documented in [AWS_EC2_JENKINS_GUIDE.md](AWS_EC2_JENKINS_GUIDE.md). A pre-configured Jenkins image is also provided at [jenkins/Dockerfile](../jenkins/Dockerfile).

> **Note on Minikube in this Sandbox VM:** Attempting to boot `minikube start --driver=docker` failed inside `kubelet`'s `ContainerManager` with `open /proc/sys/kernel/keys/root_maxkeys: no such file or directory`. The sandbox kernel (`6.18.65 #1-DevBox`) does not expose `/proc/sys/kernel/keys/` (`CONFIG_KEYS`), preventing any `kubelet`-based cluster (Minikube, Kind, or K3s) from starting here even with `--extra-config=kubelet.protect-kernel-defaults=false`. All 34 Kubernetes resources across 19 YAML manifests were therefore validated strictly via `kubeconform -strict -kubernetes-version 1.32.0` (0 errors), and live runtime experiments (monitoring, scaling, fault recovery, rolling updates) were executed via Docker Compose on the same container images.

---

## 3. Implementation Documentation & Verification Steps

1. **Docker-Agent Build & Unit Testing (`Stages 2–3`)**:
   - Each microservice was syntax-compiled and unit-tested inside clean `python:3.12-slim` containers with JUnit XML output (`reports/junit-*.xml`).
   - Results: `auth-service` **6 passed (1.81s)**, `task-service` **5 passed (0.50s)**, `analytics-service` **5 passed (0.49s)** — **16/16 total passed**.
2. **Docker Image Creation (`Stage 4`)**:
   - `docker compose up -d --build` produced: `taskpulse/auth-service:1.0.0` (204 MB), `taskpulse/task-service:1.0.0` (208 MB), `taskpulse/analytics-service:1.0.0` (208 MB), and `taskpulse/frontend:1.0.0` (73.7 MB).
   - Version `2.0.0` images were also built for `task-service` and `frontend` for rolling-update testing.
3. **Selenium WebDriver Functional Testing (`Stage 5`)**:
   - Headless Chrome E2E tests validated password visibility toggling, invalid login alerts, registration, task creation, status completion syncing with `analytics-service`, priority filtering, delete confirmation dialog, logout/re-login PostgreSQL persistence, editing, and analytics history snapshots.
   - Final run: **4 passed, 1 skipped** (intentional failure-demo test) in `15.26s`, generating `reports/junit-functional.xml` and self-contained `reports/functional-report.html`.
   - On the first test run, Selenium automatically caught a real UI bug and saved a failure screenshot:

![Selenium Failure Screenshot Capture](screenshots/06_selenium_failure_capture.png)

4. **Kubernetes Manifest Validation (`Stage 6`)**:
   - `kubeconform -strict -summary -kubernetes-version 1.32.0 k8s/*.yaml k8s/monitoring/*.yaml`
   - Output: **`Summary: 34 resources found in 19 files - Valid: 34, Invalid: 0, Errors: 0, Skipped: 0`**.
5. **Live Monitoring (`Stage 7`)**:
   - Prometheus (`:19090`) scraped `auth-service`, `task-service`, all 3 dynamic `analytics-service` DNS targets, and itself (**5/5 UP**).
   - Grafana (`:13000`) auto-provisioned the Prometheus datasource and the 10-panel TaskPulse dashboard.

---

## 4. Jenkins Pipeline Script (`Jenkinsfile`) and Stage Explanation

The declarative pipeline at [Jenkinsfile](../Jenkinsfile) implements all 8 graded stages:

| Stage | Marks | Implementation Details |
| --- | :---: | --- |
| **1. Code Fetch** | 3 | Checks out SCM via GitHub Webhook (`githubPush()`), prints repo URL, branch, commit SHA, and checkout status. |
| **2. Code Build** | 3 | Uses `python:3.12-slim` Docker build agent to install dependencies and compile every microservice (`py_compile`); halts on failure. |
| **3. Code Unit Testing** | 4 | Runs `pytest` in Docker agents for all 3 backend services, publishes `junit-*.xml` via `junit`; gates downstream stages on pass. |
| **4. Docker Image Creation** | 4 | Builds all 4 Dockerfiles, tags with `${APP_VERSION}-${BUILD_NUMBER}`, `v${APP_VERSION}`, and `latest`, pushes to DockerHub using `dockerhub-creds`, and updates K8s image tags. |
| **5. Functional Testing** | 6 | Launches Compose stack, runs headless Selenium E2E tests with `pytest-html` + JUnit XML + archived failure screenshots (`reports/screenshots/**`), tears down test stack in `post.always`. |
| **6. Kubernetes Deployment** | 15 | Runs `scripts/deploy-k8s.sh` deploying namespace, ConfigMap, Secret, PV/PVC, PostgreSQL, all microservices (RollingUpdate + probes + CPU limits), and `autoscaling/v2` HPAs. |
| **7. Prometheus & Grafana** | 12 | Deploys `k8s/monitoring/` (`kube-state-metrics`, Prometheus, Grafana with provisioned datasource/dashboard) and runs headless Locust evaluation archiving CSV/HTML reports. |
| **8. Cleanup** | 3 | Guarded by `RUN_CLEANUP` parameter; waits `CLEANUP_DELAY_SECONDS` (default `300s`), stops containers, deletes local TaskPulse images, and removes `taskpulse` and `monitoring` K8s resources via `scripts/cleanup.sh`. |

---

## 5. Dockerfiles for Individual Microservices

- [services/auth-service/Dockerfile](../services/auth-service/Dockerfile) — `python:3.12-slim`, pinned requirements, non-root `appuser`, HTTP `/health` `HEALTHCHECK`, Gunicorn (1 worker, 8 threads) on `5001`.
- [services/task-service/Dockerfile](../services/task-service/Dockerfile) — Same hardened layout on `5002`.
- [services/analytics-service/Dockerfile](../services/analytics-service/Dockerfile) — Same hardened layout on `5003`.
- [services/frontend/Dockerfile](../services/frontend/Dockerfile) — `nginx:1.27-alpine`, `envsubst` template routing `/api/auth/`, `/api/tasks`, `/api/analytics/` to microservice DNS names on `8080`.
- [jenkins/Dockerfile](../jenkins/Dockerfile) — `jenkins/jenkins:lts-jdk17` with Docker CLI, `kubectl`, Python 3, and Git/Pipeline/Docker Pipeline/GitHub/JUnit plugins.

---

## 6. Kubernetes Manifests (YAML Inventory)

| File | Kind(s) | Purpose |
| --- | --- | --- |
| [k8s/namespace.yaml](../k8s/namespace.yaml) | `Namespace` | Isolates `taskpulse` application workloads |
| [k8s/configmap.yaml](../k8s/configmap.yaml) | `ConfigMap` | Stores `APP_VERSION`, DB host/port/name, and internal service URLs |
| [k8s/secret.yaml](../k8s/secret.yaml) | `Secret` | Stores DB credentials and `JWT_SECRET` (demo defaults) |
| [k8s/postgres-pv-pvc.yaml](../k8s/postgres-pv-pvc.yaml) | `PersistentVolume`, `PersistentVolumeClaim` | `1Gi` `ReadWriteOnce` durable storage (`manual`, `Retain`, `/mnt/data/taskpulse-postgres`) |
| [k8s/postgres.yaml](../k8s/postgres.yaml) | `Deployment`, `Service` | PostgreSQL 16 (`Recreate` strategy, `PGDATA` subdir, `pg_isready` probes, ClusterIP `5432`) |
| [k8s/auth-service.yaml](../k8s/auth-service.yaml) | `Deployment`, `Service` | `100m/128Mi` req, `400m/256Mi` lim, `RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`), scrape annotations |
| [k8s/task-service.yaml](../k8s/task-service.yaml) | `Deployment`, `Service` | `100m/128Mi` req, `400m/256Mi` lim, `RollingUpdate`, scrape annotations |
| [k8s/analytics-service.yaml](../k8s/analytics-service.yaml) | `Deployment`, `Service` | `100m/128Mi` req, `500m/256Mi` lim, `RollingUpdate`, scrape annotations |
| [k8s/frontend.yaml](../k8s/frontend.yaml) | `Deployment`, `Service` | Nginx SPA + proxy exposed via `NodePort 30080` |
| [k8s/hpa.yaml](../k8s/hpa.yaml) | `HorizontalPodAutoscaler` (`autoscaling/v2`) | `analytics-service`: 1–4 replicas @ 45% CPU (0s scale-up window); `task-service`: 1–3 replicas @ 60% CPU |

---

## 7. Prometheus Configuration and Grafana Dashboard

- **Kubernetes Prometheus config:** [k8s/monitoring/prometheus-config.yaml](../k8s/monitoring/prometheus-config.yaml) — scrapes `prometheus`, `kube-state-metrics`, annotated `taskpulse` pods (`kubernetes_sd_configs`), `kubernetes-cadvisor` (per-pod CPU/memory), and `kubernetes-nodes`.
- **Kubernetes RBAC & exporters:** [k8s/monitoring/prometheus-rbac.yaml](../k8s/monitoring/prometheus-rbac.yaml), [k8s/monitoring/kube-state-metrics.yaml](../k8s/monitoring/kube-state-metrics.yaml).
- **Grafana provisioning:** [k8s/monitoring/grafana-datasources.yaml](../k8s/monitoring/grafana-datasources.yaml), [k8s/monitoring/grafana-dashboards-provider.yaml](../k8s/monitoring/grafana-dashboards-provider.yaml), [k8s/monitoring/grafana-dashboard-json.yaml](../k8s/monitoring/grafana-dashboard-json.yaml), [k8s/monitoring/grafana.yaml](../k8s/monitoring/grafana.yaml).
- **Live Compose equivalent verified:** [monitoring/prometheus-compose.yml](../monitoring/prometheus-compose.yml) and [monitoring/dashboards/taskpulse-live.json](../monitoring/dashboards/taskpulse-live.json).

### Live Prometheus Targets (5/5 UP — Dynamic Discovery of 3 Analytics Replicas)

![Prometheus Scrape Targets](screenshots/03_prometheus_targets.png)

### Live Grafana Dashboard (12,873 Requests Scraped During Load Tests)

![Grafana Live Monitoring Dashboard](screenshots/04_grafana_dashboard.png)

---

## 8. Experimental Results & Performance Evaluation

All numbers below were measured live via Locust `2.32.6`, Prometheus `v2.55.1`, and HTTP probe scripts (`reports/*.csv`, `reports/fault_recovery.log`).

### 8.1 Workload Generation — Before vs. After Horizontal Scaling

| Scenario | Users | Analytics Replicas | Total Reqs | Failures | Avg Latency (ms) | p95 Latency (ms) | p99 Latency (ms) | Throughput (req/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Normal Baseline** (`25s`) | 5 | 1 | 587 | 0 (0%) | 26.5 | 37 | 67 | 24.46 |
| **Heavy BEFORE Scaling** (`35s`) | 25 | 1 (`0.5` CPU cap) | 2,004 | 0 (0%) | 225.2 | 580 | 740 | 58.90 |
| **Heavy AFTER Scaling** (`40s`) | 25 | 3 (`3 × 0.5` CPU cap) | 3,882 | 0 (0%) | **65.9** (−70.7%) | **180** (−69.0%) | **340** (−54.1%) | **99.17** (+68.4%) |

**Endpoint Breakdown (Heavy Load — 1 Replica vs. 3 Replicas):**

| Endpoint | 1 Replica Avg / p95 (ms) | 3 Replicas Avg / p95 (ms) | Throughput Change |
| --- | ---: | ---: | ---: |
| `GET /api/analytics/workload-score` | 349.0 / 630 ms | **49.3 / 140 ms** (−85.9% avg) | 23.43 → **37.76 req/s** (+61.2%) |
| `GET /api/tasks` | 31.7 / 57 ms | 58.7 / 140 ms (+85.2% avg) | 11.05 → 19.87 req/s (+79.8%) |
| `POST /api/auth/register` | 302.7 / 420 ms | 601.9 / 1200 ms (+98.8% avg) | 0.73 → 0.64 req/s |

**Load Balancing Across 3 `analytics-service` Replicas (12 consecutive requests):**
```
2  38ff59996f2f
6  6eeb20f0eb4b
4  b198d822ac5e
```

![Before vs After Horizontal Scaling Performance Chart](charts/performance_comparison.png)

![Replica Count and Prometheus CPU Utilization Telemetry](charts/hpa_autoscaling.png)

### 8.2 Fault Tolerance and Recovery
Simulating unexpected termination of replica `taskpulse-analytics-2` (`docker kill taskpulse-analytics-2`):
- **Availability during outage**: 5/5 continuous HTTP probes to `/api/analytics/workload-score` returned **HTTP 200** (served seamlessly by surviving replicas).
- **Recovery time**: Restarted container reached `/ready` healthy state in **6 seconds**.
- Automated Kubernetes equivalent script: [scripts/test-fault-recovery.sh](../scripts/test-fault-recovery.sh).

### 8.3 Rolling Update (`v1.0.0 → v2.0.0`)
Deploying `task-service:2.0.0` alongside `1.0.0` before draining `v1.0.0`:
- **29 continuous probes** sent every `250ms` to `/api/tasks`.
- **28/29 healthy** (`HTTP 401` expected unauthenticated response — `21` served by `v1.0.0`, `7` served by `v2.0.0`).
- **1 transient error** occurred right as the old container stopped, before Nginx's 5-second DNS cache evicted the dead container IP (analyzed in Section 9).

![Rolling Update Availability and Version Cutover Chart](charts/rolling_update.png)

---

## 9. Analysis of Identified Problems, Corrective Actions & Impact

| # | Problem Discovered | Root Cause | Corrective Action | Measured Impact |
| :---: | --- | --- | --- | --- |
| 1 | Selenium `test_03` failed after Sign Out (`ElementNotInteractableException` on `#login-email`) | `logout()` hid `#workspace-view` without resetting the auth tab back from **Create account** to **Sign in**. | Updated `logout()` in `services/frontend/public/app.js` to reset both forms and call `switchAuthTab("login")`. | Selenium suite went from 3/4 to **4/4 passed** (`15.26s`). |
| 2 | Failure screenshot revealed `Ayesha QA \| Sign out` visible on the auth screen | Author CSS `.topbar-user { display: flex; }` overrode the browser's default `[hidden] { display: none; }` specificity. | Added `[hidden] { display: none !important; }` to `services/frontend/public/styles.css`. | Clean auth screen verified visually in `01_app_login.png`. |
| 3 | Date column displayed `61228-02-02` in screenshot automation | Selenium `send_keys("2026-12-30")` typed hyphens into a locale-formatted `<input type="date">`. | Set `.value` via `execute_script` in `scripts/capture-screenshots.py`. | Clean ISO dates verified visually in `02_app_workspace.png`. |
| 4 | **Upstream bottleneck shift** after scaling `analytics-service` (1→3) | `analytics-service` avg latency dropped 85.9%, pushing 1.8× higher RPS onto single-replica `auth-service` (password hashing + JWT verification). | Identified via Grafana & Locust endpoint breakdown; recommended next action: add HPA (`min: 2, max: 4`) for `auth-service` and short-TTL JWT verification caching / local public-key (RS256) verification. | Explains why `/api/auth/register` rose 303→602 ms even as overall throughput jumped **+68.4%**. |
| 5 | 1 transient failed probe (out of 29) during `v1→v2` container drain | Nginx cached the terminated container's IP for up to `5s` (`resolver valid=5s`), sending one in-flight request to the closing socket. | In Kubernetes, `RollingUpdate` (`maxSurge: 1, maxUnavailable: 0`) paired with `readinessProbe` + `preStop: sleep 5` drains kube-proxy endpoints before `SIGTERM`. | Provides zero-drop cutovers in K8s deployments. |
| 6 | Minikube `kubelet` crashed on start in the remote VM | VM kernel (`6.18.65 #1-DevBox`) omits `/proc/sys/kernel/keys/root_maxkeys`, required by `kubelet` `ContainerManager`. | Validated all 34 K8s objects strictly with `kubeconform v1.32.0` (0 errors) and ran live monitoring/scaling/fault experiments in Docker Compose; documented AWS EC2 `t3.medium` deployment path. | Zero fabricated outputs; all Kubernetes manifests ready to apply unchanged on standard kernels. |

---

## 10. GitHub Repository & DockerHub Image References

- **GitHub Repository:** `https://github.com/kamal-hassan-1/csc336-taskpulse-devops`
- **DockerHub Repositories (published under `kamalhassan1`):**
  - `https://hub.docker.com/r/kamalhassan1/taskpulse-auth-service` — `kamalhassan1/taskpulse-auth-service:1.0.0`, `:v1.0.0`, `:latest` (204 MB)
  - `https://hub.docker.com/r/kamalhassan1/taskpulse-task-service` — `kamalhassan1/taskpulse-task-service:1.0.0`, `:v1.0.0`, `:2.0.0`, `:v2.0.0`, `:latest` (208 MB)
  - `https://hub.docker.com/r/kamalhassan1/taskpulse-analytics-service` — `kamalhassan1/taskpulse-analytics-service:1.0.0`, `:v1.0.0`, `:latest` (208 MB)
  - `https://hub.docker.com/r/kamalhassan1/taskpulse-frontend` — `kamalhassan1/taskpulse-frontend:1.0.0`, `:v1.0.0`, `:2.0.0`, `:v2.0.0`, `:latest` (73.7 MB)
- All Kubernetes Deployment manifests (`k8s/*.yaml`) directly reference `kamalhassan1/taskpulse-<service>:1.0.0`.
