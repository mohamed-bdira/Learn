output "budget_alert_topic" {
  description = "The Pub/Sub topic that receives every budget update."
  value       = google_pubsub_topic.budget_alerts.id
}

output "budget_guard_function" {
  description = "The function that switches billing off when the budget is spent."
  value       = google_cloudfunctions2_function.budget_guard.name
}
