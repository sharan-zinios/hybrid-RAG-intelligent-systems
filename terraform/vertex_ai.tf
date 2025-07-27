# Vertex AI Configuration
# AI Platform, Matching Engine, and ML Services

# Get project number for network reference
data "google_project" "current" {}

# Vertex AI Matching Engine Index for vector similarity search
resource "google_vertex_ai_index" "incident_embeddings" {
  region       = var.region
  display_name = "citypulse-incident-embeddings-${var.environment}"
  description  = "Vector index for incident description embeddings"

  metadata {
    contents_delta_uri = "gs://${google_storage_bucket.citypulse_data_lake.name}/embeddings/"
    config {
      dimensions                  = 768
      approximate_neighbors_count = 150
      distance_measure_type       = "DOT_PRODUCT_DISTANCE"
      feature_norm_type          = "UNIT_L2_NORM"

      algorithm_config {
        tree_ah_config {
          leaf_node_embedding_count    = 500
          leaf_nodes_to_search_percent = 7
        }
      }
    }
  }

  depends_on = [google_project_service.apis]
}

# Vertex AI Index Endpoint for serving the index
resource "google_vertex_ai_index_endpoint" "incident_endpoint" {
  region       = var.region
  display_name = "citypulse-incident-endpoint-${var.environment}"
  description  = "Endpoint for incident similarity search"

  # Use proper network format with project number
  network = "projects/${data.google_project.current.number}/global/networks/${google_compute_network.citypulse_vpc.name}"

  depends_on = [google_vertex_ai_index.incident_embeddings]
}

# Note: google_vertex_ai_deployed_index is not available in the current provider version
# This will need to be deployed manually or through gcloud CLI after infrastructure is created
# Command: gcloud ai index-endpoints deploy-index ENDPOINT_ID --deployed-index-id=citypulse_incidents_dev --index=INDEX_ID

# Vertex AI Dataset for ML training
resource "google_vertex_ai_dataset" "incident_dataset" {
  region       = var.region
  display_name = "citypulse-incident-dataset-${var.environment}"

  metadata_schema_uri = "gs://google-cloud-aiplatform/schema/dataset/metadata/tabular_1.0.0.yaml"

  depends_on = [google_project_service.apis]
}

# Service Account for Vertex AI operations
resource "google_service_account" "vertex_ai_sa" {
  account_id   = "citypulse-vertex-ai-${var.environment}"
  display_name = "City Pulse Vertex AI Service Account"
  description  = "Service account for Vertex AI operations"
}

# IAM roles for Vertex AI service account
resource "google_project_iam_member" "vertex_ai_user" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.vertex_ai_sa.email}"
}

resource "google_project_iam_member" "vertex_ai_admin" {
  project = var.project_id
  role    = "roles/aiplatform.admin"
  member  = "serviceAccount:${google_service_account.vertex_ai_sa.email}"
}

resource "google_project_iam_member" "storage_admin" {
  project = var.project_id
  role    = "roles/storage.admin"
  member  = "serviceAccount:${google_service_account.vertex_ai_sa.email}"
}

# Note: For now, we'll use the pre-trained models available through Vertex AI API
# textembedding-gecko@latest and gemini-1.5-pro are available as managed models
# No need to create custom endpoints for these

# Create a simple Cloud Storage bucket for model artifacts
resource "google_storage_bucket" "vertex_ai_models" {
  name          = "${var.project_id}-citypulse-models-${var.environment}"
  location      = var.region
  force_destroy = true

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.apis]
}

# Note: Pipeline jobs and batch prediction jobs are not supported in current provider
# These can be created using gcloud CLI or the Vertex AI console:
# 
# For batch embedding:
# gcloud ai custom-jobs create --region=us-central1 --config=batch_embedding_config.yaml
#
# For retraining pipeline:
# gcloud ai pipelines runs create --region=us-central1 --pipeline-job=retraining_pipeline.yaml
