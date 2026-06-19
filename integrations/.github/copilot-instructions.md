---
applyTo: "**"
---
# INSIGHTS — GitHub Copilot Instructions

You are assisting with **INSIGHTS**, a standalone AI observability adaptor that tracks:
- **Attribution**: Which lines of code are AI-generated vs human-written (git hooks)
- **Metrics**: Token usage, time saved, cost efficiency across AI agent sessions
- **Quality**: LLM-as-a-judge evaluation via DeepEval G-Eval (April 2026 benchmarks)

## Project Structure

```
INSIGHTS/
├── attribution/   ← AI code attribution (git hooks + analyzer + dashboard)
├── metrics/       ← Usage metrics collector (server + dashboard + schema)
├── quality/       ← Quality evaluator (DeepEval G-Eval + 4 benchmark metrics)
├── dashboard/     ← Unified 3-tab dashboard (serve.py on port 9090)
├── integrations/  ← Adaptor configs for each AI agent
└── scripts/       ← setup.sh, serve_all.sh
```

## Key Commands

```bash
# Install git hooks (run once per project)
bash INSIGHTS/attribution/hooks/install_hooks.sh

# Start the unified dashboard
python INSIGHTS/dashboard/serve.py --open

# Run quality evaluation
python INSIGHTS/quality/evaluator.py --all --output "LLM output text here"

# Ingest metrics
curl -X POST http://localhost:9090/api/metrics/ingest -H "Content-Type: application/json" \
  -d '{"action":"coding","ai_actual_mins":5,"time_saved_mins":115}'
```

## API Endpoints (port 9090)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/metrics` | Aggregated usage metrics |
| GET | `/api/evals` | Latest quality evaluation |
| GET | `/api/attribution` | Attribution data (all commits) |
| GET | `/api/attribution/latest` | Most recent commit |
| POST | `/api/metrics/ingest` | Add new metrics entry |
| POST | `/api/attribution/ingest` | Add new attribution record |

## Environment Variables

```bash
INSIGHTS_BASE_DIR=./INSIGHTS          # root of INSIGHTS in your project
INSIGHTS_PROJECT_NAME=MyProject       # shown in quality eval criteria
INSIGHTS_AI_LOGS_DIR=.ai-logs         # where pre-commit logs go
INSIGHTS_REPO_ROOT=.                  # git repo root (auto-detected)
AI_AGENT=copilot                      # active AI agent name
AI_MODEL="Claude Sonnet 4.6"         # active AI model
EVAL_THRESHOLD=0.7                    # quality eval passing threshold
ANTHROPIC_API_KEY=sk-ant-...          # for LLM judge
METRICS_PORT=9090                     # dashboard port
```

## Copilot Domain in INSIGHTS

Copilot owns:
1. **GitHub Actions workflows** — update `integrations/workflows/ai-attribution.yml`
2. **Ingest API calls in CI** — POST to `/api/metrics/ingest` and `/api/attribution/ingest`
3. **Inline completions** — JSON payload examples for the ingest APIs

## What NOT to Generate

- Do not modify `attribution/analyzer/` internals — use the CLI
- Do not modify `quality/metrics/` criteria — they are benchmark-calibrated
- Do not hardcode secrets — always use `${{ secrets.* }}` in workflows
