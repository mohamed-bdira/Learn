"""Budget guard: switch billing off for the project once its budget is spent.

The budget (infra/foundation/budget.tf) posts an update to Pub/Sub a few times a
day. Each update says how much was spent and what the budget is. When spending
is over the budget, this function unlinks the billing account from the project:
every paid service in the project stops, so nothing more can be charged.

To switch billing back on: Google Cloud console > Billing > link the project.
"""

import base64
import json
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


def read_update(message_data: str) -> dict[str, Any]:
    """Decode a Pub/Sub message's data: base64 text holding JSON."""
    update: dict[str, Any] = json.loads(base64.b64decode(message_data))
    return update


def is_over_budget(update: dict[str, Any]) -> bool:
    """True when the cost so far is more than the budget.

    A budget update looks like:
        {"costAmount": 0.12, "budgetAmount": 1.0, "currencyCode": "USD", ...}
    """
    cost = float(update.get("costAmount", 0))
    budget = float(update.get("budgetAmount", 0))
    return budget > 0 and cost > budget


def handle(message_data: str, project_id: str, disable_billing: Any) -> bool:
    """Act on one budget update. Returns True if billing was switched off."""
    update = read_update(message_data)
    if not is_over_budget(update):
        logger.info(
            "Cost %s is within budget %s", update.get("costAmount"), update.get("budgetAmount")
        )
        return False
    logger.warning(
        "Cost %s is over budget %s: switching billing off",
        update.get("costAmount"),
        update.get("budgetAmount"),
    )
    disable_billing(project_id)
    return True


def disable_billing(project_id: str) -> None:  # pragma: no cover - calls Google Cloud
    from google.cloud import billing_v1

    client = billing_v1.CloudBillingClient()
    name = f"projects/{project_id}"
    if not client.get_project_billing_info(name=name).billing_enabled:
        logger.info("Billing is already off for %s", project_id)
        return
    client.update_project_billing_info(
        name=name,
        project_billing_info=billing_v1.ProjectBillingInfo(billing_account_name=""),
    )


try:  # pragma: no cover - only present when deployed
    import functions_framework

    @functions_framework.cloud_event
    def stop_billing(cloud_event: Any) -> None:
        handle(cloud_event.data["message"]["data"], os.environ["PROJECT_ID"], disable_billing)

except ImportError:  # tests run without the Functions Framework
    pass
