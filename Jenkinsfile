pipeline {
    agent any

    triggers {
        githubPush()
    }

    parameters {
        string(name: 'DOCKERHUB_USER', defaultValue: 'DOCKERHUB_USER_PLACEHOLDER', description: 'DockerHub username or organization')
        string(name: 'APP_VERSION', defaultValue: '1.0.0', description: 'Semantic application version tag')
        booleanParam(name: 'PUSH_TO_DOCKERHUB', defaultValue: true, description: 'Push built Docker images to DockerHub')
        booleanParam(name: 'RUN_LOAD_TEST', defaultValue: true, description: 'Run short Locust workload evaluation after monitoring deploy')
        booleanParam(name: 'RUN_CLEANUP', defaultValue: false, description: 'Automatically run cleanup stage after delay')
        string(name: 'CLEANUP_DELAY_SECONDS', defaultValue: '300', description: 'Verification delay in seconds before cleanup')
    }

    environment {
        IMAGE_PREFIX = "${params.DOCKERHUB_USER}"
        IMAGE_TAG = "${params.APP_VERSION}-${env.BUILD_NUMBER ?: 'local'}"
        K8S_NAMESPACE = 'taskpulse'
        MON_NAMESPACE = 'monitoring'
        APP_BASE_URL = 'http://127.0.0.1:18080'
        SCREENSHOT_DIR = "${WORKSPACE}/reports/screenshots"
        DOCKER_BUILDKIT = '1'
    }

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '15'))
        disableConcurrentBuilds()
    }

    stages {
        stage('1. Code Fetch') {
            steps {
                script {
                    def scmVars = checkout scm
                    env.GIT_BRANCH_NAME = scmVars.GIT_BRANCH ?: sh(script: 'git rev-parse --abbrev-ref HEAD', returnStdout: true).trim()
                    env.GIT_COMMIT_SHORT = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    env.GIT_REPO_URL = sh(script: 'git config --get remote.origin.url || echo "local"', returnStdout: true).trim()
                    echo "=============================================="
                    echo "Repository URL : ${env.GIT_REPO_URL}"
                    echo "Git Branch     : ${env.GIT_BRANCH_NAME}"
                    echo "Git Commit     : ${env.GIT_COMMIT_SHORT}"
                    echo "Checkout Status: SUCCESS"
                    echo "=============================================="
                }
            }
        }

        stage('2. Code Build') {
            steps {
                sh '''
                    set -euo pipefail
                    for svc in auth-service task-service analytics-service; do
                        echo "[BUILD] Resolving dependencies and compiling ${svc} in Docker build agent..."
                        docker run --rm \
                            -v "${WORKSPACE}/services/${svc}:/src" \
                            -w /src \
                            python:3.12-slim \
                            sh -c "pip install --no-cache-dir -r requirements.txt && python -m py_compile app.py $(test -f db.py && echo db.py || true)"
                    done
                    echo "[BUILD] Verifying frontend static files..."
                    test -f services/frontend/public/index.html
                    test -f services/frontend/public/styles.css
                    test -f services/frontend/public/app.js
                    echo "[BUILD] All microservices built successfully."
                '''
            }
        }

        stage('3. Code Unit Testing') {
            steps {
                sh '''
                    set -euo pipefail
                    mkdir -p reports
                    for svc in auth-service task-service analytics-service; do
                        echo "[UNIT TEST] Running pytest for ${svc}..."
                        docker run --rm \
                            -v "${WORKSPACE}/services/${svc}:/src" \
                            -v "${WORKSPACE}/reports:/reports" \
                            -w /src \
                            python:3.12-slim \
                            sh -c "pip install --no-cache-dir -q -r requirements.txt && pytest tests/ -v --junitxml=/reports/junit-${svc}.xml"
                    done
                '''
            }
            post {
                always {
                    junit allowEmptyResults: false, testResults: 'reports/junit-*.xml'
                }
            }
        }

        stage('4. Docker Image Creation') {
            steps {
                script {
                    def services = ['auth-service', 'task-service', 'analytics-service', 'frontend']
                    for (svc in services) {
                        sh """
                            set -euo pipefail
                            echo "[DOCKER BUILD] Building ${IMAGE_PREFIX}/taskpulse-${svc}:${IMAGE_TAG}..."
                            docker build \
                                -t "${IMAGE_PREFIX}/taskpulse-${svc}:${IMAGE_TAG}" \
                                -t "${IMAGE_PREFIX}/taskpulse-${svc}:v${params.APP_VERSION}" \
                                -t "${IMAGE_PREFIX}/taskpulse-${svc}:latest" \
                                services/${svc}
                        """
                    }
                    if (params.PUSH_TO_DOCKERHUB) {
                        withCredentials([usernamePassword(
                            credentialsId: 'dockerhub-creds',
                            usernameVariable: 'DH_USER',
                            passwordVariable: 'DH_PASS'
                        )]) {
                            sh 'echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin'
                            for (svc in services) {
                                sh """
                                    docker push "${IMAGE_PREFIX}/taskpulse-${svc}:${IMAGE_TAG}"
                                    docker push "${IMAGE_PREFIX}/taskpulse-${svc}:v${params.APP_VERSION}"
                                    docker push "${IMAGE_PREFIX}/taskpulse-${svc}:latest"
                                """
                            }
                            sh 'docker logout'
                        }
                    } else {
                        echo "[DOCKER] PUSH_TO_DOCKERHUB=false — skipping registry push."
                    }
                }
            }
        }

        stage('5. Functional Testing (Selenium)') {
            steps {
                sh '''
                    set -euo pipefail
                    mkdir -p reports/screenshots
                    export IMAGE_PREFIX="${IMAGE_PREFIX}"
                    export APP_VERSION="${params.APP_VERSION}"
                    docker compose down -v --remove-orphans || true
                    APP_VERSION="${params.APP_VERSION}" IMAGE_PREFIX="taskpulse" docker compose up -d --build
                    echo "[E2E] Waiting for TaskPulse frontend to become healthy..."
                    for i in $(seq 1 40); do
                        if curl -sf http://127.0.0.1:18080/health >/dev/null && \
                           curl -sf http://127.0.0.1:15001/ready >/dev/null && \
                           curl -sf http://127.0.0.1:15002/ready >/dev/null && \
                           curl -sf http://127.0.0.1:15003/ready >/dev/null; then
                            echo "[E2E] All services ready."
                            break
                        fi
                        sleep 2
                    done
                    python3 -m pytest tests/functional/test_e2e_selenium.py \
                        -v \
                        --junitxml=reports/junit-functional.xml \
                        --html=reports/functional-report.html \
                        --self-contained-html
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/junit-functional.xml'
                    archiveArtifacts artifacts: 'reports/functional-report.html,reports/screenshots/**', allowEmptyArchive: true
                    sh 'docker compose down -v --remove-orphans || true'
                }
            }
        }

        stage('6. Kubernetes Deployment') {
            steps {
                sh '''
                    set -euo pipefail
                    echo "[K8S] Verifying Minikube cluster connectivity..."
                    kubectl cluster-info
                    if [ "${PUSH_TO_DOCKERHUB}" = "true" ]; then
                        sed "s|IMAGE_PREFIX_PLACEHOLDER|${IMAGE_PREFIX}|g; s|IMAGE_TAG_PLACEHOLDER|${IMAGE_TAG}|g" -i k8s/*.yaml || true
                    fi
                    bash scripts/deploy-k8s.sh
                    kubectl get all,pv,pvc,hpa -n "${K8S_NAMESPACE}"
                '''
            }
        }

        stage('7. Prometheus & Grafana Monitoring') {
            steps {
                sh '''
                    set -euo pipefail
                    kubectl apply -f k8s/monitoring/namespace.yaml
                    kubectl apply -f k8s/monitoring/
                    kubectl rollout status deployment/kube-state-metrics -n "${MON_NAMESPACE}" --timeout=120s
                    kubectl rollout status deployment/prometheus -n "${MON_NAMESPACE}" --timeout=120s
                    kubectl rollout status deployment/grafana -n "${MON_NAMESPACE}" --timeout=120s
                    kubectl get pods,svc -n "${MON_NAMESPACE}"
                    if [ "${RUN_LOAD_TEST}" = "true" ]; then
                        MINIKUBE_IP=$(minikube ip)
                        locust -f loadtest/locustfile.py \
                            --host "http://${MINIKUBE_IP}:30080" \
                            --headless -u 15 -r 3 -t 45s \
                            --csv=reports/locust_jenkins \
                            --html=reports/locust_jenkins.html
                    fi
                '''
            }
            post {
                always {
                    archiveArtifacts artifacts: 'reports/locust_jenkins*', allowEmptyArchive: true
                }
            }
        }

        stage('8. Cleanup') {
            when {
                expression { return params.RUN_CLEANUP == true }
            }
            steps {
                sh '''
                    set -euo pipefail
                    echo "[CLEANUP] Waiting ${CLEANUP_DELAY_SECONDS}s for application & monitoring verification..."
                    sleep "${CLEANUP_DELAY_SECONDS}"
                    IMAGE_PREFIX="${IMAGE_PREFIX}" bash scripts/cleanup.sh
                '''
            }
        }
    }

    post {
        success {
            echo "Pipeline completed successfully for TaskPulse v${params.APP_VERSION} (commit ${env.GIT_COMMIT_SHORT})."
        }
        failure {
            echo "Pipeline failed — subsequent stages were halted. Inspect test reports and archived screenshots."
        }
    }
}
