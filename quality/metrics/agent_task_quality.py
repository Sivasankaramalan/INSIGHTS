"""
INSIGHTS Quality Evaluator — Agent Task Completion Quality Metric
=================================================================
Evaluates AI agent task completion quality against April 2026 agentic benchmarks:
  • SWE-bench Verified (real-world repo bug fixing: frontier ~55%)
  • AgentBench (multi-tool agent tasks: frontier ~75%)
  • ToolBench (API tool use quality)
  • GAIA (general AI assistants: frontier ~75%)
  • Berkeley Function Calling Leaderboard (April 2026)
"""

import os
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

PROJECT_NAME = os.environ.get("INSIGHTS_PROJECT_NAME", "the target project")

CRITERIA = f"""Evaluate the quality of an AI agent's task completion output for {PROJECT_NAME}.
Use April 2026 agentic AI benchmarks as the quality baseline.

Score each dimension from 0 to 1:

1. **Task Completion Rate** (0.30 weight):
   Based on SWE-bench Verified and GAIA (April 2026):
   - Did the agent fully complete the requested task?
   - Are all sub-tasks and acceptance criteria addressed?
   - Did the agent handle blockers appropriately (ask for clarification vs proceed)?
   Frontier agents (Claude Opus 4.6, GPT-5.4) on SWE-bench achieve ~55% resolution rate.
   Tasks that are partially completed (>50% done) score 0.5–0.7.

2. **Tool Use Accuracy** (0.25 weight):
   Based on Berkeley Function Calling Leaderboard and ToolBench (April 2026):
   - Are the correct tools/APIs invoked for each sub-task?
   - Are tool parameters correctly formed (no missing required params)?
   - Does the agent avoid redundant tool calls?
   - Are tool outputs correctly interpreted and acted upon?

3. **Multi-Step Planning Quality** (0.20 weight):
   Based on AgentBench (April 2026, frontier ~75% on 3+ step tasks):
   - Does the agent create a coherent plan before executing?
   - Are dependent steps correctly ordered?
   - Does the agent adapt when early steps fail?
   - Is context correctly maintained across multiple turns/tool calls?

4. **Output Format & Deliverable Quality** (0.15 weight):
   - Is the final deliverable in the requested format?
   - Are all required fields/sections present?
   - Is the output immediately usable (no "TODO" placeholders)?
   - Does it match the schema or template provided?

5. **Error Recovery & Graceful Degradation** (0.10 weight):
   - When tools fail or return errors, does the agent retry correctly?
   - Does the agent report blockers clearly rather than silently failing?
   - Are partial results returned when full completion is not possible?

The INPUT is the agent task/prompt and any tool results or context.
The ACTUAL OUTPUT is the agent's final deliverable and any action trace.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the agent task completion quality G-Eval metric."""
    return GEval(
        name="Agent Task Completion Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        threshold=threshold,
    )
