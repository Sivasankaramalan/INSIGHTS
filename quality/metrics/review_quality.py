"""
Review Quality — G-Eval metric for @code-reviewer output.

Evaluates: finding accuracy (no false positives), severity classification,
actionable fix suggestions, and code example quality.
"""

from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

CRITERIA = """Evaluate the quality of a code review for automated test code.
Score each dimension from 0 to 1:

1. **Finding Accuracy** (0.30 weight): Are the identified issues real problems
   (not false positives)? Does the review flag actual anti-patterns, bugs, or
   convention violations? A review that reports non-issues or misreads correct
   code scores poorly. A review that misses obvious issues (like time.sleep()
   or hardcoded passwords) also scores poorly.

2. **Severity Classification** (0.25 weight): Are severities assigned correctly?
   - Critical: Security issues (hardcoded creds, injection), data corruption,
     test framework breakage
   - Major: Functional problems (wrong assertions, missing cleanup, flaky patterns)
   - Minor: Style issues (naming, formatting, minor refactoring)
   Inflating minor issues to Critical severity is a violation.

3. **Actionable Fixes** (0.25 weight): Does each finding include a specific fix
   suggestion? Are code examples provided for non-trivial fixes? Vague advice like
   "improve this" scores poorly. Specific rewrites like "replace time.sleep(2) with
   page.wait_for_selector('[role=dialog]', timeout=5000)" score well.

4. **Coverage Completeness** (0.20 weight): Does the review address the full file?
   Or does it only review the first few functions and ignore the rest? Are both
   positive observations (good patterns) and negative findings (issues) included?
   A balanced review is more valuable than a purely negative one.

The INPUT is the code being reviewed.
The ACTUAL OUTPUT is the code review findings produced by the agent.
The EXPECTED OUTPUT (if provided) contains known issues that should have been found.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the review quality G-Eval metric."""
    return GEval(
        name="Review Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.EXPECTED_OUTPUT,
        ],
        threshold=threshold,
    )
