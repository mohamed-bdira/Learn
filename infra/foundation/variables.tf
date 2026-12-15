variable "project_id" {
  description = "The Google Cloud project id, e.g. learn-123456"
  type        = string
}

variable "billing_account" {
  description = "The billing account id linked to the project, e.g. 012345-6789AB-CDEF01"
  type        = string
}

variable "region" {
  description = "Where resources live."
  type        = string
  default     = "us-central1"

  validation {
    condition     = contains(["us-central1", "us-east1", "us-west1"], var.region)
    error_message = "The region must be us-central1, us-east1 or us-west1: the free tier's regions."
  }
  
}

variable "monthly_budget" {
  description = "Monthly spending, in the billing account's currency, at which billing is switched off."
  type        = number
  default     = 1

  validation {
    condition     = var.monthly_budget > 0 && var.monthly_budget <= 10
    error_message = "monthly_budget must be more than 0 and at most 10: this project is meant to cost nothing."
  }
}
