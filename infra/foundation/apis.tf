# Google Cloud services start switched off in a new project. Switching one on
# costs nothing: only using it can.

locals {
  services = [
    "billingbudgets.googleapis.com",   # budgets and their alerts
    "cloudbilling.googleapis.com",     # lets the budget guard switch billing off
    "pubsub.googleapis.com",           # carries budget alerts to the guard
    "cloudfunctions.googleapis.com",   # runs the guard
    "run.googleapis.com",              # where functions (and later our app) run
    "cloudbuild.googleapis.com",       # builds the function's code
    "artifactregistry.googleapis.com", # stores what Cloud Build built
    "eventarc.googleapis.com",         # delivers Pub/Sub messages to the function
    "storage.googleapis.com",          # holds the function's source code
    "iam.googleapis.com",              # service accounts and permissions
  ]
}

resource "google_project_service" "enabled" {
  for_each = toset(local.services)

  service            = each.value
  disable_on_destroy = false # switching a service off can delete its data: never do it by accident
}
