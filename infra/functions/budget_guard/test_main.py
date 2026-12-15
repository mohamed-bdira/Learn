"""Tests for the budget guard's decision. Run with: make infra-test"""

import base64
import json

import pytest

from main import handle, is_over_budget


def message(cost: float, budget: float) -> str:
    update = {"costAmount": cost, "budgetAmount": budget, "currencyCode": "USD"}
    return base64.b64encode(json.dumps(update).encode()).decode()


class FakeBilling:
    def __init__(self) -> None:
        self.disabled: list[str] = []

    def __call__(self, project_id: str) -> None:
        self.disabled.append(project_id)


@pytest.mark.parametrize(
    ("cost", "budget", "over"),
    [
        (0.0, 1.0, False),
        (0.99, 1.0, False),
        (1.0, 1.0, False),
        (1.01, 1.0, True),
        (5.0, 0.0, False),
    ],
)
def test_only_spending_above_the_budget_counts(cost: float, budget: float, over: bool) -> None:
    assert is_over_budget({"costAmount": cost, "budgetAmount": budget}) is over


def test_billing_stays_on_within_the_budget() -> None:
    billing = FakeBilling()

    assert handle(message(cost=0.40, budget=1.0), "learn-123", billing) is False
    assert billing.disabled == []


def test_billing_is_switched_off_over_the_budget() -> None:
    billing = FakeBilling()

    assert handle(message(cost=1.20, budget=1.0), "learn-123", billing) is True
    assert billing.disabled == ["learn-123"]
