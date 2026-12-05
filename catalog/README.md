# Catalog

Use one JSON file per stable problem ID (e.g. example-id.json) to reduce merge conflicts. Use the status and source notes to track the evidence for each problem.

Required fields: id, title, source_url, statement_reference, statement, field, status, status_checked_at_utc, prize (amount, currency, sponsor, source_url, eligibility, ai_policy, deadline, checked_at_utc), scores (six dimensions defined in RESEARCH_PLAN.md, evidence), literature, next_action, problem_directory. Use null for unknown values. Preserve original sources and dates; do not mark prizes verified without primary evidence. Do not assume a repository entry is unsolved just because it has a sorry.

Run `python3 tools/catalog.py validate`, `python3 tools/catalog.py rank` or `python3 tools/catalog.py report` from the repository root. Ranking uses the observed dimensions only and reports the weight coverage. Each scored dimension requires a corresponding key in `scores.evidence`. The current rankings are research priorities. An unknown prize or eligibility stays null, with any sponsor quote or status uncertainty recorded in its source notes.

## Concurrent research runs
New candidate records may be added through the append-only merge gate. For existing entries, write a full proposed record to `problems/<id>/runs/<run_id>/catalog-proposal.json` rather than overwriting shared catalog state. Inspect proposals with `python3 tools/research_runs.py`; authoritative updates require reviewed consolidation. See `tasks/RESEARCH_PERSISTENCE.md`.

The framework distribution contains no catalog records. Add your own reviewed records.
