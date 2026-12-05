# Completion-oriented research policy (v2)

## Objective and worker lanes

Optimize for a complete, independently verifiable solution or a decisive step on a complete proof path, not the count of interesting reductions. Ranking values are heuristics, not success probabilities or mathematical correctness scores. Research and prize claims remain subject to AGENTS.md.

- worker-a: general research lane; maintain an explicit map of unresolved cases and implications.
- worker-b: general research lane; seek complete results on precise subproblems and their role in the original target.
- worker-c: quick completion lane. Prefer explicitly screened tasks estimated to need at most three bounded rounds: L1 formalization of a known full proof with a distinct reward route, or L2 small discovery bounty (positive reward, at most USD 1,000 or its documented current unlocked USD equivalent). Verify current rules, open reward availability, exact target and AI eligibility. Do not equate a known proof with eligibility for an original-proof reward. When no eligible unoccupied quick task exists, claim the exclusive scout-catalog slot instead, or checkpoint if another worker owns it. Do not default to another difficult conjecture.
- A and B may receive a configurable +0.18 soft focus bonus when a focus is configured; it never overrides another claim, a parked state, source eligibility or an explicit claim for a different eligible problem. The focus is not a permanent lock. Other worker IDs use the general ranking.

Catalog weights: tractability 50%, decomposability 10%, formalization readiness 10%, computational leverage 10%, prize value 5%, prize credibility 15%. The queue uses 90% catalog score + 10% previous suggested priority, subtracts 0.10 per consecutive D round and 0.15 per consecutive C/D round, and applies focus/eligible verification bonuses. A previous SWITCH discounts the suggested priority. Unknown catalog scores contribute zero in queue ranking. Do not fabricate scores to make a task eligible.

## Screen completion-ready rewards

Scouting should add genuinely distinct, well-sourced tasks with a concrete route to completion, not just more large prizes. Look at the configured reward sources, including small independent bounties and separate formalization rewards. Cross-check primary sources, prior solutions, original publication, formal target, current acceptance rules, prize currency/amount and disclosure requirements. For a new L1 or L2 catalog record, include the existing valid catalog fields plus an optional completion object:

```json
{
  "completion": {
    "tier": "L2",
    "kind": "DISCOVERY",
    "expected_rounds": 2,
    "evidence": "Explain a specific finite gap, available method and why it could close the original target.",
    "reward_source": "https://example.com/primary-bounty-rules",
    "reward_terms": "Describe the exact currently eligible contribution, AI rules and evidence of availability."
  }
}
```

This is a shape example only, not an actual reward listing. For L1 use tier L1, kind FORMALIZATION, and add proof_source pointing to the existing full proof. Establish that formalization is separately rewarded and not already claimed or formalized at the required level. A formalization task targets precisely that contribution, not the false implication that an already-solved conjecture has reopened. L1 does not have a USD 1,000 cap; L2 does. The quick lane also requires tractability and prize_credibility both at least 3/5. Expected rounds are an evidence-based estimate, not a guarantee. An unknown or unverified price must not be invented. A task with no qualifying completion metadata remains outside the quick lane. Existing records may only be changed through the normal reviewed catalog-proposal process, not overwritten by a routine research PR. Do not duplicate an existing target merely to enter the quick lane. L3 (longer open proof) and L4 (major speculative conjecture) stay in general research. If repeated scouting yields no credible new lead, report a checkpoint instead of producing fictional entries.

## Plan first, evaluate afterwards

Before launching mathematical subagents, read the original statement, prior handoffs, known results and failed routes. In the run directory, record an initially open focus and the directed dependency graph for the original target (all needed subproblems, lemmas and remaining gaps, at a useful granularity). Explain how closing the focus advances the root and what would count as success or falsification. Prefer complete classification, contradiction, constructive witnesses, complete finite reductions, or a bridge that makes an existing reduction sufficient. Assign distinct proof routes and independently review the argument; keep alternatives separate. Do not retrospectively invent an artificial critical gap to claim a high grade. Keep stable obligation IDs and precise statements across rounds. A changed proof route may refine the graph, but must explain changes, retain genuine outstanding branches, and never erase a known obstruction. A node is not closed merely because a candidate was written or finite tests passed.

Assess candidate progress separately from formal verification:

| Grade | Points | Requirement |
| --- | ---: | --- |
| S | 100 | Candidate complete solution or counterexample to the exact root; all required dependencies closed; independent review; decision VERIFY. |
| A | 20 | Candidate complete solution of a substantive, previously open subproblem that is needed for the root. |
| B | 5 | Candidate proof of a previously open decisive bridge lemma on an explicit complete-proof route. |
| C | 1 | Local improvement (bound, exponent, finite search range, necessary condition or interesting lemma) without closing a critical planned gap. |
| D | 0 | No useful mathematical progress; duplicate attempts, routine formatting or unsupported speculation. |

Examples: proving a complete, previously open fixed-parameter classification could qualify as A if the proof and literature audit support it; sharpening an already useful asymptotic bound alone is C unless it closes a specified essential implication. Increasing a lower bound on a number of prime factors is C unless a decisive incompatibility or a necessary proof obligation is actually closed. A new verification round on an S candidate should explicitly audit the precise theorem/counterexample and any unresolved proof or formalization obligations; do not award S twice for the same result. Grade using the weaker justified assessment when reviewer and author disagree. Candidate review files must explain novelty, the focus, coverage of the implication, all remaining assumptions and whether the proposed grade is justified. Do not grade unproven lemmas as closed. A/B/S require separate proof evidence and independent review evidence in the same run.

## Required v2 next_steps extension

New non-scout claims with policy_version=2 must include the following closure object inside the usual next_steps.json (schema_version remains 1; keep all identity and normal handoff fields). This example describes a hypothetical still-open target with one newly established bridge and one unclosed case, not a claim about any actual conjecture.

```json
{
  "closure": {
    "grade": "B",
    "root": "main",
    "focus": "bridge-1",
    "rationale": "The new implication is needed for the root; the other case is still open.",
    "obligations": [
      {"id": "main", "statement": "Exact frozen target", "scope": "ROOT", "depends_on": ["bridge-1", "case-2"], "before": "OPEN", "after": "OPEN"},
      {"id": "bridge-1", "statement": "Precisely stated implication", "scope": "LEMMA", "depends_on": [], "before": "OPEN", "after": "CANDIDATE_CLOSED"},
      {"id": "case-2", "statement": "Remaining case", "scope": "SUBPROBLEM", "depends_on": [], "before": "OPEN", "after": "OPEN"}
    ],
    "evidence_files": ["proof.md"],
    "review_file": "review.md",
    "review_grade": "B"
  }
}
```

Use 1–50 nodes, unique stable lowercase hyphenated IDs, exactly one ROOT, and an initially OPEN focus. Every node must be reachable from the root via depends_on; cycles and closed nodes with open dependencies are rejected. Scope ROOT/SUBPROBLEM/LEMMA corresponds to S/A/B. For a high grade, the focus must be newly CANDIDATE_CLOSED, not previously credited, with matching scope and separate existing evidence/review files. All paths are relative to this run directory. Use review_file/review_grade null when no independent review exists; C/D may lack proof evidence but must explain the outcome and remaining gap. S requires VERIFY; C/D must not request VERIFY. High grades use SUBSTANTIVE in the legacy progress field. A genuine local advance may still be SUBSTANTIVE with grade C, but never resets the closure stagnation counter. D uses NONE. CANDIDATE_CLOSED means the candidate argument closes the stated node, not an authoritative proof verdict.

Run this preflight from the research checkout after writing the evidence and next_steps, BEFORE opening its PR:

```sh
python3 tools/research_queue.py check-handoff --worker <worker> --problem <problem_id> --run-id <run_id> --generation <generation>
```

It checks identity, schema, existing evidence paths and prior credits without writing the queue. The existing auto-merge gate and append-only manifest remain unchanged. After merge, finish repeats the assessment against the immutable merged run. Structural validation cannot establish that a proof is correct, that reviewer and author are independent, that a node was planned honestly, or that differently named statements are mathematically equivalent. Follow the independent proof review, Lean/comparator and human-approval rules; no prize or solved status is granted by grade alone.

## Reallocation and stopping

Only S/A/B reset the new closure_streak. C/D cap suggested priority at 0.35/0.15 respectively and increment closure_streak. After three consecutive C/D rounds the queue parks the problem, even if legacy progress was SUBSTANTIVE. PARK may also be chosen earlier. Record why and what new route would justify resumption. A human can unpark after reviewing new evidence; this resets the stagnation counter but preserves prior credited obligation IDs. A VERIFY handoff receives a bonus only for S/A/B with evidence. The exclusive scout-catalog claim retains the old handoff structure and is not subject to mathematical closure grading.

## Rollout and compatibility

The scheduler configuration is now version 2, while queue storage, claim identities, leases, Git CAS, run IDs, manifest schema and PR merge permissions are unchanged. Existing active v1 claims and old reports are preserved and can finish via the updated CLI under their original handoff requirements. New claims receive policy_version=2. A stale v1 CLI intentionally refuses the version-2 configuration; do not downgrade it or reset the queue. Let active workers complete their current bounded round if possible; use an up-to-date trusted default branch checkout for queue commands, without moving an existing research worktree away from its claimed base. After retiring a legacy claim, begin new work from current default branch and read this policy. Do not release or steal active claims for the sake of the new allocation.

Run python3 -m unittest discover -s tests -p 'test_research*.py' -v and inspect python3 tools/research_queue.py status (available_by_worker and closure_progress) after merging. Local tests cover policy and a simulated Git lifecycle; live Cloud execution and the existing Actions merge path still require normal post-merge observation.
