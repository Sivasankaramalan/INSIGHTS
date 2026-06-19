"""
INSIGHTS Quality Evaluator — Code Generation Quality Metric
============================================================
Evaluates AI-generated code quality against April 2026 benchmarks:
  • HumanEval+ (pass@1 frontier: >90%)
  • LiveCodeBench April 2026 (competitive coding)
  • SWE-bench Verified (real-world software engineering: frontier >50%)
  • CRUXEval (code reasoning and execution understanding)
"""

import os
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

PROJECT_NAME = os.environ.get("INSIGHTS_PROJECT_NAME", "the target project")

CRITERIA = f"""Evaluate the quality of AI-generated code for {PROJECT_NAME}.
Use April 2026 coding benchmarks as the quality baseline.

Score each dimension from 0 to 1:

1. **Correctness & Executability** (0.30 weight):
   Based on HumanEval+ and LiveCodeBench (April 2026) standards.
   - Does the code solve the stated problem correctly? (0.50 sub-weight)
   - Is the code syntactically valid and immediately runnable? (0.30 sub-weight)
   - Are edge cases handled (empty input, None, boundary values)? (0.20 sub-weight)
   Frontier models (Claude Opus 4.6, GPT-5.4) achieve >92% pass@1 on HumanEval+.
   Code that fails basic test cases scores below 0.5.

2. **Software Engineering Best Practices** (0.25 weight):
   Based on SWE-bench Verified standards (April 2026):
   - Clean code: meaningful names, single responsibility, DRY principle
   - Proper error handling: exceptions are caught/raised appropriately
   - No hardcoded credentials, secrets, or environment-specific paths
   - Type hints/annotations present (for Python/TypeScript)
   - Docstrings/comments on complex logic

3. **Test Coverage Completeness** (0.20 weight):
   Based on CRUXEval and BigCodeBench standards:
   - Are test cases comprehensive (positive, negative, boundary)?
   - Does each test have meaningful assertions (not just "it ran")?
   - Are fixtures/mocks used correctly for isolation?
   - Test IDs and naming follow conventions

4. **Security & Anti-Pattern Detection** (0.15 weight):
   - No SQL injection vectors, XSS risks, or unsafe deserialization
   - No use of deprecated APIs flagged by April 2026 ecosystem standards
   - No time.sleep() or busy-waits — use proper async/await or event-driven patterns
   - No hardcoded credentials or API keys

5. **Performance & Scalability Awareness** (0.10 weight):
   - Avoids O(n²) patterns where O(n log n) or O(n) is achievable
   - Database queries are not made inside loops
   - Resource cleanup is explicit (context managers, finally blocks)

The ACTUAL OUTPUT is the code produced by the AI agent.
The INPUT is the coding task/prompt.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the code generation quality G-Eval metric."""
    return GEval(
        name="Code Generation Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        threshold=threshold,
    )
