"""
INSIGHTS Quality Evaluator — Reasoning Quality Metric
======================================================
Evaluates LLM reasoning quality against April 2026 benchmarks:
  • GPQA Diamond (PhD-level science: frontier >75%)
  • MATH-500 (advanced math: frontier >95%)
  • ARC-AGI-2 (abstract reasoning: frontier ~30%, human ~60%)
  • BIG-Bench Hard (multi-step reasoning: frontier >85%)
  • LogiQA 2.0 (logical reasoning)
"""

from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

CRITERIA = """Evaluate the quality of an LLM's reasoning process and output.
Use April 2026 reasoning benchmarks as the quality baseline.

Score each dimension from 0 to 1:

1. **Step-by-Step Decomposition** (0.30 weight):
   Based on BIG-Bench Hard and MATH-500 standards (April 2026):
   - Does the model break complex problems into logical sub-steps?
   - Are intermediate conclusions clearly stated before building on them?
   - Is the reasoning chain complete (no unexplained leaps)?
   Frontier models on MATH-500 show explicit LaTeX-style step derivation.
   Outputs that jump straight to answers on multi-step problems score below 0.5.

2. **Logical Validity** (0.30 weight):
   Based on LogiQA 2.0 and GPQA Diamond standards:
   - Are conclusions logically entailed by the premises?
   - Are there no logical fallacies (post hoc, false dilemma, circular reasoning)?
   - Does the model correctly identify when information is insufficient?
   - Are assumptions stated explicitly rather than hidden?

3. **Scientific/Domain Accuracy** (0.20 weight):
   Based on GPQA Diamond (PhD-level, April 2026, frontier >75%):
   - Are domain-specific facts correct?
   - Are quantitative estimates order-of-magnitude reasonable?
   - Does the model correctly apply relevant formulas or frameworks?
   - Are sources/evidence cited where appropriate?

4. **Uncertainty Calibration** (0.10 weight):
   Well-calibrated models (April 2026 standard):
   - Express appropriate confidence levels
   - Say "I don't know" rather than fabricating when information is unavailable
   - Distinguish between well-established facts and uncertain claims
   - Don't overstate confidence on GPQA Diamond-style questions

5. **Self-Consistency** (0.10 weight):
   - Does the model contradict itself across the response?
   - Are the same terms used consistently throughout?
   - Does the conclusion match the derivation steps?

The INPUT is the reasoning task or question.
The ACTUAL OUTPUT is the model's reasoning and answer.
The EXPECTED OUTPUT (if provided) is the correct answer or gold-standard reasoning chain.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the reasoning quality G-Eval metric."""
    return GEval(
        name="Reasoning Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.EXPECTED_OUTPUT,
        ],
        threshold=threshold,
    )
