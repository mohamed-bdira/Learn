# 7. OpenTofu for Google Cloud, with remote state and a budget that switches billing off

Date: 2026-12-15
Status: Accepted

## Context

The product will run on Google Cloud (Cloud Run, Secret Manager, Cloud Storage). Google requires a billing account with a card on any project that uses these, even when usage stays inside the free tier. The project must cost nothing, and a mistake (a loop, a leaked endpoint, a forgotten resource) must not be able to run up a bill. Infrastructure built by clicking in the console can't be reviewed, repeated or rebuilt.

## Decision

- All Google Cloud resources are described in the Terraform language in `infra/` and applied with **OpenTofu**, the open-source fork run by the Linux Foundation. We chose it over Terraform because it is fully open source and, after HashiCorp's build systems and HCP Terraform were breached in December 2026 (HCSEC-2026-64), we prefer a tool built and distributed outside HashiCorp. The files stay compatible with Terraform.
- Providers are pinned to exact versions, with their hashes in the committed lock files; upgrades arrive as Dependabot pull requests. The Google provider is still built by HashiCorp and Google for both tools, so pinning is what limits that remaining supply-chain risk.
- Changes go through pull requests; `tofu plan` shows them before `tofu apply` makes them.
- OpenTofu's state lives in a Cloud Storage bucket (versioned, public access blocked), created once by the small `infra/bootstrap` configuration, which keeps its own state locally.
- `infra/foundation` holds the base every environment needs: enabled APIs and cost protection.
- Cost protection has three layers:
  1. Google's free trial while it lasts: no charges are possible until the account is upgraded by hand.
  2. A monthly budget (default 1, in the billing account's currency, at most 10) that emails the billing admins at 50%, 90% and 100%.
  3. A budget guard: the budget posts every update to Pub/Sub; a Cloud Run function unlinks the billing account from the project once cost passes the budget. Its service account may only manage the project's billing link; it runs at most one instance and accepts only internal traffic.
- Resources live in `us-central1`, `us-east1` or `us-west1`, where Cloud Storage's free tier applies; a validation rule refuses other regions.
- Every resource carries the labels `app=learn` and `managed_by=opentofu`.
- CI runs `tofu fmt`, `validate` and `test` (with a mocked Google provider) on every pull request. Applying stays a manual step for now; CI will apply with keyless credentials in Phase 4.

## Consequences

- The whole setup can be reviewed, recreated in a new project, or destroyed, with a few commands.
- Billing data reaches budgets hours late, so spending can pass the budget slightly before the guard acts. Small limits on every service (maximum instances) keep that overrun to cents.
- When the guard acts, every paid service in the project stops, and data in some services can be deleted if billing stays off for long. This is acceptable for a learning project; re-linking billing restores service.
- The bootstrap's local state file is on one machine. Losing it only matters for changing the state bucket itself, which can be imported back.
- OpenTofu needs `gcloud` login on the machine that applies it.
- Most job listings say Terraform; the skills and files carry over unchanged.
