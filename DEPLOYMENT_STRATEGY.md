# City Pulse Deployment Strategy
**Production-Ready Deployment Guide for Graph-RAG Urban Management System**

## 🎯 Deployment Overview

City Pulse follows a multi-environment deployment strategy with automated testing, monitoring, and rollback capabilities. The system is designed for high availability, scalability, and security in production environments.

## 🏗️ Architecture Deployment Layers

### Layer 1: Infrastructure Foundation
- **Google Cloud Project Setup**
- **VPC Network & Security**
- **IAM Roles & Service Accounts**
- **API Enablement**

### Layer 2: Data & Storage Services
- **Pub/Sub Topics & Subscriptions**
- **Firestore Database**
- **BigQuery Analytics**
- **Cloud Storage**

### Layer 3: AI & Graph Services
- **Vertex AI Configuration**
- **GKE Autopilot Cluster**
- **Memgraph Graph Database**
- **Vector Embeddings Store**

### Layer 4: Compute Services
- **Cloud Run Microservices**
- **Cloud Functions**
- **Load Balancers**
- **Auto-scaling Configuration**

### Layer 5: Monitoring & Security
- **Cloud Monitoring**
- **Logging & Alerting**
- **Security Policies**
- **Backup & Recovery**

## 🌍 Environment Strategy

### Development Environment (`dev`)
```yaml
Purpose: Feature development and testing
Resources:
  - Minimal compute instances
  - Shared Vertex AI resources
  - Development data subset
  - Basic monitoring
Characteristics:
  - Fast deployment cycles
  - Experimental features enabled
  - Cost-optimized configuration
  - Relaxed security policies
```

### Staging Environment (`staging`)
```yaml
Purpose: Pre-production validation
Resources:
  - Production-like sizing
  - Dedicated AI resources
  - Full dataset testing
  - Comprehensive monitoring
Characteristics:
  - Production data simulation
  - Performance testing
  - Security validation
  - Integration testing
```

### Production Environment (`prod`)
```yaml
Purpose: Live system serving users
Resources:
  - High-availability setup
  - Dedicated premium resources
  - Multi-region deployment
  - Full monitoring suite
Characteristics:
  - 99.9% uptime SLA
  - Auto-scaling enabled
  - Security hardening
  - Disaster recovery
```

## 🚀 Deployment Phases

### Phase 1: Infrastructure Provisioning (5-10 minutes)

```powershell
# 1. Enable APIs and create base infrastructure
terraform apply -target=google_project_service.apis
terraform apply -target=google_compute_network.citypulse_vpc
terraform apply -target=google_compute_subnetwork.citypulse_subnet

# 2. Create service accounts and IAM
terraform apply -target=google_service_account.cloud_run_sa
terraform apply -target=google_service_account.cloud_function_sa
terraform apply -target=google_service_account.gke_workload_sa
```

### Phase 2: Data Services Deployment (3-5 minutes)

```powershell
# 1. Deploy Pub/Sub infrastructure
terraform apply -target=google_pubsub_topic.city_incidents
terraform apply -target=google_pubsub_subscription.incidents_embed_sub

# 2. Create databases
terraform apply -target=google_firestore_database.citypulse_db
terraform apply -target=google_bigquery_dataset.citypulse_dataset
```

### Phase 3: AI Services Setup (10-15 minutes)

```powershell
# 1. Deploy Vertex AI resources
terraform apply -target=google_vertex_ai_index.incident_embeddings
terraform apply -target=google_vertex_ai_index_endpoint.incident_embeddings_endpoint

# 2. Create GKE cluster for Memgraph
terraform apply -target=google_container_cluster.citypulse_cluster
```

### Phase 4: Application Deployment (15-20 minutes)

```powershell
# 1. Build and push container images
.\scripts\build-and-push.ps1 -ProjectId $PROJECT_ID

# 2. Deploy Memgraph to GKE
kubectl apply -f k8s/memgraph-namespace.yaml
kubectl apply -f k8s/memgraph-deployment.yaml
kubectl apply -f k8s/memgraph-service.yaml

# 3. Deploy Cloud Run services
terraform apply -target=google_cloud_run_v2_service.graph_etl
terraform apply -target=google_cloud_run_v2_service.rag_orchestrator
terraform apply -target=google_cloud_run_v2_service.websocket_server

# 4. Deploy Cloud Functions
terraform apply -target=google_cloudfunctions2_function.ingest_router
```

### Phase 5: Validation & Testing (10-15 minutes)

```powershell
# Run comprehensive system tests
.\scripts\test-complete-system.ps1 -ProjectId $PROJECT_ID -Environment $ENVIRONMENT
```

## 🔄 CI/CD Pipeline Strategy

### Automated Deployment Pipeline

```yaml
# .github/workflows/deploy.yml
name: City Pulse Deployment

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Run Unit Tests
        run: |
          python -m pytest services/*/tests/
      
  build:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - name: Build Docker Images
        run: |
          docker build -t gcr.io/$PROJECT_ID/citypulse-graph-etl:$GITHUB_SHA services/graph-etl/
          docker build -t gcr.io/$PROJECT_ID/citypulse-rag-orchestrator:$GITHUB_SHA services/rag-orchestrator/
          docker build -t gcr.io/$PROJECT_ID/citypulse-websocket-server:$GITHUB_SHA services/websocket-server/
      
      - name: Push to Registry
        run: |
          docker push gcr.io/$PROJECT_ID/citypulse-graph-etl:$GITHUB_SHA
          docker push gcr.io/$PROJECT_ID/citypulse-rag-orchestrator:$GITHUB_SHA
          docker push gcr.io/$PROJECT_ID/citypulse-websocket-server:$GITHUB_SHA

  deploy-dev:
    needs: build
    if: github.ref == 'refs/heads/develop'
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to Development
        run: |
          ./scripts/deploy-complete-system.ps1 -ProjectId $PROJECT_ID -Environment dev -ImageTag $GITHUB_SHA

  deploy-staging:
    needs: build
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to Staging
        run: |
          ./scripts/deploy-complete-system.ps1 -ProjectId $PROJECT_ID -Environment staging -ImageTag $GITHUB_SHA
      
      - name: Run Integration Tests
        run: |
          ./scripts/test-complete-system.ps1 -ProjectId $PROJECT_ID -Environment staging

  deploy-prod:
    needs: deploy-staging
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    environment: production
    steps:
      - name: Deploy to Production
        run: |
          ./scripts/deploy-complete-system.ps1 -ProjectId $PROJECT_ID -Environment prod -ImageTag $GITHUB_SHA
```

## 🛡️ Security Deployment Considerations

### 1. Network Security

```hcl
# VPC-SC Perimeter for Production
resource "google_access_context_manager_access_policy" "citypulse_policy" {
  parent = "organizations/${var.org_id}"
  title  = "City Pulse Access Policy"
}

resource "google_access_context_manager_service_perimeter" "citypulse_perimeter" {
  parent = "accessPolicies/${google_access_context_manager_access_policy.citypulse_policy.name}"
  name   = "accessPolicies/${google_access_context_manager_access_policy.citypulse_policy.name}/servicePerimeters/citypulse_perimeter"
  title  = "City Pulse Service Perimeter"

  status {
    restricted_services = [
      "aiplatform.googleapis.com",
      "bigquery.googleapis.com",
      "firestore.googleapis.com",
      "pubsub.googleapis.com"
    ]

    resources = [
      "projects/${var.project_id}"
    ]
  }
}
```

### 2. IAM Security

```hcl
# Principle of least privilege
resource "google_project_iam_custom_role" "citypulse_graph_etl" {
  role_id     = "citypulse.graphEtl"
  title       = "City Pulse Graph ETL Role"
  description = "Custom role for Graph ETL service"
  
  permissions = [
    "pubsub.messages.ack",
    "pubsub.subscriptions.consume",
    "aiplatform.endpoints.predict",
    "firestore.documents.get",
    "firestore.documents.write"
  ]
}
```

### 3. Secrets Management

```hcl
# Use Secret Manager for sensitive data
resource "google_secret_manager_secret" "memgraph_password" {
  secret_id = "memgraph-password-${var.environment}"
  
  replication {
    automatic = true
  }
}

resource "google_secret_manager_secret_version" "memgraph_password" {
  secret      = google_secret_manager_secret.memgraph_password.id
  secret_data = var.memgraph_password
}
```

## 📊 Monitoring & Observability Strategy

### 1. Service Level Indicators (SLIs)

```yaml
SLIs:
  Availability:
    - Graph ETL Service: 99.5%
    - RAG Orchestrator: 99.9%
    - WebSocket Server: 99.5%
    - Memgraph Database: 99.9%
  
  Latency:
    - RAG Query Response: < 2 seconds (95th percentile)
    - Graph ETL Processing: < 5 seconds (95th percentile)
    - WebSocket Message Delivery: < 100ms (95th percentile)
  
  Throughput:
    - Incident Processing: 1000 incidents/minute
    - Concurrent RAG Queries: 100 queries/second
    - WebSocket Connections: 10,000 concurrent
```

### 2. Alerting Configuration

```yaml
# Cloud Monitoring Alerts
alerts:
  - name: "High Error Rate"
    condition: "error_rate > 5%"
    duration: "5 minutes"
    notification: "pager-duty"
  
  - name: "High Latency"
    condition: "p95_latency > 3 seconds"
    duration: "2 minutes"
    notification: "slack"
  
  - name: "Service Down"
    condition: "uptime < 99%"
    duration: "1 minute"
    notification: "pager-duty"
```

### 3. Logging Strategy

```yaml
Structured Logging:
  Format: JSON
  Fields:
    - timestamp
    - severity
    - service_name
    - trace_id
    - user_id
    - incident_id
    - latency_ms
    - error_code
  
  Retention:
    - Development: 7 days
    - Staging: 30 days
    - Production: 90 days
```

## 🔄 Rollback Strategy

### Automated Rollback Triggers

```yaml
Rollback Conditions:
  - Error rate > 10% for 5 minutes
  - Latency > 5 seconds for 3 minutes
  - Service availability < 95% for 2 minutes
  - Failed health checks for 1 minute

Rollback Process:
  1. Stop new deployments
  2. Revert to previous container images
  3. Update Cloud Run services
  4. Validate service health
  5. Send notifications
```

### Manual Rollback Commands

```powershell
# Quick rollback script
function Invoke-Rollback {
    param(
        [string]$ProjectId,
        [string]$Environment,
        [string]$PreviousImageTag
    )
    
    # Rollback Cloud Run services
    gcloud run services update citypulse-graph-etl-$Environment `
        --image=gcr.io/$ProjectId/citypulse-graph-etl:$PreviousImageTag `
        --region=us-central1
    
    gcloud run services update citypulse-rag-orchestrator-$Environment `
        --image=gcr.io/$ProjectId/citypulse-rag-orchestrator:$PreviousImageTag `
        --region=us-central1
    
    gcloud run services update citypulse-websocket-server-$Environment `
        --image=gcr.io/$ProjectId/citypulse-websocket-server:$PreviousImageTag `
        --region=us-central1
    
    # Validate rollback
    .\scripts\test-complete-system.ps1 -ProjectId $ProjectId -Environment $Environment
}
```

## 🌐 Multi-Region Deployment

### Primary Region: us-central1
- Full deployment with all services
- Primary Memgraph instance
- Main data processing

### Secondary Region: us-east1
- Read replicas for Firestore
- Backup Memgraph instance
- Disaster recovery setup

### Global Services
- Cloud CDN for static assets
- Global Load Balancer
- Cross-region data replication

```hcl
# Multi-region setup
resource "google_cloud_run_v2_service" "rag_orchestrator_secondary" {
  name     = "citypulse-rag-orchestrator-${var.environment}"
  location = "us-east1"
  
  # Same configuration as primary
  template {
    # ... configuration
  }
}

# Global Load Balancer
resource "google_compute_global_forwarding_rule" "citypulse_lb" {
  name       = "citypulse-lb-${var.environment}"
  target     = google_compute_target_https_proxy.citypulse_proxy.id
  port_range = "443"
}
```

## 📈 Performance Optimization

### 1. Auto-scaling Configuration

```yaml
Cloud Run Scaling:
  Graph ETL:
    min_instances: 0
    max_instances: 10
    concurrency: 100
    cpu_throttling: false
  
  RAG Orchestrator:
    min_instances: 1
    max_instances: 20
    concurrency: 50
    cpu_throttling: false
  
  WebSocket Server:
    min_instances: 1
    max_instances: 15
    concurrency: 1000
    cpu_throttling: false
```

### 2. Resource Optimization

```yaml
Resource Limits:
  Graph ETL:
    cpu: "2"
    memory: "2Gi"
    startup_timeout: "300s"
  
  RAG Orchestrator:
    cpu: "2"
    memory: "4Gi"
    startup_timeout: "300s"
  
  WebSocket Server:
    cpu: "1"
    memory: "1Gi"
    startup_timeout: "180s"
```

## 🔧 Maintenance & Updates

### Scheduled Maintenance Windows
- **Development**: Anytime
- **Staging**: Weekdays 2-4 AM UTC
- **Production**: Sundays 2-4 AM UTC

### Update Strategy
1. **Rolling Updates**: Zero-downtime deployments
2. **Blue-Green**: For major version changes
3. **Canary**: For high-risk updates

### Backup Strategy
```yaml
Backup Schedule:
  Firestore: Daily snapshots, 30-day retention
  BigQuery: Weekly exports to Cloud Storage
  Memgraph: Daily dumps to Cloud Storage
  Configuration: Git-based version control
```

## 🚨 Disaster Recovery

### Recovery Time Objectives (RTO)
- **Critical Services**: 15 minutes
- **Non-critical Services**: 1 hour
- **Full System**: 4 hours

### Recovery Point Objectives (RPO)
- **Real-time Data**: 5 minutes
- **Analytics Data**: 1 hour
- **Configuration**: 0 (Git-based)

### DR Procedures
1. **Incident Detection**: Automated monitoring alerts
2. **Assessment**: Determine impact and required actions
3. **Failover**: Switch to secondary region if needed
4. **Recovery**: Restore services and validate functionality
5. **Post-mortem**: Document lessons learned

---

## 📋 Deployment Checklist

### Pre-deployment
- [ ] Code review completed
- [ ] Unit tests passing
- [ ] Integration tests passing
- [ ] Security scan completed
- [ ] Performance benchmarks met
- [ ] Documentation updated

### Deployment
- [ ] Infrastructure provisioned
- [ ] Services deployed
- [ ] Health checks passing
- [ ] Monitoring configured
- [ ] Alerts configured
- [ ] Backup verified

### Post-deployment
- [ ] End-to-end tests passing
- [ ] Performance metrics normal
- [ ] Error rates acceptable
- [ ] User acceptance testing
- [ ] Rollback plan confirmed
- [ ] Team notified

---

**City Pulse Deployment Strategy** - Ensuring reliable, scalable, and secure deployments for urban incident management.
