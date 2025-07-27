# GKE Autopilot Cluster Configuration
# For Memgraph Graph Database

# GKE Autopilot Cluster
resource "google_container_cluster" "citypulse_gke" {
  name     = "citypulse-gke-${var.environment}"
  location = var.region

  # Enable Autopilot mode
  enable_autopilot = true
  
  # Allow Terraform to manage cluster lifecycle
  deletion_protection = false

  # Network configuration
  network    = google_compute_network.citypulse_vpc.id
  subnetwork = google_compute_subnetwork.citypulse_subnet.id

  # IP allocation policy for pods and services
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

  # Master authorized networks
  master_authorized_networks_config {
    cidr_blocks {
      cidr_block   = "0.0.0.0/0"
      display_name = "All networks"
    }
  }

  # Workload Identity for secure pod-to-GCP service communication
  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  # Addons - compatible with Autopilot
  addons_config {
    horizontal_pod_autoscaling {
      disabled = false
    }
    http_load_balancing {
      disabled = false
    }
  }

  # Logging and monitoring
  logging_config {
    enable_components = ["SYSTEM_COMPONENTS", "WORKLOADS"]
  }

  monitoring_config {
    enable_components = ["SYSTEM_COMPONENTS"]
  }

  maintenance_policy {
    recurring_window {
      start_time = "2025-07-28T02:00:00Z"
      end_time   = "2025-07-28T14:00:00Z" # This is a 12-hour window
      recurrence = "FREQ=WEEKLY;BYDAY=SU"
    }
  }

  depends_on = [
    google_project_service.apis,
    google_compute_network.citypulse_vpc,
    google_compute_subnetwork.citypulse_subnet
  ]
}

# Service Account for Memgraph workloads
resource "google_service_account" "memgraph_sa" {
  account_id   = "citypulse-memgraph-${var.environment}"
  display_name = "City Pulse Memgraph Service Account"
  description  = "Service account for Memgraph graph database workloads"
}

# IAM binding for Workload Identity
resource "google_service_account_iam_binding" "memgraph_workload_identity" {
  service_account_id = google_service_account.memgraph_sa.name
  role               = "roles/iam.workloadIdentityUser"

  members = [
    "serviceAccount:${var.project_id}.svc.id.goog[memgraph/memgraph]"
  ]
}

# Grant necessary permissions to Memgraph service account
resource "google_project_iam_member" "memgraph_storage_access" {
  project = var.project_id
  role    = "roles/storage.objectViewer"
  member  = "serviceAccount:${google_service_account.memgraph_sa.email}"
}

resource "google_project_iam_member" "memgraph_monitoring" {
  project = var.project_id
  role    = "roles/monitoring.metricWriter"
  member  = "serviceAccount:${google_service_account.memgraph_sa.email}"
}

resource "google_project_iam_member" "memgraph_logging" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.memgraph_sa.email}"
}
