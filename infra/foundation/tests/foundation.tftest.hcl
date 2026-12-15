# Checks that run without any Google account: the Google provider is replaced by
# a mock that pretends to create everything. Run with: make infra-test

mock_provider "google" {}

variables {
  project_id      = "learn-test"
  billing_account = "000000-000000-000000"
}

run "the_budget_watches_this_project_and_alerts_the_guard" {
  command = plan

  assert {
    condition     = google_billing_budget.monthly.amount[0].specified_amount[0].units == "1"
    error_message = "The default budget should be 1"
  }
  assert {
    condition     = length(google_billing_budget.monthly.threshold_rules) == 3
    error_message = "The budget should alert at 50%, 90% and 100%"
  }
}

run "the_guard_can_never_cost_much_itself" {
  command = plan

  assert {
    condition     = google_cloudfunctions2_function.budget_guard.service_config[0].max_instance_count == 1
    error_message = "The budget guard must run at most one instance"
  }
  assert {
    condition     = google_cloudfunctions2_function.budget_guard.service_config[0].ingress_settings == "ALLOW_INTERNAL_ONLY"
    error_message = "Only Google's own services may call the budget guard"
  }
}

run "the_guard_may_only_manage_billing" {
  command = plan

  assert {
    condition     = google_project_iam_member.budget_guard_billing.role == "roles/billing.projectManager"
    error_message = "The guard's only permission should be to manage the project's billing link"
  }
}

run "a_large_budget_is_refused" {
  command = plan

  variables {
    monthly_budget = 50
  }

  expect_failures = [var.monthly_budget]
}
