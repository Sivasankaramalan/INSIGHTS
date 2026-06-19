"""
Test Case Quality — G-Eval metric for @test-case-designer output.

Evaluates: acceptance criteria coverage, assertion count, type balance
(positive/negative/boundary), traceability to parent story, and fixture references.
"""

from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

CRITERIA = """Evaluate the quality of test cases designed for a user story.
Score each dimension from 0 to 1:

1. **Acceptance Criteria Coverage** (0.25 weight): Does each acceptance criterion
   in the parent story have at least one test case covering it? Are there gaps where
   an AC has no corresponding test?

2. **Type Balance** (0.20 weight): Is there a healthy mix of test types?
   - At least 1 positive (happy path) test case
   - At least 1 negative (error/validation) test case
   - At least 1 boundary/edge case test
   A test suite with only positive tests scores poorly.

3. **Assertion Quality** (0.20 weight): Does each test case have at least 3
   assertions? Do assertions verify:
   - HTTP status code (API tests)
   - Response body fields / UI element state
   - Business rule enforcement
   Assertions like "page loads" alone are insufficient.

4. **Traceability** (0.15 weight): Does each test case reference its parent story
   key (e.g., US-UI-001)? Do test IDs follow the convention (UI-P-XXX, API-P-XXX)?
   Can you trace from story → test case → expected automation file?

5. **Step Completeness** (0.20 weight): Are test steps detailed enough for automation?
   Do they include specific selectors or API endpoints? Are expected results concrete
   (not just "it works")?

The INPUT is the parent user story being tested.
The ACTUAL OUTPUT is the test case JSON produced by the agent.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the test case quality G-Eval metric."""
    return GEval(
        name="Test Case Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        threshold=threshold,
    )
