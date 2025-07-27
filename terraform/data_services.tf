# Data Services Configuration
# Pub/Sub, Firestore, BigQuery, and Cloud Storage

# Cloud Storage for data lake and static assets
resource "google_storage_bucket" "citypulse_data_lake" {
  name          = "${var.project_id}-citypulse-data-${var.environment}"
  location      = var.region
  force_destroy = true

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.apis]
}

# Bucket for frontend static assets
resource "google_storage_bucket" "citypulse_frontend" {
  name          = "${var.project_id}-citypulse-frontend-${var.environment}"
  location      = var.region
  force_destroy = true

  website {
    main_page_suffix = "index.html"
    not_found_page   = "404.html"
  }

  cors {
    origin          = ["*"]
    method          = ["GET", "HEAD", "PUT", "POST", "DELETE"]
    response_header = ["*"]
    max_age_seconds = 3600
  }
}

# Make frontend bucket publicly readable
resource "google_storage_bucket_iam_member" "frontend_public" {
  bucket = google_storage_bucket.citypulse_frontend.name
  role   = "roles/storage.objectViewer"
  member = "allUsers"
}

# Pub/Sub Topics for real-time data streaming
resource "google_pubsub_topic" "city_incidents" {
  name = "city-incidents-${var.environment}"

  message_retention_duration = "604800s" # 7 days

  depends_on = [google_project_service.apis]
}

resource "google_pubsub_topic" "incidents_embed" {
  name = "incidents-embed-${var.environment}"

  message_retention_duration = "604800s" # 7 days
}

resource "google_pubsub_topic" "websocket_updates" {
  name = "websocket-updates-${var.environment}"

  message_retention_duration = "86400s" # 1 day
}

# Pub/Sub Subscriptions
resource "google_pubsub_subscription" "city_incidents_sub" {
  name  = "city-incidents-sub-${var.environment}"
  topic = google_pubsub_topic.city_incidents.name

  ack_deadline_seconds = 60

  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }

  dead_letter_policy {
    dead_letter_topic     = google_pubsub_topic.dead_letter.id
    max_delivery_attempts = 5
  }
}

resource "google_pubsub_subscription" "incidents_embed_sub" {
  name  = "incidents-embed-sub-${var.environment}"
  topic = google_pubsub_topic.incidents_embed.name

  ack_deadline_seconds = 120

  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }
}

resource "google_pubsub_subscription" "websocket_updates_sub" {
  name  = "websocket-updates-sub-${var.environment}"
  topic = google_pubsub_topic.websocket_updates.name

  ack_deadline_seconds = 30
}

# Additional subscription for WebSocket service to listen to incidents
resource "google_pubsub_subscription" "incidents_websocket_sub" {
  name  = "incidents-websocket-${var.environment}"
  topic = google_pubsub_topic.city_incidents.name

  ack_deadline_seconds = 30

  retry_policy {
    minimum_backoff = "5s"
    maximum_backoff = "300s"
  }
}

# Dead letter topic
resource "google_pubsub_topic" "dead_letter" {
  name = "dead-letter-${var.environment}"
}

# Firestore Database
resource "google_firestore_database" "citypulse_db" {
  project     = var.project_id
  name        = "(default)"
  location_id = var.region
  type        = "FIRESTORE_NATIVE"

  depends_on = [google_project_service.apis]
}

# BigQuery Dataset for analytics
resource "google_bigquery_dataset" "citypulse" {
  dataset_id  = "citypulse_${var.environment}"
  description = "City Pulse incident analytics dataset"
  location    = var.region

  delete_contents_on_destroy = true

  depends_on = [google_project_service.apis]
}

# BigQuery Table for incidents
resource "google_bigquery_table" "incidents" {
  dataset_id = google_bigquery_dataset.citypulse.dataset_id
  table_id   = "incidents"

  deletion_protection = false

  time_partitioning {
    type  = "DAY"
    field = "timestamp"
  }

  clustering = ["event_type", "severity_level", "area_category"]

  schema = jsonencode([
    {
      name = "id"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "event_type"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "sub_category"
      type = "STRING"
      mode = "NULLABLE"
    },
    {
      name = "description"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "keywords"
      type = "STRING"
      mode = "REPEATED"
    },
    {
      name = "language"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "coordinates"
      type = "FLOAT"
      mode = "REPEATED"
    },
    {
      name = "location_name"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "area_category"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "ward_number"
      type = "INTEGER"
      mode = "REQUIRED"
    },
    {
      name = "pincode"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "timestamp"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    },
    {
      name = "estimated_duration"
      type = "INTEGER"
      mode = "REQUIRED"
    },
    {
      name = "actual_duration"
      type = "INTEGER"
      mode = "NULLABLE"
    },
    {
      name = "peak_hours"
      type = "BOOLEAN"
      mode = "REQUIRED"
    },
    {
      name = "severity_level"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "priority_score"
      type = "FLOAT"
      mode = "REQUIRED"
    },
    {
      name = "impact_radius"
      type = "INTEGER"
      mode = "REQUIRED"
    },
    {
      name = "source"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "verified"
      type = "FLOAT"
      mode = "REQUIRED"
    },
    {
      name = "reporter_id"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "verification_count"
      type = "INTEGER"
      mode = "REQUIRED"
    },
    {
      name = "media_type"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "media_url"
      type = "STRING"
      mode = "NULLABLE"
    },
    {
      name = "event_status"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "assigned_department"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "resolution_notes"
      type = "STRING"
      mode = "NULLABLE"
    },
    {
      name = "weather_condition"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "traffic_density"
      type = "STRING"
      mode = "REQUIRED"
    }
  ])
}
