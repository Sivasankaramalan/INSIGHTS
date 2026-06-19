"""
Automation Quality — G-Eval metric for @test-automation-engineer output.

Evaluates: Page Object Model compliance, fixture usage, no time.sleep(),
no hardcoded credentials, proper cleanup, and assertion density.
"""

from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

CRITERIA = """Evaluate the quality of automated test code (pytest + requests or
pytest + Playwright) for the InvenTree Parts module.
Score each dimension from 0 to 1:

1. **Page Object Model Compliance** (0.20 weight): For UI tests — are ALL selectors
   defined in page object files (pages/*.py), not in the test file itself? For API
   tests — are base URLs and auth handled via fixtures, not inline? Raw selectors
   like `page.locator("[aria-label='...']")` in test files are a violation.

2. **Fixture Usage** (0.20 weight): Does the test use conftest.py fixtures for:
   - Authentication (authenticated_context / auth_headers)
   - Test data creation and cleanup
   - Browser/page setup
   Direct `requests.post()` for auth in a test function is a violation.

3. **Anti-Pattern Detection** (0.20 weight): Check for these violations:
   - `time.sleep()` — must use `page.wait_for_selector()` or pytest fixtures
   - Hardcoded URLs — must use env vars (INVENTREE_URL)
   - Hardcoded credentials — must use env vars (INVENTREE_USER, INVENTREE_PASS)
   - Missing cleanup — test data must be cleaned up (deactivate then delete for parts)

4. **Assertion Density** (0.20 weight): Does each test function have at least 3
   assertions? Do assertions cover:
   - Status code / response code
   - Specific field values in response / UI element text
   - Business rule enforcement (e.g., deactivated part cannot be deleted)

5. **Idempotency & Isolation** (0.20 weight): Can the test run multiple times without
   side effects? Does it clean up after itself? Does it use unique test data names
   (e.g., prefixed with test ID) to avoid collisions with other tests?

The ACTUAL OUTPUT is the Python test file content produced by the agent.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the automation quality G-Eval metric."""
    return GEval(
        name="Automation Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        threshold=threshold,
    )
