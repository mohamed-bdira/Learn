"""Exercise 8: wait longer after each failed attempt (exponential backoff).

Instructions: docs/learning/phase-2.md, step 2.2. You write the body of
retry_delay() in backend/app/documents/processing.py. Run with:
    make exercises
"""

import pytest

from app.documents.processing import RETRY_BASE_SECONDS, RETRY_MAX_SECONDS, retry_delay

pytestmark = pytest.mark.exercise


def test_the_first_wait_is_the_base_wait() -> None:
    assert retry_delay(1) == RETRY_BASE_SECONDS == 10


@pytest.mark.parametrize(("attempt", "seconds"), [(2, 20), (3, 40), (4, 80), (5, 160)])
def test_each_wait_is_twice_the_one_before(attempt: int, seconds: int) -> None:
    assert retry_delay(attempt) == seconds


@pytest.mark.parametrize("attempt", [6, 7, 10, 50])
def test_the_wait_never_goes_over_the_maximum(attempt: int) -> None:
    # Attempt 6 would be 320 seconds: more than the 300 allowed.
    assert retry_delay(attempt) == RETRY_MAX_SECONDS == 300
