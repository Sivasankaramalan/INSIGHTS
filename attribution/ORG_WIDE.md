# Organization-wide AI attribution (paths & policy)

Session logs and per-commit JSON should live in the **host repository** under a single prefix so CI, hooks, and dashboards can agree on layout.

## Committable layout (default)

| Purpose | Path | Env override |
|--------|------|--------------|
| Session JSON (per date + session id) | `<host-repo>/.insights/ai-logs/<YYYY-MM-DD>/*.json` | `INSIGHTS_AI_LOGS_DIR` |
| Authoritative `attribution_<sha>.json` | `<host-repo>/.insights/attribution/records/` | `INSIGHTS_ATTRIBUTION_RECORDS_DIR` |

The analyzer also **mirrors** a copy to `INSIGHTS/attribution/data/` (under `INSIGHTS_BASE_DIR`) for local tools and the bundled dashboard.

## Legacy

- `../.ai-logs` (at repo root) is still read by `commit_analyzer` for migration, but new writes use `.insights/ai-logs/`.

## Privacy

Session files can contain line-level content. Align with your org: redact, internal-only repos, or branch protection before mandating commit.

## How lines are classified (session log vs commit)

The pre-commit hook records the **staged diff** into session JSON. When
`INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG=1` (**default**), `match_ai_lines` uses that
data (set to `0` to treat all added lines as human and skip session matching).

When matching is on:

- **AI committed** — line matches an AI log line **exactly**, or only differs by
  **trivial** edits: whitespace and letter case (same after collapse + `casefold`).
- **AI modified (hybrid)** — line is **similar** to some AI line (fuzzy score
  above a floor) but not a trivial match — e.g. you reworded or changed logic.
- **Human** — low similarity to any AI line in the log for that file.

Purely hand-typed text that **never** appeared in the session log can still be
counted as AI if the log is a full copy of the staged change (same line text as
in the commit). Set `TRUST_STAGED_LOG=0` for a conservative all-human read.

## Staging and CI

- Pre-commit still **never** blocks; it only writes session JSON.
- After commits that should share telemetry, run `python INSIGHTS/attribution/agent/run.py stage` (or add it to a hook) to `git add` `.insights/`.
- CI in `integrations/workflows/ai-attribution.yml` should use full fetch depth and the same `INSIGHTS_REPO_ROOT` as local runs so logs in-tree match the diff.

## Dashboards

- Primary directory: `INSIGHTS_ATTRIBUTION_DIR` (default `INSIGHTS/attribution/data`).
- Optional extra directories (comma-separated), merged and deduplicated by `commit_sha` (later paths override on duplicate): `INSIGHTS_ATTRIBUTION_EXTRA`.

See also: `integrations/snippets/host-gitignore-legacy.txt` and the GitHub Copilot section in `integrations/README.md`.

**Security, Legal, client rollout, API health, and limitations (single link):** [INSIGHTS-TRUST-AND-OPERATIONS.md](./INSIGHTS-TRUST-AND-OPERATIONS.md).
