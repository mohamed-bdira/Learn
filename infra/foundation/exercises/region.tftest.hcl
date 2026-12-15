# Exercise 6: only regions in the free tier are allowed.
# Run with: make exercises

mock_provider "google" {}

variables {
  project_id      = "learn-test"
  billing_account = "000000-000000-000000"
}

run "us_central1_is_allowed" {
  command = plan
  variables {
    region = "us-central1"
  }
}

run "us_east1_is_allowed" {
  command = plan
  variables {
    region = "us-east1"
  }
}

run "us_west1_is_allowed" {
  command = plan
  variables {
    region = "us-west1"
  }
}

run "europe_west1_is_refused" {
  command = plan
  variables {
    region = "europe-west1"
  }
  expect_failures = [var.region]
}

run "a_typo_is_refused" {
  command = plan
  variables {
    region = "us-centrall1"
  }
  expect_failures = [var.region]
}
