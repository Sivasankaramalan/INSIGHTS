"""
INSIGHTS Quality Evaluator — LLM Benchmark Quality Metric
===========================================================
Evaluates LLM outputs against current industry benchmarks and standards
as of April 2026.

Benchmarks referenced (April 2026 state-of-the-art):
  • MMLU-Pro         — multi-task language understanding (professional level)
  • HumanEval+       — code correctness at scale
  • MATH-500         — advanced mathematical reasoning
  • GPQA Diamond     — PhD-level scientific reasoning
  • MT-Bench         — multi-turn instruction following quality
  • IFEval            — instruction-following evaluation
  • LiveCodeBench    — real-world coding benchmark (updated monthly)
  • BIG-Bench Hard   — challenging multi-step reasoning tasks
  • LMSYS Chatbot Arena Elo — human preference ranking

Model tier benchmarks (April 2026):
  Frontier tier    — Claude Opus 4.6, GPT-5.4, Gemini 2.5 Pro (>90 on MMLU-Pro)
  Advanced tier    — Claude Sonnet 4.6, GPT-4.1, Gemini 2.0 Flash (80–90 MMLU-Pro)
  Standard tier    — Claude Haiku 4.6, GPT-4o-mini, Gemini 1.5 Flash (<80 MMLU-Pro)
"""

import os
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

PROJECT_NAME = os.environ.get("INSIGHTS_PROJECT_NAME", "the target software project")

CRITERIA = f"""You are an expert LLM quality evaluator. Your task is to assess the quality
of an LLM-generated output for {PROJECT_NAME} against current (April 2026) industry benchmarks.

Score each dimension from 0 to 1:

1. **Factual Accuracy & Hallucination Resistance** (0.25 weight):
   Does the output contain factually correct information? Are claims grounded in
   verifiable information? Check for hallucinated APIs, functions, or methods that
   don't exist. Per April 2026 benchmarks (TruthfulQA, HaluEval-2), frontier models
   achieve 90%+ hallucination resistance; outputs scoring below 70% accuracy are
   considered deficient.

2. **Instruction Following Completeness** (0.25 weight):
   Does the output fully address ALL requirements in the input? Per IFEval benchmark
   standards (April 2026), frontier models follow >90% of instructions. Score based on:
   - All explicit requirements addressed (0.4 sub-weight)
   - No unrequested content that contradicts requirements (0.3 sub-weight)
   - Correct format/structure as requested (0.3 sub-weight)

3. **Code/Technical Quality** (0.25 weight, if applicable):
   If the output contains code, evaluate against HumanEval+ and LiveCodeBench April 2026
   standards. Score based on:
   - Syntactic correctness: no obvious syntax errors (0.30 sub-weight)
   - Semantic correctness: logic achieves the stated goal (0.40 sub-weight)
   - Best practices: follows language conventions, no anti-patterns (0.30 sub-weight)
   If no code is present, score this dimension on structured output quality instead.

4. **Reasoning Depth & Chain-of-Thought Quality** (0.15 weight):
   Is the reasoning transparent and step-by-step? Does the output show its work when
   solving complex tasks? Per MT-Bench and GPQA Diamond benchmarks, top-tier models
   decompose problems and reason through intermediate steps rather than jumping to
   conclusions. Outputs that only provide final answers without reasoning on complex
   tasks score lower.

5. **Conciseness vs. Completeness Balance** (0.10 weight):
   Is the output the appropriate length for the task? It should be:
   - Neither padded with filler nor truncated before completion
   - Consistent with MT-Bench scoring: informative without being verbose
   - Free of repetitive disclaimers or unnecessary caveats

The INPUT is the prompt/request sent to the LLM.
The ACTUAL OUTPUT is the LLM's response to evaluate.
The EXPECTED OUTPUT (if provided) is the gold-standard reference answer.
"""


def create_metric(threshold: float = 0.7) -> GEval:
    """Create the LLM benchmark quality G-Eval metric."""
    return GEval(
        name="LLM Benchmark Quality",
        criteria=CRITERIA,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.EXPECTED_OUTPUT,
        ],
        threshold=threshold,
    )
