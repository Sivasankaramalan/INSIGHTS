# INSIGHTS — Integration Guide

## How to Plug INSIGHTS into Any AI Agent

INSIGHTS works by pointing its 3 components at your project. Here's how to integrate with each agent.

---

## GitHub Copilot

1. **Copy instructions** to your repo:
   ```bash
   cp INSIGHTS/integrations/github-copilot/copilot-instructions.md .github/copilot-instructions.md
   cp INSIGHTS/integrations/github-copilot/agents/insights-metrics.agent.md .github/agents/
   cp INSIGHTS/integrations/github-copilot/agents/insights-quality.agent.md .github/agents/
   ```

2. **Add CI workflow**:
   ```bash
   cp INSIGHTS/integrations/workflows/ai-attribution.yml .github/workflows/
   ```

3. **Org-wide attribution (recommended)**  
   Commit session and record JSON from the **host** repo: `.insights/ai-logs/` and `.insights/attribution/records/`. The pre-commit hook writes session logs; stage them for commit when appropriate:
   ```bash
   python INSIGHTS/attribution/agent/run.py stage
   ```
   See `INSIGHTS/attribution/ORG_WIDE.md` and the snippet `integrations/snippets/host-gitignore-legacy.txt` (ignore legacy `.ai-logs` only on the host repo).

4. **Optional: composite Action** (stage helper from CI)  
   ```yaml
   - uses: ./INSIGHTS/integrations/actions/insights-attribution-v2
     with:
       run_command: stage
   ```
   (Use a path that matches your checkout; default `insights_path: INSIGHTS`.)

5. **Optional secret** (for remote dashboard ingest):
   Go to `Settings → Secrets → Actions` → Add `INSIGHTS_DASHBOARD_URL`  
   On a machine running the unified server, you can also set `INSIGHTS_ATTRIBUTION_EXTRA` to merge host-committed records (e.g. `./.insights/attribution/records`) into `/api/attribution`.

---

## Claude Code

1. **Copy CLAUDE.md** to your project root:
   ```bash
   cp INSIGHTS/integrations/claude-code/CLAUDE.md ./CLAUDE.md
   ```
   Or append to existing `CLAUDE.md`:
   ```bash
   cat INSIGHTS/integrations/claude-code/CLAUDE.md >> ./CLAUDE.md
   ```

2. **Set env vars** in your shell:
   ```bash
   export AI_AGENT=claude-code
   export AI_MODEL="Claude Sonnet 4.6"
   ```

3. Claude Code will automatically POST metrics after sessions (see CLAUDE.md for the curl command).

---

## Cursor

1. **Copy rules file**:
   ```bash
   mkdir -p .cursor/rules
   cp INSIGHTS/integrations/cursor/rules/insights.mdc .cursor/rules/
   ```

2. **Set env vars**:
   ```bash
   export AI_AGENT=cursor
   ```

3. Cursor will read the `.mdc` file and follow INSIGHTS conventions.

---

## Gemini / Antigravity

1. **Reference AGENTS.md** in your project's `AGENTS.md`:
   ```bash
   cat INSIGHTS/integrations/gemini/AGENTS.md >> ./AGENTS.md
   ```

2. **Set env vars**:
   ```bash
   export AI_AGENT=gemini
   export AI_MODEL="gemini-2.5-pro"
   ```

---

## Any Other AI Agent

INSIGHTS uses standard HTTP + JSON. Any agent can integrate by:

### Logging metrics (POST):
```bash
curl -X POST http://localhost:9090/api/metrics/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "action": "coding",
    "ai_actual_mins": 10,
    "manual_estimate_mins": 120,
    "time_saved_mins": 110,
    "complexity_tier": "medium",
    "tokens_consumed": {
      "input_tokens": 20000,
      "output_tokens": 15000,
      "total_tokens": 35000,
      "model": "your-model-name"
    },
    "notes": "Brief description of what was done"
  }'
```

### Reading aggregated data (GET):
```bash
curl http://localhost:9090/api/metrics       # usage metrics
curl http://localhost:9090/api/evals         # quality scores
curl http://localhost:9090/api/attribution   # attribution summary
curl http://localhost:9090/api/health        # server status
```

---

## Template: Adding a New Agent

1. Create `INSIGHTS/integrations/<agent-name>/` directory
2. Add an instructions file matching the agent's convention:
   - Copilot: `copilot-instructions.md`
   - Claude Code: `CLAUDE.md`
   - Cursor: `rules/<name>.mdc`
   - Any: `AGENTS.md` or `README.md`
3. The instructions file should tell the agent to:
   - Set `AI_AGENT=<agent-name>` env var
   - POST to `/api/metrics/ingest` after sessions
   - Reference `INSIGHTS/attribution/hooks/install_hooks.sh`
4. Submit a PR with your new integration!
