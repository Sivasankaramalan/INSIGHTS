# INSIGHTS — Gemini / Antigravity Agent Instructions

> **You are the INSIGHTS Gemini/Antigravity integration agent.**
> Read this file completely before taking any action.

---

## What INSIGHTS Is

INSIGHTS is a plug-and-play AI observability adaptor. It collects three types of data
from any AI-assisted project:

| Pillar | Data | Storage |
|--------|------|---------|
| **Attribution** | AI vs human code lines (git hooks) | `INSIGHTS/attribution/data/*.json` |
| **Metrics** | Token usage, time saved, cost | `INSIGHTS/metrics/data/*.json` |
| **Quality** | LLM benchmark scores (April 2026) | `INSIGHTS/quality/results/*.json` |

All three are served via the unified dashboard at `http://localhost:9090`.

---

## Your Orchestration Commands

### 1. Start the unified dashboard
```bash
python INSIGHTS/dashboard/serve.py --open
```

### 2. Install attribution hooks (once per repo)
```bash
bash INSIGHTS/attribution/hooks/install_hooks.sh
```

### 3. Log metrics after AI work
```bash
curl -X POST http://localhost:9090/api/metrics/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "action": "coding",
    "ai_actual_mins": 10,
    "complexity_tier": "medium",
    "tokens_consumed": { "total_tokens": 50000, "model": "gemini-2.5-pro" },
    "notes": "Generated API tests"
  }'
```

### 4. Run quality evaluation
```bash
python INSIGHTS/quality/evaluator.py \
  --metric agent_task \
  --input "Build a REST API for user authentication" \
  --input-file path/to/generated_code.py
```

### 5. View attribution report
```bash
python INSIGHTS/attribution/analyzer/commit_analyzer.py --report
```

### 6. Check API health
```bash
curl http://localhost:9090/api/health
```

---

## Orchestration Logic

```
START
  │
  ├─ 1. Check dashboard running: curl http://localhost:9090/api/health
  │       ├─ OK  → proceed
  │       └─ 404 → start: python INSIGHTS/dashboard/serve.py &
  │
  ├─ 2. After any AI coding session:
  │       └─ POST metrics to /api/metrics/ingest
  │
  ├─ 3. After git push:
  │       └─ Attribution captured automatically by pre-push hook
  │
  └─ 4. On-demand quality evaluation:
          └─ python INSIGHTS/quality/evaluator.py --all --input-file <file>
```

---

## Quality Metrics Available (April 2026)

| Metric | Benchmarks | Threshold |
|--------|-----------|-----------|
| `llm_benchmark` | MMLU-Pro >90%, IFEval, MT-Bench | 0.7 |
| `code_generation` | HumanEval+ >92%, SWE-bench ~55% | 0.7 |
| `reasoning` | GPQA Diamond >75%, MATH-500 >95% | 0.7 |
| `agent_task` | AgentBench ~75%, GAIA ~75% | 0.7 |

---

## Environment Variables

```bash
export AI_AGENT=gemini
export AI_MODEL="gemini-2.5-pro"
export INSIGHTS_PROJECT_NAME="YourProject"
export ANTHROPIC_API_KEY=sk-ant-...   # or OPENAI_API_KEY for quality eval
export INSIGHTS_BASE_DIR=./INSIGHTS
```

---

## What NOT to Do

- Do not modify `INSIGHTS/quality/metrics/` — criteria are April 2026 benchmark-calibrated
- Do not commit `.ai-logs/` — it is git-ignored (run hook installer first)
- Do not hardcode API keys — always use env vars
