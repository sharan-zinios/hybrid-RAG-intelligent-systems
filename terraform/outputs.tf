# Terraform Outputs
# Important resource information for application configuration

output "project_id" {
  description = "GCP Project ID"
  value       = var.project_id
}

output "region" {
  description = "GCP Region"
  value       = var.region
}

output "environment" {
  description = "Environment"
  value       = var.environment
}

# Network Outputs
output "vpc_network_name" {
  description = "VPC Network Name"
  value       = google_compute_network.citypulse_vpc.name
}

output "subnet_name" {
  description = "Subnet Name"
  value       = google_compute_subnetwork.citypulse_subnet.name
}

# Storage Outputs
output "data_lake_bucket" {
  description = "Data Lake Bucket Name"
  value       = google_storage_bucket.citypulse_data_lake.name
}

output "frontend_bucket" {
  description = "Frontend Bucket Name"
  value       = google_storage_bucket.citypulse_frontend.name
}

output "vertex_ai_models_bucket" {
  description = "Vertex AI Models Bucket Name"
  value       = google_storage_bucket.vertex_ai_models.name
}

output "frontend_url" {
  description = "Frontend Website URL"
  value       = "https://storage.googleapis.com/${google_storage_bucket.citypulse_frontend.name}/index.html"
}

# Pub/Sub Outputs
output "city_incidents_topic" {
  description = "City Incidents Pub/Sub Topic"
  value       = google_pubsub_topic.city_incidents.name
}

output "incidents_embed_topic" {
  description = "Incidents Embed Pub/Sub Topic"
  value       = google_pubsub_topic.incidents_embed.name
}

output "websocket_updates_topic" {
  description = "WebSocket Updates Pub/Sub Topic"
  value       = google_pubsub_topic.websocket_updates.name
}

# Database Outputs
output "firestore_database" {
  description = "Firestore Database Name"
  value       = google_firestore_database.citypulse_db.name
}

output "bigquery_dataset" {
  description = "BigQuery Dataset ID"
  value       = google_bigquery_dataset.citypulse.dataset_id
}

output "bigquery_table" {
  description = "BigQuery Incidents Table ID"
  value       = google_bigquery_table.incidents.table_id
}

# Vertex AI Outputs
output "vertex_ai_index_endpoint" {
  description = "Vertex AI Index Endpoint ID"
  value       = google_vertex_ai_index_endpoint.incident_endpoint.id
}

output "vertex_ai_index" {
  description = "Vertex AI Index ID"
  value       = google_vertex_ai_index.incident_embeddings.id
}

# GKE Outputs
output "gke_cluster_name" {
  description = "GKE Cluster Name"
  value       = google_container_cluster.citypulse_cluster.name
}

output "gke_cluster_endpoint" {
  description = "GKE Cluster Endpoint"
  value       = google_container_cluster.citypulse_cluster.endpoint
  sensitive   = true
}

# Cloud Run Outputs
output "graph_etl_url" {
  description = "Graph ETL Cloud Run Service URL"
  value       = google_cloud_run_v2_service.graph_etl.uri
}

output "rag_orchestrator_url" {
  description = "RAG Orchestrator Cloud Run Service URL"
  value       = google_cloud_run_v2_service.rag_orchestrator.uri
}

output "websocket_server_url" {
  description = "WebSocket Server Cloud Run Service URL"
  value       = google_cloud_run_v2_service.websocket_server.uri
}

# Cloud Function Outputs
output "ingest_router_function" {
  description = "Ingest Router Cloud Function Name"
  value       = google_cloudfunctions2_function.ingest_router.name
}

# Service Account Outputs
output "vertex_ai_service_account" {
  description = "Vertex AI Service Account Email"
  value       = google_service_account.vertex_ai_sa.email
}

output "cloud_run_service_account" {
  description = "Cloud Run Service Account Email"
  value       = google_service_account.cloud_run_sa.email
}

output "cloud_function_service_account" {
  description = "Cloud Function Service Account Email"
  value       = google_service_account.cloud_function_sa.email
}

output "gke_workload_service_account" {
  description = "GKE Workload Service Account Email"
  value       = google_service_account.gke_workload_sa.email
}

# VPC Connector Output
output "vpc_connector_name" {
  description = "VPC Connector Name"
  value       = google_vpc_access_connector.citypulse_connector.name
}

# Manual Setup Instructions
output "manual_setup_instructions" {
  description = "Instructions for manual setup of unsupported resources"
  value       = <<-EOT
    After Terraform deployment, run these commands to complete setup:
    
    1. Deploy Vertex AI Index:
    gcloud ai index-endpoints deploy-index ${google_vertex_ai_index_endpoint.incident_endpoint.id} \
      --deployed-index-id=citypulse_incidents_${var.environment} \
      --index=${google_vertex_ai_index.incident_embeddings.id} \
      --region=${var.region}
    
    2. Use pre-trained models:
    - Embeddings: projects/${var.project_id}/locations/${var.region}/publishers/google/models/textembedding-gecko@latest
    - Chat: projects/${var.project_id}/locations/${var.region}/publishers/google/models/gemini-1.5-pro
    
    3. Configure GKE cluster:
    gcloud container clusters get-credentials ${google_container_cluster.citypulse_cluster.name} --region=${var.region}
  EOT
}
