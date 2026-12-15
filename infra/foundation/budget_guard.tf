# The budget guard function: code in infra/functions/budget_guard/.

# Its own identity, allowed to do one thing: change this project's billing link.
resource "google_service_account" "budget_guard" {
  account_id   = "budget-guard"
  display_name = "Budget guard: switches billing off when the budget is spent"
  depends_on   = [google_project_service.enabled]
}

resource "google_project_iam_member" "budget_guard_billing" {
  project = var.project_id
  role    = "roles/billing.projectManager"
  member  = "serviceAccount:${google_service_account.budget_guard.email}"
}

# Cloud Build turns the code into a container under its own identity, with just
# the rights a build needs (read the source, write the image, write logs).
resource "google_service_account" "builder" {
  account_id   = "function-builder"
  display_name = "Builds Cloud Run functions"
  depends_on   = [google_project_service.enabled]
}

resource "google_project_iam_member" "builder" {
  for_each = toset([
    "roles/logging.logWriter",
    "roles/artifactregistry.writer",
    "roles/storage.objectViewer",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.builder.email}"
}

# Cloud Build packages and builds the function's code from a zip in a bucket.
data "archive_file" "budget_guard" {
  type        = "zip"
  source_dir  = "${path.module}/../functions/budget_guard"
  output_path = "${path.module}/.build/budget_guard.zip"
  excludes    = ["test_main.py", "__pycache__", ".pytest_cache"]
}

resource "google_storage_bucket" "function_source" {
  name                        = "${var.project_id}-function-source"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true # only rebuildable zips live here

  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.enabled]
}

resource "google_storage_bucket_object" "budget_guard" {
  # The file's hash in its name: a code change uploads a new object, which
  # makes Terraform redeploy the function.
  name   = "budget_guard-${data.archive_file.budget_guard.output_md5}.zip"
  bucket = google_storage_bucket.function_source.name
  source = data.archive_file.budget_guard.output_path
}

resource "google_cloudfunctions2_function" "budget_guard" {
  name     = "budget-guard"
  location = var.region

  build_config {
    runtime         = "python312"
    entry_point     = "stop_billing"
    service_account = google_service_account.builder.id
    source {
      storage_source {
        bucket = google_storage_bucket.function_source.name
        object = google_storage_bucket_object.budget_guard.name
      }
    }
  }

  service_config {
    max_instance_count    = 1 # one copy at most: it can never run up costs itself
    available_memory      = "256M"
    timeout_seconds       = 60
    service_account_email = google_service_account.budget_guard.email
    ingress_settings      = "ALLOW_INTERNAL_ONLY" # only Google's own services can call it
    environment_variables = {
      PROJECT_ID = var.project_id
    }
  }

  event_trigger {
    trigger_region        = var.region
    event_type            = "google.cloud.pubsub.topic.v1.messagePublished"
    pubsub_topic          = google_pubsub_topic.budget_alerts.id
    retry_policy          = "RETRY_POLICY_RETRY" # if switching billing off fails, try again
    service_account_email = google_service_account.budget_guard.email
  }

  depends_on = [google_project_iam_member.builder]
}

# The trigger delivers messages as the guard's service account, which must be
# allowed to call the function's underlying Cloud Run service.
resource "google_cloud_run_v2_service_iam_member" "budget_guard_invoker" {
  name     = google_cloudfunctions2_function.budget_guard.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.budget_guard.email}"
}
