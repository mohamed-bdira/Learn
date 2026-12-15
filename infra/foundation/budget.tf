# Cost protection, in two layers:
#
# 1. A budget that emails the billing account's admins (you) at 50%, 90% and
#    100% of monthly_budget.
# 2. A "budget guard": the budget also posts every update to a Pub/Sub topic. A
#    small function reads each update and, once spending passes the budget,
#    unlinks the billing account from the project. Everything in the project
#    stops, so spending stops too.
#
# Billing data reaches budgets with a delay of a few hours, so spending can pass
# the budget by a little before the guard acts. Small limits elsewhere (one
# instance at most) keep that "little" tiny.

data "google_project" "this" {}

resource "google_pubsub_topic" "budget_alerts" {
  name       = "budget-alerts"
  depends_on = [google_project_service.enabled]
}

resource "google_billing_budget" "monthly" {
  billing_account = var.billing_account
  display_name    = "learn monthly budget"

  budget_filter {
    projects = ["projects/${data.google_project.this.number}"]
  }

  amount {
    specified_amount {
      # No currency_code: the budget uses the billing account's own currency.
      units = tostring(var.monthly_budget)
    }
  }

  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.9
  }
  threshold_rules {
    threshold_percent = 1.0
  }

  all_updates_rule {
    pubsub_topic                     = google_pubsub_topic.budget_alerts.id
    disable_default_iam_recipients   = false # still email the billing admins
    enable_project_level_recipients  = false
    monitoring_notification_channels = []
  }

  depends_on = [google_project_service.enabled]
}
