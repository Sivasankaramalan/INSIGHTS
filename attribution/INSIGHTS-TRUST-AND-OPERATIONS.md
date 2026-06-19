# INSIGHTS — Trust, operations, and org rollout (single reference)

**Use this page** for **Security & Legal** reviews, **platform** onboarding, and **client** deployments. It consolidates path policy, architecture pointers, product intent, and known limitations.

**Related (shorter) path policy:** [ORG_WIDE.md](./ORG_WIDE.md)  
**Architecture (diagrams & flows):** [../planning/insights-system-architecture-for-beginners.md](../planning/insights-system-architecture-for-beginners.md)  
**Telemetry / Copilot vs manual steps:** [../planning/insights-telemetry-pilot.md](../planning/insights-telemetry-pilot.md)

---

## 1. Product intent (why INSIGHTS exists)

Your client org deploys **Copilot / Cursor** and wants **licence usage** visibility. The **end goal** of INSIGHTS is broader: show whether **productivity actually scales** when people use AI in real work—e.g. a developer delivering a **story in a sprint**, a **tester** building automation, a **PO/BA** drafting user stories. **Usage metrics and attribution** are inputs; the narrative is **value and throughput**, not “% AI for its own sake.”

INSIGHTS is a **local-first observability kit** (JSON + a small HTTP server on port 9090). It is **not** a hosted guarantee of author identity or legal proof of who wrote which line.

---

## 2. What each pillar measures (honest scope)

| Pillar | What it is | What it is not |
|--------|------------|----------------|
| **Usage / metrics** | Self-reported or ingested rows (time saved, tokens, activity) | Automatic Copilot/Cursor billing API unless you wire that separately |
| **Attribution** | Heuristic: git diff + optional session JSON + similarity rules | Cryptographic or courtroom-grade authorship |
| **Quality (evals)** | Scores from your chosen evaluator on artifacts you point at | A single “quality of all AI in the org” without your eval design |

---

## 3. Attribution records — schema and “how we calculated this”

Every `attribution_<commit-sha>.json` written by `commit_analyzer` includes:

- **`attribution_schema_version`** — e.g. `1.0.0` (bump when fields or meaning change).
- **`attribution_methodology`** including:
  - **`how_calculated`** — one human-readable paragraph (audit trail for non-developers).
  - **`tool`** — `commit_analyzer` and version (override with `INSIGHTS_ATTRIBUTION_TOOL_VERSION` if you standardize a build id).
  - **`matcher.hybrid_similarity_floor`** — effective value (default `0.55`; override with `INSIGHTS_ATTRIBUTION_HYBRID_FLOOR`).
  - **`session_policy.trust_staged_log`** — matches `INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG` (default `1`).
  - **`env_at_analysis`** — snapshot of relevant paths (e.g. `INSIGHTS_AI_LOGS_DIR`, `INSIGHTS_REPO_ROOT`).

**CI and local** should use the same `INSIGHTS_BASE_DIR`, `INSIGHTS_REPO_ROOT`, and `INSIGHTS_ATTRIBUTION_RECORDS_DIR` so the **same commit** can be recomputed with the same inputs. The workflow step **“Write CI contract summary”** emits `INSIGHTS/attribution/data/ci-contract-summary.json` and a **GitHub Actions job summary** table.

**POST /api/attribution/ingest** (optional central hub): if the payload was **not** produced by the analyzer, the server may add `attribution_schema_version: "ingest-unspecified"` and a short `how_calculated` note so empty numbers are not mistaken for a full re-analysis.

---

## 4. Security, privacy, and data locations

- **Session JSON** under `.insights/ai-logs/` can contain **line-level code**. Treat as **confidential**; align with DLP, internal-only repos, and branch policy. See [ORG_WIDE.md](./ORG_WIDE.md).
- **Attribution JSON** includes **author name/email** from git. Aggregates in the dashboard are derived from the same.
- **No training claim** is made by INSIGHTS; your org’s relationship with Microsoft / Cursor governs product telemetry.

---

## 5. API contracts relevant to org dashboards

- **`GET /api/health`** (SLO-style for the bundled server)  
  Returns `attribution_record_count`, `last_metrics_ingest_utc`, `last_attribution_ingest_utc` (from `dashboard/ingest_state.json` after a successful POST), `attribution.schema_versions_present`, and a **short excerpt** of the newest `how_calculated` when available.

- **`GET /api/org/attribution`** (optional)  
  Same aggregate data as `GET /api/attribution`, but gated: set `INSIGHTS_ORG_READ_ENABLE=1` and send `Authorization: Bearer <INSIGHTS_ORG_API_TOKEN>`. Use when a **central** dashboard front door should not expose unauthenticated reads. Local teams can still use `GET /api/attribution` on localhost.

- **Consent and identity (ingest)**  
  For central aggregation with **accountability**, clients may attach **`ingest_metadata`** to POST bodies, for example:

  ```json
  {
    "ingest_metadata": {
      "consent_version": "1.0",
      "submitted_by_email": "user@client.example",
      "consent_to_org_aggregate": true
    }
  }
  ```

  Your org must **obtain consent** before requiring identity. The server **merges** this into ingested JSON; policy (who may see which fields) is **yours**—INSIGHTS only stores what you send.

---

## 6. Limitations (read before reporting to leadership)

1. **Attribution** is a **trending / team-norms** signal. It must not be sold as “exact % AI in production” for compliance unless Legal agrees after reading **`how_calculated`**.  
2. **Staged pre-commit logs** that mirror the full change can make **hand-typed** text line-match; **`INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG=0`** is the conservative (human-heavy) read.  
3. **License usage** from the IDE vendor and **INSIGHTS** metrics are different channels unless you **integrate** them explicitly.  
4. **Productivity “scaled”** needs **outcome** data (tickets, cycle time, defects)—INSIGHTS does not replace your ALM; it **informs** conversations with usage + attribution + (optional) evals.

---

## 7. CI contract checklist (for platform owners)

- [ ] `actions/checkout` with **fetch-depth: 0** for the analyzer (already in the sample workflow).  
- [ ] Same `INSIGHTS_BASE_DIR` / `INSIGHTS_REPO_ROOT` / `INSIGHTS_ATTRIBUTION_RECORDS_DIR` as local docs.  
- [ ] **Artifact** `insights-attribution-report` + **ci-contract-summary** includes schema version.  
- [ ] PR comment shows **Mode** and **Schema** (sample workflow updated accordingly).

---

## 8. Glossary

| Term | Meaning |
|------|---------|
| **Host repo** | The application repository where `.insights/` and `INSIGHTS/` live |
| **Mirror** | `INSIGHTS/attribution/data/` copy of `attribution_*.json` for the bundled server |
| **TRUST_STAGED** | Whether session snapshots participate in the line matcher (see [ORG_WIDE.md](./ORG_WIDE.md)) |

For integration snippets (Copilot, Cursor, hooks), see [../integrations/README.md](../integrations/README.md).
