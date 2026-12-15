# Bootstrap: the bucket that stores OpenTofu's state for everything else.
#
# OpenTofu remembers what it created in a "state" file. Kept on one laptop,
# that file gets lost or out of date; kept in a cloud bucket, everyone (and CI)
# shares the same one. But the bucket must exist before OpenTofu can use it, so
# this small configuration creates it, keeping its own state locally, once.
#
# The file format is the Terraform language (HCL): OpenTofu and Terraform read it
# the same way, which is why the block below is still called "terraform".
#
# Run it once: make infra-bootstrap (see docs/learning/phase-1.md, step 1.6).

terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "8.12.0" # exact: upgrades come as reviewed pull requests
    }
  }
}

variable "project_id" {
  description = "The Google Cloud project id, e.g. learn-123456"
  type        = string
}

variable "region" {
  description = "Where the bucket lives. US regions keep Cloud Storage in the free tier."
  type        = string
  default     = "us-central1"
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_project_service" "storage" {
  service            = "storage.googleapis.com"
  disable_on_destroy = false
}

resource "google_storage_bucket" "state" {
  name     = "${var.project_id}-tfstate" # bucket names are global: the project id makes it unique
  location = var.region

  uniform_bucket_level_access = true       # permissions on the bucket only, not per file
  public_access_prevention    = "enforced" # state can contain secrets: never public

  # Keep old versions of the state, so a bad change can be rolled back...
  versioning {
    enabled = true
  }
  # ...but only the last 10, to stay far inside the free 5 GB.
  lifecycle_rule {
    condition {
      num_newer_versions = 10
      with_state         = "ARCHIVED"
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.storage]
}

output "state_bucket" {
  description = "Give this to `make infra-init`."
  value       = google_storage_bucket.state.name
}
