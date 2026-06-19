"""
Requirement Quality — G-Eval metric for @requirement-analyst output.

Evaluates: gap analysis accuracy, testability scoring, severity classification,
and whether the verdict (COMPLETE vs NEEDS_REFINEMENT) is justified.
"""

from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

CRITERIA = """Evaluate the quality of a requirement analysis for a software user story.
Score each dimension from 0 to 1:

1. **Gap Identification Accuracy** (0.25 weight): Are the identified gaps real issues
   (not false positives)? Are critical gaps truly blocking for testability? Did the
   analysis miss any obvious gaps in the story's acceptance criteria?

2. **Testability Score Calibration** (0.25 weight): Does the numeric testability score
   (1-10) accurately reflect the story's actual testability? A story with vague criteria
   and no Gherkin should score ≤5. A story with clear criteria, data examples, and
   Gherkin scenarios should score ≥7.

3. **Severity Classification** (0.25 weight): Are gap severities appropriate?
   - CRITICAL: genuinely blocks test creation (missing acceptance criteria, ambiguous behavior)
   - MAJOR: significantly reduces test effectiveness (missing edge cases, unclear preconditions)
   - MINOR: nice-to-have improvements (wording, formatting)

4. **Verdict Justification** (0.25 weight): Is the overall verdict (COMPLETE or
   NEEDS_REFINEMENT) logically consistent with the gaps found? COMPLETE should only
   be given when no CRITICAL gaps exist and testability score ≥ 7.

The INPUT is the original user story being analyzed.
The ACTUAL OUTPUT is the requirement analysis produced by the agent.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the requirement quality G-Eval metric."""
    return GEval(
        name="Requirement Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        threshold=threshold,
    )
