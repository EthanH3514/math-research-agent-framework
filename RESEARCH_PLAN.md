# Research plan

## V0.1
Validate persistence, source collection, ranking, mathematical exploration and independent formal verification before building unattended scheduling. No paid APIs or extra servers by default.

## Funnel
DISCOVERED → SCREENED → EXPLORING → PROMISING → FORMALIZING → VERIFIED → REVIEWED → SUBMITTED. PARKED and CLOSED may be used from any relevant state. Only a separate human-reviewed PR may change an authoritative entry to VERIFIED, REVIEWED, CLOSED or SUBMITTED; external submission still requires explicit authorization. VERIFIED requires independent statement and proof checking; it does not imply prize eligibility.

## Ranking
Score each dimension 0–5 with evidence: tractability 50%, decomposability 10%, formalization readiness 10%, computational leverage 10%, prize value 5%, prize credibility/eligibility 15%. Unknown dimensions are explicitly marked null; do not pretend uncertainty is a calibrated probability. Exclude solved or ineligible original-proof questions from the prize queue, but retain useful research records. Separately eligible formalization tasks may target a known proof. Follow tasks/COMPLETION_STRATEGY.md for quick-lane eligibility, worker preferences and closure grading. Compare the expected chance of completion within a bounded budget, not prize alone.

## Research loop
- Claim: each Goal worker atomically claims one eligible conjecture or the exclusive scouting task using tools/research_queue.py; read the prior routes and latest handoff. Use tasks/GOAL.md for leases, prioritization, next-step decisions and human-only recovery.
- Scout: discover and verify candidate statements, status and prize terms.
- Explore: literature search, exact experiments and counterexample search, independent proof ideas.
- Prove: before exploration, map the exact target to explicit remaining obligations and select a critical initially open focus. Test edge cases, close a precise implication or complete case where possible, and assess S/A/B/C/D with separate evidence and independent review.
- Verify: independently inspect math and formal target; run pinned Lean toolchain and mathlib, audit axioms and dependencies, verify against original statement.
- Persist: follow tasks/RESEARCH_PERSISTENCE.md, append unique candidate run files, propose updates to existing catalog records without overwriting them, and create a PR. Trusted Actions may merge eligible candidate records; start subsequent tasks from merged results and inspect relevant pending handoffs.

## Stopping policy
Work within config/research.json soft caps and the actual task budget. Park a conjecture after three consecutive C/D rounds even if they improved a local bound; only an evidenced S/A/B candidate closure resets the closure streak. State reasons and resumption criteria. A human may unpark after reviewing a genuinely new route; preserve prior credits. Do not label a conjecture solved from finite tests. Prefer smaller tractable tasks over famous open problems.

## Calibration
First test on a known theorem and a false statement (including a malformed candidate proof). Do not count these as original results. Assess false positives and reproducibility. Then screen up to 50 open candidates, shortlist 10 and explore up to three if budget allows. Do not pad quotas with fabricated data.

## Later
After two tasks demonstrate remote persistence, explore scheduling, independent reviewers, resource allocation and parallel task coordination. The candidate-record merge controller is separate from Cloud task scheduling; verify its actual Actions execution before assuming it is operational.
