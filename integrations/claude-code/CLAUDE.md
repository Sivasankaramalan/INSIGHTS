# INSIGHTS — Claude Code Instructions

> **Read this file before taking any action in a project using INSIGHTS.**

## What INSIGHTS Does

INSIGHTS is a standalone AI observability adaptor. It plugs into your git workflow and provides three dashboards:

| Pillar | What It Tracks | Port |
|--------|---------------|------|
| Attribution | AI vs human code lines per commit | 9090/attribution |
| Metrics | Token usage, time saved, cost | 9090/metrics |
| Quality | LLM output quality (DeepEval, April 2026) | 9090/quality |

## Your Role as Claude Code

You are a primary contributor to projects using INSIGHTS. Your responsibilities:

### 1. Auto-Log After Every Session
After completing a coding task, emit a metrics handoff by POSTing to the ingest API:
```bash
curl -X POST http://localhost:9090/api/metrics/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "action": "coding",
    "ai_actual_mins": <wall-clock-minutes>,
    "complexity_tier": "<trivial|small|medium|large|xlarge>",
    "tokens_consumed": { "total_tokens": <n>, "model": "Claude Sonnet 4.6" },
    "notes": "<brief description of what was done>"
  }'
```

### 2. Attribution is Automatic
The pre-commit and pre-push hooks handle attribution automatically.
Install once: `bash INSIGHTS/attribution/hooks/install_hooks.sh`
Set your agent name: `export AI_AGENT=claude-code`

### 3. Quality Evaluation
Run quality checks on your outputs with:
```bash
python INSIGHTS/quality/evaluator.py \
  --metric code_generation \
  --input-file <generated-file.py>
```

## Key Paths

```
INSIGHTS/
├── attribution/hooks/     ← install_hooks.sh (run once)
├── metrics/data/          ← ai_usage_metrics_*.json
├── quality/results/       ← eval_results_*.json
├── dashboard/serve.py     ← python dashboard/serve.py --open
```

## Environment Variables to Set

```bash
export AI_AGENT=claude-code
export AI_MODEL="Claude Sonnet 4.6"
export INSIGHTS_PROJECT_NAME="YourProject"
export ANTHROPIC_API_KEY=sk-ant-...   # for quality evaluation
```

## Commands Reference

```bash
# Start unified dashboard
python INSIGHTS/dashboard/serve.py --open

# View attribution report
python INSIGHTS/attribution/analyzer/commit_analyzer.py --report

# Run all quality metrics
python INSIGHTS/quality/evaluator.py --all --output "your LLM output"

# Check health
curl http://localhost:9090/api/health
```

## What NOT to Do

- Do not modify `INSIGHTS/quality/metrics/*.py` criteria — they are benchmark-calibrated for April 2026
- Do not commit `.ai-logs/` — it is in .gitignore
- Do not hardcode credentials — use env vars
