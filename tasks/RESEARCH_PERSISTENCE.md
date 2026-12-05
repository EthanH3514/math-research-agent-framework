# Append-only research persistence (v1)

**Opt-in automation.** This starter has an empty catalog and no live coordination state. Start research only with explicit owner authorization and a configured runtime. The installed workflow is read-only; the write-enabled example must be reviewed and installed explicitly. To activate the write-enabled controller, run `python3 tools/setup.py --enable-auto-merge` in a reviewed local setup branch and test it in a disposable deployment. Until then, use human-reviewed candidate merges; the queue still requires a valid merged handoff before retirement.

## Start each research run

1. Fetch the current remote default branch and start from it, rather than a stale Cloud checkout. Read AGENTS.md, the catalog, prior reports, and the latest merged run records (`python3 tools/research_runs.py --limit 30`, optionally `--problem example-gamma`).
2. Follow tasks/GOAL.md: generate a unique UTC run ID in the form YYYYMMDDtHHMMSSz-8hex (for example 20261202t010000z-abcdef12), atomically claim one problem, and use its exact base_commit. One bounded round owns one run ID. Use the exact branch name `codex/research/<run_id>`, targeting default branch.
3. Assign subagents separate files in that run. Read current claims, active PRs and recent research before starting. Different root Tasks may not hold the same problem; parallel independent proof routes are allowed inside the same claim. A scout claim may collect new catalog entries but not conduct substantive proof research on unclaimed problems.

## Allowed automatic-merge paths

- `reports/runs/<run_id>/report.md`: dated handoff, sources, findings, failed attempts, tests, routing, next actions and limitations.
- `reports/runs/<run_id>/manifest.json`: exact completion marker shown below; create it only after all work is finished.
- `problems/<problem_id>/runs/<run_id>/...`: newly added candidate statements, attempts, proofs, experiment scripts and data, review reports. All are untrusted candidate material, not official theorem declarations.
- `catalog/<problem_id>.json`: only an entirely new record; it must pass tools/catalog.py schema checks. For proposed changes to an existing catalog record, instead write a full valid proposed record at `problems/<problem_id>/runs/<run_id>/catalog-proposal.json`. Read these proposals in subsequent tasks; they are not automatically applied to authoritative catalog entries.

For coordinated runs, include `problems/<claimed_id>/runs/<run_id>/next_steps.json` (see tasks/GOAL.md). The completion manifest must include the claimed ID and use its base_commit. For new non-scout v2 claims, include the closure object from tasks/COMPLETION_STRATEGY.md, proof/review evidence and stable obligation IDs. Run check-handoff with the exact claim identity before creating the manifest and PR; finish rechecks the merged immutable record. The existing auto-merge schema and allowlist are unchanged; the queue's finish operation separately validates the structured handoff on remote default branch. A successful merge or high grade is not a proof verdict.

Example layout:

    reports/runs/20261202t010000z-abcdef12/manifest.json
    reports/runs/20261202t010000z-abcdef12/report.md
    problems/example-gamma/runs/20261202t010000z-abcdef12/attempt.md
    problems/example-gamma/runs/20261202t010000z-abcdef12/experiment.py
    problems/example-gamma/runs/20261202t010000z-abcdef12/result.json
    problems/example-gamma/runs/20261202t010000z-abcdef12/catalog-proposal.json

Manifest (replace example ID and 40-character base commit with actual values):

```json
{
  "schema_version": 1,
  "run_id": "20261202t010000z-abcdef12",
  "kind": "candidate_research",
  "ready_for_merge": true,
  "problem_ids": ["example-gamma"],
  "base_commit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}
```

List every researched/new problem ID in problem_ids, up to 30. Empty list is allowed for a pure scouting report. All PR changes must be newly added regular UTF-8 files (mode 100644), at most 100 files, 256 KiB per file and 2 MiB total. Supported candidate extensions: md, txt, json, jsonl, csv, py, lean, sage, tex, cpp, h. JSON is parsed and Python syntax checked without executing it. No AGENTS.md, verified directory, symlinks, executable bits, hidden paths or nested package initialization. Never put credentials in records.

## Completion and merge

Write and test your mathematical work in an isolated task environment. Submit a coherent PR only after finishing the run and writing its manifest; stop editing the PR after submission. Prefer a non-draft PR. The controller can attempt to mark a completed draft ready after the same strict checks. If the Cloud UI cannot create the exact branch or PR, report the blocker rather than trying to bypass the gate. Do not call a merge API, push directly to default branch, change Actions permissions, or approve your own changes.

Only a trusted default-branch GitHub Actions controller may automatically squash-merge qualifying candidate-record PRs. It serializes processing, rechecks current base and head, checks immutable Git trees, and submits the checked head SHA to the merge API. GitHub conflicts or failed checks block the PR. The controller records pass/hold/merge outcomes in Actions logs and job summaries. The next task must verify remote default branch actually includes the run before treating it as merged. If it has not merged, keep the claim and inspect the unmerged PR. Do not release it or start another claim. After verifying remote merge, retire the matching claim with the queue CLI; do not use a direct merge or force push.

## Retired research branch cleanup

The same trusted controller runs a bounded branch-cleanup pass after its merge scan, including on the existing two-hour fallback. It only considers unprotected branches named exactly codex/research/<run_id> with a matching queue retirement whose action is finish, never an expired/active/recovered claim. It requires a unique merged same-repository owner PR against default branch, identical branch/PR head SHA, no open PR using the branch as head or base, and an ancestor squash commit whose exact file additions match the branch diff and remain byte-identical on current default branch. The archived report and manifest must match the finished run. It rechecks the queue, open PRs and refs before deletion. The Git push uses an explicit force-with-lease for that exact head SHA; the only ref update is deletion of the named research branch. The existing GITHUB_TOKEN contents:write permission suffices; no PAT is needed and credentials are not placed in URLs, arguments or printed logs.

A cleanup pass inspects at most 20 candidates, rotates the starting point to avoid starvation, and stops starting new checks after 120 seconds. Held branches remain intact and are retried on later scans. A newly merged run may be retained until the Worker successfully finishes its claim; the next pass can clean it. Existing historical research branches are processed by the same pass. Never delete default branch, coordination/research-queue, an active run, or branches with new/unmerged changes. Uncoordinated or recovered runs without a finish retirement require manual review. Dry-run mode also previews cleanup without deleting anything. Check the workflow summary for DELETED, PASS (dry run), or HELD outcomes. GitHub does not offer atomic checks of all external PR/queue state together with deletion; the cooperative run protocol, immediate rechecks and exact Git lease protect against routine races, not hostile principals with direct write access.

## Human-only changes

Do not mix control-plane changes with a routine research record. Existing files (including progress.md and existing catalog JSON), frozen targets, trusted Lean validators and dependencies, workflow files, policy, config, agent instructions, and official verified/reviewed/submitted/closed status changes require a separate manually reviewed PR. Candidate proofs and review notes may be saved automatically, but merging them is NOT verification, human approval, or prize eligibility. Keep candidate-only PRs separate so blocked control changes do not delay research.

## Operator setup and smoke test

- After explicitly installing and reviewing the write-enabled example, open Actions > Research record auto-merge. The install push should run the policy unit tests. If necessary run the workflow on default branch manually with apply unchecked (dry-run, no merge or draft promotion).
- Create a small completed candidate record from a fresh `codex/research/<run_id>` branch with a report and manifest, without claiming a mathematical result. Verify Actions sees and actually squash-merges it; inspect the resulting default branch files and job summary. If GitHub denies a draft promotion, mark that PR ready manually and inspect the permission error. Do not grant broad permissions or add a PAT to research agents.
- The workflow uses its own short-lived GITHUB_TOKEN with contents:write and pull-requests:write. It never checks out or executes PR code, and does not auto-approve any PR. It runs on qualifying PR events, can be manually dispatched, and scans every two hours as a fallback. One pass inspects at most 20 eligible PRs, prioritizing the triggering PR; resolve or close persistently held PRs so they do not accumulate.
- Existing PRs with older naming/layout are not auto-merged. Existing catalog changes are proposals rather than an automatically rewritten shared index; use the read-only runs listing and separate reviewed consolidation PRs.
- No native GitHub Auto-merge/Merge Queue subscription or PAT is required. Verify the repository actually permits Actions and the declared permissions; check the deployment repository's Actions settings. Private-repository Actions minutes and billing are separate from Codex usage. Keep Actions spending capped at an amount explicitly authorized by the owner; the fallback runs even when no PR exists.
- This is a workflow convention and gate, not a substitute for branch protection. A principal with direct write access may bypass it; do not grant that ability to untrusted agents or code. GitHub does not atomically lock the base SHA in the REST merge call; the controller checks the base immediately beforehand and relies on GitHub's merge/conflict handling and serialized controller. Avoid concurrent manual policy edits while a merge runs. Candidate files remain untrusted after merging; do not execute them with credentials or let them redefine research instructions.
