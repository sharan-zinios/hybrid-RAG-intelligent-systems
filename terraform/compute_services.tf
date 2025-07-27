# Compute Services Configuration
# GKE, Cloud Run, Cloud Functions

# GKE Autopilot Cluster for Memgraph
resource "google_container_cluster" "citypulse_cluster" {
  name     = "citypulse-cluster-${var.environment}"
  location = var.region

  # Enable Autopilot
  enable_autopilot = true

  network    = google_compute_network.citypulse_vpc.name
  subnetwork = google_compute_subnetwork.citypulse_subnet.name

  ip_allocation_policy {
    cluster_secondary_range_name  = "gke-pods"
    services_secondary_range_name = "gke-services"
  }

  # Private cluster configuration
  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = false
    master_ipv4_cidr_block  = "172.16.0.0/28"
  }

  # Note: network_policy is not compatible with Autopilot
  # Autopilot clusters have network policy enabled by default

  # Workload Identity
  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  depends_on = [
    google_project_service.apis,
    google_compute_network.citypulse_vpc,
    google_compute_subnetwork.citypulse_subnet
  ]
}

# Service Account for GKE workloads
resource "google_service_account" "gke_workload_sa" {
  account_id   = "citypulse-gke-workload-${var.environment}"
  display_name = "City Pulse GKE Workload Service Account"
  description  = "Service account for GKE workloads"
}

# IAM binding for GKE workload identity
resource "google_service_account_iam_binding" "gke_workload_identity" {
  service_account_id = google_service_account.gke_workload_sa.name
  role               = "roles/iam.workloadIdentityUser"

  members = [
    "serviceAccount:${var.project_id}.svc.id.goog[default/memgraph-sa]",
    "serviceAccount:${var.project_id}.svc.id.goog[default/graph-etl-sa]"
  ]
}

# Cloud Run Service for Graph ETL
resource "google_cloud_run_v2_service" "graph_etl" {
  name     = "citypulse-graph-etl-${var.environment}"
  location = var.region

  template {
    scaling {
      min_instance_count = 0
      max_instance_count = 10
    }

    containers {
      image = "gcr.io/${var.project_id}/citypulse-graph-etl:latest"

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "2"
          memory = "2Gi"
        }
      }

      env {
        name  = "PROJECT_ID"
        value = var.project_id
      }

      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }

      env {
        name  = "MEMGRAPH_HOST"
        value = "memgraph.default.svc.cluster.local"
      }

      env {
        name  = "PUBSUB_SUBSCRIPTION"
        value = google_pubsub_subscription.incidents_embed_sub.name
      }
    }

    service_account = google_service_account.cloud_run_sa.email

    vpc_access {
      connector = google_vpc_access_connector.citypulse_connector.id
    }
  }

  traffic {
    percent = 100
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
  }

  depends_on = [
    google_project_service.apis,
    google_service_account.cloud_run_sa
  ]
}

# Cloud Run Service for RAG Orchestrator
resource "google_cloud_run_v2_service" "rag_orchestrator" {
  name     = "citypulse-rag-orchestrator-${var.environment}"
  location = var.region
  project  = var.project_id # Ensure project is explicitly set if not inherited from provider

  template {
    # CORRECT: service_account goes directly under 'template'
    service_account = google_service_account.cloud_run_sa.email

    scaling {
      min_instance_count = 1
      max_instance_count = 20
    }

    containers {
      image = "gcr.io/${var.project_id}/citypulse-rag-orchestrator:latest"

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "2"
          memory = "4Gi"
        }
      }

      env {
        name  = "PROJECT_ID"
        value = var.project_id
      }

      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }

      env {
        name  = "VERTEX_AI_REGION"
        value = var.region
      }

      env {
        name  = "MEMGRAPH_HOST"
        value = "memgraph.default.svc.cluster.local"
      }

      # STARTUP PROBE - CORRECT LOCATION: INSIDE THE 'containers' BLOCK
      startup_probe {
        period_seconds = 5
        timeout_seconds = 300
        failure_threshold = 1
        tcp_socket {
          port = 8080
        }
      }
    }

    vpc_access {
      connector = google_vpc_access_connector.citypulse_connector.id
      # egress = "ALL_TRAFFIC" # Consider adding this if you need all outbound traffic to go through the VPC
    }
  }

  traffic {
    percent = 100
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
  }

  depends_on = [
    google_project_service.apis,
    google_service_account.cloud_run_sa
  ]
}
# Cloud Run Service for WebSocket Server
resource "google_cloud_run_v2_service" "websocket_server" {
  name     = "citypulse-websocket-${var.environment}"
  location = var.region

  template {
    scaling {
      min_instance_count = 1
      max_instance_count = 5
    }

    containers {
      image = "gcr.io/${var.project_id}/citypulse-websocket:latest"

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
      }

      env {
        name  = "PROJECT_ID"
        value = var.project_id
      }

      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }

      env {
        name  = "PUBSUB_SUBSCRIPTION"
        value = google_pubsub_subscription.websocket_updates_sub.name
      }
    }

    service_account = google_service_account.cloud_run_sa.email
  }

  traffic {
    percent = 100
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
  }

  depends_on = [
    google_project_service.apis,
    google_service_account.cloud_run_sa
  ]
}

# Service Account for Cloud Run services
resource "google_service_account" "cloud_run_sa" {
  account_id   = "citypulse-cloud-run-${var.environment}"
  display_name = "City Pulse Cloud Run Service Account"
  description  = "Service account for Cloud Run services"
}

# IAM roles for Cloud Run service account
resource "google_project_iam_member" "cloud_run_pubsub" {
  project = var.project_id
  role    = "roles/pubsub.subscriber"
  member  = "serviceAccount:${google_service_account.cloud_run_sa.email}"
}

resource "google_project_iam_member" "cloud_run_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.cloud_run_sa.email}"
}

resource "google_project_iam_member" "cloud_run_vertex_ai" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.cloud_run_sa.email}"
}

# VPC Connector for Cloud Run to access private resources
resource "google_vpc_access_connector" "citypulse_connector" {
  name          = "citypulse-connector-${var.environment}"
  region        = var.region
  ip_cidr_range = "10.8.0.0/28"
  network       = google_compute_network.citypulse_vpc.name

  depends_on = [google_project_service.apis]
}

# Upload function source code
data "archive_file" "function_source" {
  type        = "zip"
  source_dir  = "${path.root}/../functions/ingest-router"
  output_path = "${path.root}/../functions/ingest-router.zip"
}

resource "google_storage_bucket_object" "function_source" {
  name   = "functions/ingest-router.zip"
  bucket = google_storage_bucket.citypulse_data_lake.name
  source = data.archive_file.function_source.output_path

  depends_on = [data.archive_file.function_source]
}

# Cloud Function for data ingestion
resource "google_cloudfunctions2_function" "ingest_router" {
  name     = "citypulse-ingest-router-${var.environment}"
  location = var.region

  build_config {
    runtime     = "python311"
    entry_point = "ingest_router"

    source {
      storage_source {
        bucket = google_storage_bucket.citypulse_data_lake.name
        object = google_storage_bucket_object.function_source.name
      }
    }
  }

  service_config {
    max_instance_count = 100
    min_instance_count = 0
    available_memory   = "256M"
    timeout_seconds    = 60

    environment_variables = {
      PROJECT_ID  = var.project_id
      ENVIRONMENT = var.environment
    }

    service_account_email = google_service_account.cloud_function_sa.email
  }

  event_trigger {
    trigger_region = var.region
    event_type     = "google.cloud.pubsub.topic.v1.messagePublished"
    pubsub_topic   = google_pubsub_topic.city_incidents.id
  }

  depends_on = [
    google_project_service.apis,
    google_service_account.cloud_function_sa,
    google_storage_bucket_object.function_source
  ]
}

# Service Account for Cloud Functions
resource "google_service_account" "cloud_function_sa" {
  account_id   = "citypulse-cloud-function-${var.environment}"
  display_name = "City Pulse Cloud Function Service Account"
  description  = "Service account for Cloud Functions"
}

# IAM roles for Cloud Function service account
resource "google_project_iam_member" "cloud_function_pubsub" {
  project = var.project_id
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_service_account.cloud_function_sa.email}"
}

resource "google_project_iam_member" "cloud_function_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.cloud_function_sa.email}"
}

resource "google_project_iam_member" "cloud_function_bigquery" {
  project = var.project_id
  role    = "roles/bigquery.dataEditor"
  member  = "serviceAccount:${google_service_account.cloud_function_sa.email}"
}
