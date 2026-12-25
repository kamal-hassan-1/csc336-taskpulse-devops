# AWS EC2 Jenkins & GitHub Webhook Setup Guide

This guide documents how to deploy the **TaskPulse CI/CD Pipeline** on an AWS EC2 Ubuntu 24.04 instance with GitHub Webhook integration and DockerHub publishing (per the CSC336 Lab Project learning outcomes).

## 1. Provision AWS EC2 Instance
- **AMI**: Ubuntu Server 24.04 LTS (64-bit x86)
- **Instance Type**: `t3.medium` (2 vCPU, 4 GiB RAM) minimum for Jenkins + Docker + Minikube
- **Storage**: 30 GiB gp3 EBS
- **Security Group Inbound Rules**:
  - SSH `22/tcp` (your IP)
  - Jenkins UI `8080/tcp` (trusted IP / GitHub webhook IP ranges)
  - TaskPulse NodePort `30080/tcp`
  - Prometheus `30090/tcp`
  - Grafana `30030/tcp`

## 2. Install Docker, Jenkins, kubectl, and Minikube
```bash
sudo apt-get update
sudo apt-get install -y fontconfig openjdk-17-jre curl git python3 python3-pip

# Docker
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"

# Jenkins LTS
curl -fsSL https://pkg.jenkins.io/debian-stable/jenkins.io-2023.key | sudo tee \
  /usr/share/keyrings/jenkins-keyring.asc > /dev/null
echo deb [signed-by=/usr/share/keyrings/jenkins-keyring.asc] \
  https://pkg.jenkins.io/debian-stable binary/ | sudo tee \
  /etc/apt/sources.list.d/jenkins.list > /dev/null
sudo apt-get update && sudo apt-get install -y jenkins
sudo usermod -aG docker jenkins
sudo systemctl enable --now jenkins

# Retrieve initial Jenkins admin password
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
```

## 3. Configure Jenkins Plugins & Credentials
1. Install plugins: **Git**, **Pipeline (`workflow-aggregator`)**, **Docker Pipeline (`docker-workflow`)**, **GitHub Integration (`github`)**, **JUnit**, **HTML Publisher**, **Timestamper**.
2. Navigate to **Manage Jenkins → Credentials → System → Global credentials**:
   - Add **Username with password** with ID `dockerhub-creds` containing your DockerHub username and Access Token.
3. Create a **Pipeline** job named `taskpulse-cicd`:
   - Check **GitHub hook trigger for GITScm polling**
   - Definition: **Pipeline script from SCM → Git**
   - Repository URL: `https://github.com/kamal-hassan-1/csc336-taskpulse-devops.git`
   - Branch: `*/main`
   - Script Path: `Jenkinsfile`

## 4. Configure GitHub Webhook
1. Open your GitHub repository → **Settings → Webhooks → Add webhook**.
2. **Payload URL**: `http://<EC2_PUBLIC_IP>:8080/github-webhook/`
3. **Content type**: `application/json`
4. **Events**: Select **Just the push event**.
5. Save and verify the green checkmark ping delivery. Any `git push` to `main` automatically triggers the 8-stage Jenkins pipeline.
