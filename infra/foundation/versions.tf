terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "8.12.0" # exact: upgrades come as reviewed pull requests
    }
    archive = {
      source  = "hashicorp/archive"
      version = "2.8.1"
    }
  }

  # The state lives in the bucket made by infra/bootstrap. Its name is given at
  # `tofu init -backend-config=bucket=<name>` (make infra-init does it).
  backend "gcs" {
    prefix = "foundation"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region

  # The budget API needs a project to bill its API calls to, even though it
  # costs nothing; with your personal login, that must be said explicitly.
  user_project_override = true
  billing_project       = var.project_id

  # Every resource that supports labels gets these: easy to find, filter, and
  # see in the bill what belongs to this project.
  default_labels = {
    app        = "learn"
    managed_by = "opentofu"
  }
}
