"""
Story Quality — G-Eval metric for @user-story-creator output.

Evaluates: INVEST compliance, Gherkin scenario coverage, acceptance criteria
completeness, precondition clarity, and measurable expected outcomes.
"""

from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

CRITERIA = """Evaluate the quality of a user story for the InvenTree Parts module.
Score each dimension from 0 to 1:

1. **INVEST Compliance** (0.20 weight): Does the story follow INVEST principles?
   - Independent: can be developed without depending on other stories
   - Negotiable: describes the what, not the how
   - Valuable: clearly states business value
   - Estimable: small enough to estimate effort
   - Small: can be completed in one sprint
   - Testable: has verifiable acceptance criteria

2. **Acceptance Criteria Quality** (0.25 weight): Are there at least 3 acceptance
   criteria? Are they specific and measurable (not vague like "should work well")?
   Does each criterion have a clear pass/fail condition?

3. **Gherkin Scenario Coverage** (0.25 weight): Does the story include at least one
   positive (happy path) scenario AND at least one negative (error/edge case) scenario
   in Given-When-Then format? Do the scenarios cover the main acceptance criteria?

4. **Preconditions & Context** (0.15 weight): Are preconditions explicitly stated
   (e.g., "InvenTree is running", "admin user is authenticated")? Is the starting
   state clear enough for a tester to reproduce?

5. **Measurable Outcomes** (0.15 weight): Can each expected outcome be verified
   programmatically? Are there specific field values, status codes, or UI states
   that can be asserted?

The ACTUAL OUTPUT is the user story JSON produced by the agent.
The EXPECTED OUTPUT (if provided) describes the ideal story structure.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the story quality G-Eval metric."""
    return GEval(
        name="Story Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.EXPECTED_OUTPUT,
        ],
        threshold=threshold,
    )
