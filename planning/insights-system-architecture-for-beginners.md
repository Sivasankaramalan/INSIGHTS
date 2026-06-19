# INSIGHTS — System architecture for beginners

Use this when **onboarding a team** or explaining how pieces fit together. It complements the step-by-step sequences in [`insights-telemetry-pilot.md`](./insights-telemetry-pilot.md).

**What INSIGHTS is:** a small “observability” kit that ships with your app repo: a **local web dashboard** plus **scripts and agents** that store JSON about AI-assisted work. It is **not** a hosted SaaS you log into; you run the server and own the data files.

---

## 1. The big picture — who touches what

This diagram shows **every main system** (you, your repo, git, the INSIGHTS server, the browser) and the **kinds of connections** between them. Arrows are directional: “data or control flows this way.”

```mermaid
flowchart TB
  %% People & entry points
  Dev([Developer])
  Browser([Web browser])
  Copilot([GitHub Copilot / agents])
  CICD([GitHub Actions CI])

  %% Your project
  subgraph HostRepo[Host repository — your product code + .git]
    GitHooks[Git hooks\npre-commit · pre-push]
    Src[Application source]
    HLogs[".insights/ai-logs/\n(session JSON)"]
    HAttrib[".insights/attribution/records/\nattribution_*.json"]
  end

  %% INSIGHTS subfolder
  subgraph InsightsPkg[INSIGHTS/ package in the repo]
    Interceptor[attribution/\nlog_ai_changes.py]
    Analyzer[attribution/\ncommit_analyzer.py]
    Eval[quality/evaluator.py]
    DataMirror[attribution/data/\nmirror of records]
    MetricsData[metrics/data/\nai_usage_metrics_*.json]
    QualityData[quality/results/\neval_results_*.json]
    Server[dashboard/serve.py\nHTTP :9090]
  end

  Dev -->|edit, commit, push| GitHooks
  Dev -->|opens| Browser
  Dev -->|run server| Server
  Dev -->|optional: curl or agents| Server
  Copilot -->|edits code; optional POST| Server
  Copilot -->|optional| MetricsData
  CICD -->|checkout + analyzer| Analyzer

  GitHooks --> Interceptor
  Interceptor --> HLogs
  GitHooks --> Analyzer
  Analyzer --> HAttrib
  Analyzer --> DataMirror

  Browser <-->|GET /api/*\nstatic HTML/JS| Server
  Server -->|read| DataMirror
  Server -->|read| MetricsData
  Server -->|read| HAttrib
  Server -->|read| QualityData
  Server -->|read merge extra dirs| HAttrib
  Server -->|POST /api/attribution/ingest| DataMirror
  Server -->|POST /api/metrics/ingest| MetricsData
  CICD -.->|optional: POST| Server
  Eval --> QualityData

  style HostRepo fill:#0f172a,stroke:#334155
  style InsightsPkg fill:#0c1220,stroke:#1e3a5f
```

**Legend (short):**

- **Left column:** you drive git; hooks call INSIGHTS Python entrypoints.  
- **INSIGHTS folder:** the dashboard **reads** JSON; **writes** go through **hooks**, **analyzers**, **eval runs**, or **POST /ingest** / agent `curl`.  
- **Host `.insights/…`:** git-friendly location for **session** and **attribution** records (when you commit or CI checks them out).  
- **Copilot / agents:** optional; they are **not** on the git hook path unless they run a command that hits the server.  
- **CI:** re-runs the analyzer; may upload artifacts or call a remote URL.

---

## 2. The three “pillars” and how each gets its numbers

INSIGHTS treats three topics separately. This diagram is the **fast mental model** for new readers.

```mermaid
flowchart LR
  subgraph P1[1 — Code attribution\nAI vs human *lines* in *commits*]
    A1[Pre-commit\ncaptures staged diff] --> A2[Session logs]
    A2 --> A3[pre-push or CI\ncommit_analyzer]
    A3 --> A4[attribution_*.json]
  end

  subgraph P2[2 — Usage metrics\ntime, tokens, *sessions*]
    B1[You or an agent\ncurl / POST] --> B2[POST /api/metrics/ingest]
    B2 --> B3[ai_usage_metrics_*.json]
  end

  subgraph P3[3 — Quality\nbenchmarks on outputs]
    C1[You run evaluator] --> C2[eval_results_*.json]
  end

  P1 -.->|git-based| P1
  P2 -.-x|not from git by default| P1
  P3 -.-x|not from git by default| P1

  D[Unified dashboard\nall tabs read the JSON via one server]
  A4 --> D
  B3 --> D
  C2 --> D
```

**Takeaway:** only **1 — Attribution** is “natural” to tie to **git** (hooks). **2** and **3** need a **separate** decision to run ingest or evals.

---

## 3. End-to-end: from keystroke to dashboard (attribution + optional CI)

A single flowchart of the **line-of-sight** path for code attribution, including a typical CI add-on.

```mermaid
flowchart TD
  Start[Developer works in the IDE\ne.g. Copilot, Cursor, manual] --> Stage[Stage files for commit]

  Stage --> PreCommit[Git runs pre-commit hook]
  PreCommit --> Log[log_ai_changes.py writes\n".insights/ai-logs/…/session.json"]
  Log --> CommitMsg[Developer finishes commit]
  CommitMsg --> PrePush[Git runs pre-push hook]
  PrePush --> Analyze[commit_analyzer.py --pre-push]
  Analyze --> RecLocal["Writes attribution_<sha>.json\ne.g. under .insights/.../records\n+ mirror under INSIGHTS/attribution/data/"]

  RecLocal --> RunDash[You run\ndashboard/serve.py]
  RunDash --> UI1[Browser: Code attribution tab]
  RecLocal --> GitPush[git push to GitHub]
  GitPush --> GHA[GitHub Action:\nai-attribution.yml]
  GHA --> AnalyzeCI[commit_analyzer.py --ci]
  AnalyzeCI --> RecCI[Same record shape; runner filesystem]
  GHA -.->|optional artifact| Artifacts[Download ZIP from run]
  GHA -.->|optional secret| RemotePOST[POST to hosted INSIGHTS if configured]

  style Log fill:#1e1b4b,stroke:#6366f1
  style Analyze fill:#1e1b4b,stroke:#6366f1
```

---

## 4. Usage and quality: parallel paths (not git hooks)

For **metrics** and **quality**, the diagram is flatter: **your app does not** call these in the default git hook. Something must **write JSON** (or `POST`).

```mermaid
flowchart LR
  subgraph IngestPath[Usage metrics]
    M0[Script / agent / curl] --> M1[POST localhost:9090\n/api/metrics/ingest]
    M1 --> M2[metrics/data/\nai_usage_metrics_DATE.json]
  end

  subgraph QPath[Quality]
    Q0[python quality/evaluator.py …] --> Q1[quality/results/\neval_results_*.json]
  end

  M2 --> S[dashboard serve.py]
  Q1 --> S
  S --> TabM[Metrics tab in browser]
  S --> TabQ[Quality tab in browser]
```

---

## 5. One server, three APIs (what the browser calls)

The unified hub (`dashboard/serve.py`) exposes JSON endpoints the views rely on. No database—just **files on disk**.

```mermaid
flowchart TB
  subgraph Client[Browser]
    Hub[Hub index or /views/*.html]
  end

  subgraph Srv[INSIGHTS server process]
    API1["GET /api/attribution"]
    API2["GET /api/metrics"]
    API3["GET /api/evals"]
    Pi["POST /api/…/ingest"]
  end

  Hub -->|fetch JSON| API1
  Hub -->|fetch JSON| API2
  Hub -->|fetch JSON| API3
  DevTools[CI / agents / you] -->|ingest| Pi

  API1 --> FS1[(attribution JSON\n+ optional extra dirs)]
  API2 --> FS2[(metrics JSON files)]
  API3 --> FS3[(quality result files)]
  Pi --> FS1
  Pi --> FS2
```

---

## 6. Glossary for slides

| Term | Meaning |
|------|--------|
| **Host repo** | Your application’s git root; may contain the `INSIGHTS/` folder. |
| **.insights** | Suggested top-level folder in the **host** repo for commit-friendly logs and records. |
| **Session log** | JSON from `log_ai_changes` describing what was staged (used when matching, subject to policy). |
| **Attribution record** | One `attribution_<sha>.json` describing AI vs human line mix for a commit. |
| **Ingest** | `POST` to the server to append a metrics row or attribution blob to disk. |
| **Pillar** | One of: attribution, usage metrics, quality. |

---

## 7. Where to go next

| Topic | See |
|-------|-----|
| “Why two steps for Copilot + metrics?” | [`insights-telemetry-pilot.md`](./insights-telemetry-pilot.md) |
| Paths and `INSIGHTS_ATTRIBUTION_*` env | `../attribution/ORG_WIDE.md` |
| Install hooks | `../attribution/hooks/install_hooks.sh` |

If Mermaid does not render in your viewer, paste this file into [Mermaid Live Editor](https://mermaid.live) to export a PNG for slides.

---

## Revision

- **2026-04-25** — First version: context diagram, three pillars, attribution E2E, usage/quality side paths, one-server API view, glossary.
