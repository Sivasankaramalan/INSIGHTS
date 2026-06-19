# INSIGHTS telemetry pilot — GitHub Copilot (now) + Cursor (planned)

This document captures the **plan** for getting **usage** and **quality** data into the dashboards with minimal magic, and scopes the **Copilot pilot** vs **future Cursor** work.

---

## Beginner explainer: why usage is not “automatic” after the test designer

- **The test designer agent** only has instructions to **update test-case JSON files** in your repo and to **print text** (a “handoff” for a human or another agent).  
- It does **not** have a secret wire to your laptop that says “always call port 9090” unless we **add** that to the agent file, or you **manually** run a second step (metrics agent or `curl`).  
- So: **one agent run = test files updated. Usage = only if a second action sends data to the server.** That second action is the part that feels like it *should* be automatic—but today it is **a separate step**.

The sequence diagrams below show this in pictures.

### Diagram A — What you might *wish* (not how it works today)

```mermaid
sequenceDiagram
  autonumber
  actor You
  participant Copilot as Copilot (Test Designer)
  participant Dash as Usage Metrics tab

  You->>Copilot: Please design test cases
  Note over You,Dash: There is no built-in automatic arrow from here...
  Note over Dash: ...to the dashboard. Copilot does not know your INSIGHTS server IP/port unless a tool runs curl.
```

**Takeaway:** There is no invisible link from “I used an agent” → “a row appears in Usage” until something **POSTs** to the INSIGHTS API (or you add automation later, e.g. hooks/MCP).

### Diagram B — What *actually* happens with **only** the test-designer run

```mermaid
sequenceDiagram
  autonumber
  actor You
  participant Agent as test-case-designer agent
  participant Repo as Test JSON files in repo
  participant Usage as metrics/data/ (Usage dashboard)

  You->>Agent: Run @test-case-designer
  Agent->>Repo: Writes/updates e.g. api-test-cases.json
  Note over Agent: May print "Metrics handoff" text in chat
  Note over Usage: Stays empty — nothing wrote to the server
```

**Takeaway:** The **Test Designer** only touches **git-tracked test files**. It does **not** open a network call to your INSIGHTS app by default.

### Diagram C — How to get a **Usage** row (second step, on purpose)

```mermaid
sequenceDiagram
  autonumber
  actor You
  participant TDesigner as test-case-designer
  participant Files as Test JSON in repo
  participant Metrics as ai-metrics-collector (or you run curl)
  participant Server as INSIGHTS server :9090
  participant Data as metrics/data/ai_usage_metrics_*.json

  You->>TDesigner: Step 1 — design tests
  TDesigner->>Files: Save test cases

  You->>Metrics: Step 2 — "log this session" (or paste handoff, or run curl)
  Metrics->>Server: POST /api/metrics/ingest (JSON body)
  Server->>Data: Append entry to today’s file
  Server-->>You: 200 OK
  Note over Data,You: Open Metrics tab — you should see a new row
```

**Takeaway:** **Two intentional steps** today: (1) design tests, (2) **ingest** metrics. Step 2 can be the **metrics agent**, a **`curl`**, or (future) automation from the plan.

### Diagram D — For comparison: **Code attribution** (this one *is* git-based)

```mermaid
sequenceDiagram
  autonumber
  actor You
  participant Git as git commit + push
  participant Hook as pre-push hook
  participant Analyzer as commit_analyzer
  participant Attr as attribution JSON

  You->>Git: Commit + push
  Git->>Hook: Runs (if installed)
  Hook->>Analyzer: --pre-push
  Analyzer->>Attr: Writes attribution_*.json
  Note over Attr,You: This is a different feature from Usage metrics. No POST needed for the file write.
```

**Takeaway:** **Attribution** can “feel automatic” *after* you install hooks and push, because **git** triggers the script. **Usage** has no git hook in the default product—you must **ingest** (or add automation on purpose).

---

## How INSIGHTS pillars get data (reminder)

| Pillar | Git? | How data appears |
|--------|------|------------------|
| **Attribution** | Yes (hooks/CI) | Staged diffs + `commit_analyzer` → JSON in `attribution/data` / `.insights/...` |
| **Usage metrics** | No | `POST /api/metrics/ingest` or `metrics/data/ai_usage_metrics_*.json` |
| **Quality** | No | Evaluator runs + `quality/results/eval_results_*.json` |

None of the above is auto-bound to “every Copilot or Cursor message” without an explicit **ingest** or **agent step**.

---

## Part A — GitHub Copilot pilot (current focus)

### A.1 Goals

- Every **meaningful agent session** in the pilot (e.g. test design, metrics collection) should end with **usage visible** on the unified dashboard (`/api/metrics` / Metrics tab), without relying on git.
- Prefer **one clear handoff path** so maintainers know what to run and what to expect.

### A.2 How Copilot agents work here

- Agent definitions live under `integrations/.github/agents/*.agent.md` (and may be mirrored from `integrations/github-copilot/agents/` for copy instructions).
- Agents declare **handoffs** and **Tools**; another agent (or the user) must complete the chain.
- **INSIGHTS** already defines:
  - `insights-metrics.agent.md` — knows `curl` to `http://localhost:9090/api/metrics/ingest` and the metrics schema.
  - `test-case-designer.agent.md` — ends with a **“Metrics Handoff”** block that *describes* a payload for `@ai-metrics-collector` (naming may match `ai-metrics-collector` in your repo—align names in a follow-up).

### A.3 Does running `test-case-designer` alone show usage?

**Not by default.** The test designer’s instructions say to *emit* a payload **for** the metrics collector; they do **not** (today) require the model to `curl` the local server or append to `ai_usage_metrics_*.json` itself.

**To get usage on the pilot, you need one of:**

1. **Two-step (explicit handoff)**  
   After the test-designer run, invoke **`@ai-metrics-collector`** (or `insights-metrics` agent, per your filename) and paste the handoff block, **or** ask it to `POST` using the template in `integrations/.github/agents/insights-metrics.agent.md`.  
   **Requires:** `python INSIGHTS/dashboard/serve.py` (or your host) running on the port in the `curl` (default `9090`).

2. **One-step (recommended product fix for pilot)**  
   Update `test-case-designer.agent.md` to add a final step: *“If the user has the INSIGHTS server running, run the Quick Ingest `curl` from `insights-metrics.agent.md` with the fields from Metrics Handoff (or hand off in one message to the metrics agent).”*  
   That makes “run test designer → see a row in metrics” reliable in the pilot.

3. **CI / optional**  
   A workflow that posts a summary after agent runs (heavier; optional for later).

### A.4 Copilot pilot checklist

- [ ] **Server:** Local dashboard up: `INSIGHTS_BASE_DIR` if needed, `INSIGHTS_PORT=9090` (or your port), same URL as in the agent `curl`.
- [ ] **After test-case-designer:** Run **metrics agent** or **curl** so `metrics/data/ai_usage_metrics_<date>.json` is created/updated.
- [ ] **Align agent names** in handoff text (`@ai-metrics-collector` vs file `insights-metrics.agent.md` / `ai-metrics-collector.agent.md`) so users don’t chase the wrong @mention.
- [ ] **Document** in `integrations/README.md` (Copilot section): “Agent chain: test-case-designer → insights-metrics (ingest).”
- [ ] **Quality (pilot):** If you need quality scores, run `insights-quality` / evaluator as a **separate** step; it is not implied by usage ingest.

### A.5 Out of scope for Copilot-only

- **Per-token truth** from GitHub’s backend into your laptop without an official API to your process—agents still **estimate** or you **paste** token info if the UI provides it.
- **Automatic** ingest on every Copilot chat line—would need GitHub/Copilot product hooks or a service; track as “future platform.”

---

## Part B — Cursor (planned; not the Copilot pilot)

These options were agreed as the **best** directions; implement when you pivot to Cursor or in parallel for power users.

| Priority | Approach | Role |
|----------|-----------|------|
| B.1 | **MCP server** with a tool, e.g. `log_insights_session`, that `POST`s to `localhost:9090/api/metrics/ingest` | Reliable, structured, agent-callable |
| B.2 | **Cursor hooks** (if your build supports the right events) | Shell → `curl` or small script on “after agent” / session end |
| B.3 | **Rules** (`integrations/cursor/rules/insights.mdc`) | Free; depends on model compliance; strengthen “after session” + optional MCP |
| B.4 | Extension / proxy | Maximum automation; highest build cost |

**Files to touch later:** new `integrations/cursor/mcp-*/` (or monorepo MCP package), `integrations/cursor/rules/insights.mdc`, and a short `integrations/cursor/README-telemetry.md`.

---

## Part C — Single source of truth for the API

- **Metrics:** `POST /api/metrics/ingest` — see `dashboard/serve.py` and `metrics/schema/`.
- **Attribution:** git hooks + `commit_analyzer` (separate from this plan).
- **Quality:** evaluator + `quality/results/`.

---

## Revision log

- **2026-04-25** — Initial plan: Copilot pilot + Cursor backlog; clarified test-case-designer vs metrics handoff.
- **2026-04-25** — Added beginner sequence diagrams (A–D) for automatic vs two-step vs attribution.
