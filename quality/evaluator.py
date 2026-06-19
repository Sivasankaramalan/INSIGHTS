"""
INSIGHTS Quality Evaluator — Main Runner
=========================================
Evaluates AI agent outputs using DeepEval G-Eval (LLM-as-a-judge)
against April 2026 industry benchmarks.

Usage:
    python INSIGHTS/quality/evaluator.py --all
    python INSIGHTS/quality/evaluator.py --metric llm_benchmark
    python INSIGHTS/quality/evaluator.py --metric code_generation --input-file my_code.py
    python INSIGHTS/quality/evaluator.py --all --dry-run
    python INSIGHTS/quality/evaluator.py --all --judge claude-sonnet-4-20250514

Metrics available (April 2026 benchmark baselines):
    llm_benchmark     — overall LLM quality (MMLU-Pro, IFEval, MT-Bench)
    code_generation   — coding quality (HumanEval+, SWE-bench, LiveCodeBench)
    reasoning         — reasoning quality (GPQA Diamond, MATH-500, BIG-Bench Hard)
    agent_task        — agent task completion (SWE-bench, AgentBench, GAIA)

Environment:
    ANTHROPIC_API_KEY / OPENAI_API_KEY  — LLM judge credentials
    EVAL_THRESHOLD                       — minimum passing score (default: 0.7)
    DEEPEVAL_LLM_MODEL                   — override judge model name
    INSIGHTS_PROJECT_NAME                — project name shown in criteria
    INSIGHTS_BASE_DIR                    — path to INSIGHTS root directory
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────────
EVAL_ROOT   = Path(__file__).parent
_INSIGHTS_BASE = Path(os.environ.get("INSIGHTS_BASE_DIR", str(EVAL_ROOT.parent)))
RESULTS_DIR = _INSIGHTS_BASE / "quality" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_THRESHOLD = float(os.environ.get("EVAL_THRESHOLD", "0.7"))

# Metric registry — maps CLI name → module.create_metric
METRIC_REGISTRY = {
    "llm_benchmark":  "metrics.llm_benchmark_quality",
    "code_generation": "metrics.code_generation_quality",
    "reasoning":      "metrics.reasoning_quality",
    "agent_task":     "metrics.agent_task_quality",
}


# ── Evaluation Runner ──────────────────────────────────────────────────────────

def run_evaluations(eval_cases: list, judge_model: str | None, dry_run: bool) -> list:
    if dry_run:
        print(f"\n[DRY RUN] Would evaluate {len(eval_cases)} items:")
        for ec in eval_cases:
            print(f"  - {ec['metric_name']}: {ec['input_id']}")
        return [
            {
                "metric_name": ec["metric_name"],
                "input_id": ec["input_id"],
                "score": 0.0, "passed": False,
                "threshold": DEFAULT_THRESHOLD,
                "reason": "[DRY RUN] No LLM judge was called.",
            }
            for ec in eval_cases
        ]

    try:
        from deepeval.test_case import LLMTestCase
    except ImportError:
        print("ERROR: deepeval is not installed. Run: pip install -r INSIGHTS/quality/requirements.txt")
        sys.exit(1)

    if judge_model:
        os.environ["DEEPEVAL_LLM_MODEL"] = judge_model

    results = []
    for i, ec in enumerate(eval_cases, 1):
        metric_name = ec["metric_name"]
        print(f"\n[{i}/{len(eval_cases)}] Evaluating {metric_name}: {ec['input_id']}...")

        module_name = METRIC_REGISTRY.get(metric_name)
        if not module_name:
            print(f"  WARNING: Unknown metric '{metric_name}', skipping.")
            continue

        import importlib
        sys.path.insert(0, str(EVAL_ROOT))
        try:
            mod = importlib.import_module(module_name)
            metric = mod.create_metric(threshold=DEFAULT_THRESHOLD)
        except Exception as e:
            print(f"  ERROR loading metric: {e}")
            continue

        tc_kwargs = {"actual_output": ec.get("actual_output", "")}
        tc_kwargs["input"] = ec.get("input") or ec.get("input_id", "N/A")
        if ec.get("expected_output"):
            tc_kwargs["expected_output"] = ec["expected_output"]

        test_case = LLMTestCase(**tc_kwargs)

        try:
            metric.measure(test_case)
            result = {
                "metric_name": metric_name,
                "input_id": ec["input_id"],
                "score": round(metric.score, 4),
                "passed": metric.score >= DEFAULT_THRESHOLD,
                "threshold": DEFAULT_THRESHOLD,
                "reason": metric.reason or "",
            }
            status = "PASS" if result["passed"] else "FAIL"
            color = "\033[92m" if result["passed"] else "\033[91m"
            print(f"  {color}{status}\033[0m — score: {result['score']:.2f}")
            if metric.reason:
                reason_preview = metric.reason[:200] + "..." if len(metric.reason) > 200 else metric.reason
                print(f"  Reason: {reason_preview}")
        except Exception as e:
            result = {
                "metric_name": metric_name,
                "input_id": ec["input_id"],
                "score": 0.0, "passed": False,
                "threshold": DEFAULT_THRESHOLD,
                "reason": f"Evaluation error: {e}",
            }
            print(f"  \033[91mERROR\033[0m — {e}")

        results.append(result)

    return results


# ── Report Builder ─────────────────────────────────────────────────────────────

def build_report(results: list, judge_model: str | None) -> dict:
    now = datetime.now(timezone.utc)
    total  = len(results)
    passed = sum(1 for r in results if r["passed"])
    avg_score = sum(r["score"] for r in results) / total if total else 0.0

    by_metric: dict[str, dict] = {}
    for r in results:
        m = r["metric_name"]
        if m not in by_metric:
            by_metric[m] = {"total_score": 0.0, "count": 0, "passed": 0}
        by_metric[m]["total_score"] += r["score"]
        by_metric[m]["count"] += 1
        if r["passed"]:
            by_metric[m]["passed"] += 1

    by_metric_avg = {
        m: {
            "avg_score": round(v["total_score"] / v["count"], 4),
            "passed": v["passed"],
            "total": v["count"],
        }
        for m, v in by_metric.items()
    }

    return {
        "eval_metadata": {
            "eval_date":        now.strftime("%Y-%m-%d"),
            "eval_time":        now.strftime("%H:%M:%S"),
            "judge_model":      judge_model or os.environ.get("DEEPEVAL_LLM_MODEL", "default"),
            "project":          os.environ.get("INSIGHTS_PROJECT_NAME", "INSIGHTS"),
            "deepeval_version": _get_deepeval_version(),
            "threshold":        DEFAULT_THRESHOLD,
            "benchmark_baseline": "April 2026 (MMLU-Pro, HumanEval+, GPQA Diamond, SWE-bench, GAIA)",
        },
        "evaluations": results,
        "summary": {
            "total_evaluations": total,
            "passed": passed,
            "failed": total - passed,
            "average_score": round(avg_score, 4),
            "by_metric": by_metric_avg,
        },
    }


def _get_deepeval_version() -> str:
    try:
        import deepeval
        return getattr(deepeval, "__version__", "unknown")
    except ImportError:
        return "not-installed"


def save_report(report: dict, dry_run: bool = False) -> Path:
    date_str = report["eval_metadata"]["eval_date"]
    suffix   = "_dryrun" if dry_run else ""
    filename = f"eval_results_{date_str}{suffix}.json"
    path = RESULTS_DIR / filename
    path.write_text(json.dumps(report, indent=2))
    return path


# ── CLI ────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="[INSIGHTS] Evaluate AI outputs with DeepEval G-Eval (April 2026 benchmarks)"
    )
    parser.add_argument("--all",            action="store_true",
                        help="Run all available metrics on provided inputs")
    parser.add_argument("--metric",         type=str,
                        choices=list(METRIC_REGISTRY.keys()),
                        help="Specific metric to run")
    parser.add_argument("--input",          type=str, default="",
                        help="Input text (prompt/task sent to the LLM)")
    parser.add_argument("--output",         type=str, default="",
                        help="Actual LLM output to evaluate")
    parser.add_argument("--expected",       type=str, default="",
                        help="Expected/gold-standard output (optional)")
    parser.add_argument("--input-file",     type=str, default=None,
                        help="File containing the actual output to evaluate")
    parser.add_argument("--input-id",       type=str, default="manual-eval",
                        help="Identifier for this evaluation item")
    parser.add_argument("--dry-run",        action="store_true")
    parser.add_argument("--judge",          type=str, default=None,
                        help="LLM judge model (e.g. claude-sonnet-4-20250514, gpt-4o)")
    args = parser.parse_args()

    if not args.all and not args.metric:
        parser.error("Specify --all or --metric <name>")

    # Read output from file if provided
    actual_output = args.output
    if args.input_file:
        try:
            actual_output = Path(args.input_file).read_text()
            if not args.input_id or args.input_id == "manual-eval":
                args.input_id = Path(args.input_file).name
        except Exception as e:
            print(f"ERROR reading input file: {e}")
            sys.exit(1)

    if not actual_output:
        print("ERROR: Provide --output <text> or --input-file <path>")
        sys.exit(1)

    print("=" * 60)
    print("INSIGHTS Quality Evaluator — DeepEval G-Eval")
    print("Benchmark baseline: April 2026")
    print("=" * 60)

    metrics_to_run = list(METRIC_REGISTRY.keys()) if args.all else [args.metric]

    eval_cases = [
        {
            "metric_name":   metric,
            "input_id":      args.input_id,
            "input":         args.input,
            "actual_output": actual_output,
            "expected_output": args.expected or None,
        }
        for metric in metrics_to_run
    ]

    print(f"\nEvaluating {len(eval_cases)} metric(s) (threshold: {DEFAULT_THRESHOLD})...")
    if args.judge:
        print(f"Judge model: {args.judge}")

    results = run_evaluations(eval_cases, args.judge, args.dry_run)
    report  = build_report(results, args.judge)
    path    = save_report(report, dry_run=args.dry_run)

    s = report["summary"]
    print("\n" + "=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)
    print(f"Total: {s['total_evaluations']} | Passed: {s['passed']} | "
          f"Failed: {s['failed']} | Avg Score: {s['average_score']:.2f}")

    if s.get("by_metric"):
        print("\nBy Metric:")
        for metric, data in s["by_metric"].items():
            status = "\033[92m●\033[0m" if data["avg_score"] >= DEFAULT_THRESHOLD else "\033[91m●\033[0m"
            print(f"  {status} {metric}: {data['avg_score']:.2f} ({data['passed']}/{data['total']})")

    print(f"\nReport saved: {path}")
    return 0 if s["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
