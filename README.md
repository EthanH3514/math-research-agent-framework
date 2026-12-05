# Math Research Agent Framework

An experimental, reusable multi-agent research framework for open mathematical problems, bounded proof search, independent review, and reproducible research artifacts.

**v0.1 · Framework-only starter · MIT · Not actively maintained**

The distribution contains infrastructure only. The catalog and research archive start empty. No previous deployment's mathematical results, candidate proofs, experiments, prize snapshots, runtime logs, or live task state are included.

## Features

- Evidence-based problem ranking and a screened quick-completion lane.
- Git-backed cooperative queue with exclusive claims, leases, generation fencing and explicit recovery.
- Proof-dependency graphs and completion-oriented S/A/B/C/D candidate grading.
- Parallel mathematical routes, exact computation and independent review.
- Frozen-target Lean verification with pinned dependencies and calibration fixtures.
- Append-only research records, optional trusted merge gating and leased cleanup of retired branches.

```mermaid
flowchart TD
  C[Problem catalog] --> Q[Cooperative queue]
  Q --> O[Orchestrator]
  O --> M[Independent mathematical routes]
  O --> E[Exact computation and formalization]
  M --> P[Candidate evidence]
  E --> P
  P --> R[Independent review]
  P --> V[Deterministic verification]
  R --> H[Structured handoff]
  V --> H
  H --> G[Candidate-record PR]
  G --> Q
```

This project is not a standalone model service, a verified collection of mathematical theorems, or a solver with a success guarantee. The agent roles and model identifiers are configurable deployment examples; the runtime may not support them. Successful model requests are not proof of effective-model telemetry. Internal grades and independent AI reviews are not mathematical verdicts.

## Quick start

Use Python 3.9+ and Git. The current queue and merge controller expect the default branch to be named **master**. Run from the repository root:

```bash
python3 tools/catalog.py validate
python3 tools/catalog.py report
python3 tools/research_runs.py --limit 10
python3 -m unittest discover -s tests -p 'test_*.py'
```

An empty catalog is intentional. Add your own sourced records following [catalog instructions](catalog/README.md). Tests use synthetic fixtures and temporary local Git repositories.

For an explicitly authorized deployment:

1. Read [AGENTS.md](AGENTS.md), [research plan](RESEARCH_PLAN.md) and [bootstrap](tasks/BOOTSTRAP.md). Configure your runtime and confirm model availability.
2. Prepare your own authenticated remote with a master branch. Inspect `python3 tools/research_queue.py status`. The coordination branch is initialized lazily; never inherit another project's live claims.
3. Use distinct workers and follow [Goal coordination](tasks/GOAL.md), [completion grading](tasks/COMPLETION_STRATEGY.md), and [append-only persistence](tasks/RESEARCH_PERSISTENCE.md).
4. Review and merge candidate PRs through a human-approved process. Optional automatic merge and cleanup require deliberate setup.
5. Independently validate mathematical results. See [Lean setup and threat model](lean/README.md).

## Safe defaults

The installed workflow runs read-only tests and catalog validation. It does not start research, merge PRs, delete remote branches, or use privileged credentials.

The [write-enabled example](examples/research-merge.active.yml) is inactive. Review the [deployment checklist](docs/DEPLOYMENT.md) before installing it at `.github/workflows/research-merge.yml`. The existing gate assumes owner-authored same-repository PRs against master. The cleanup tool requires a finished retirement and byte-identical archived evidence. Cooperative checks do not replace permissions, branch protection or a sandbox.

Review candidate code before execution. Use isolated environments without credentials. Obtain explicit authorization for spending and publication. Respect source and dependency licenses.

## Layout

| Path | Purpose |
| --- | --- |
| `tools/`, `tests/` | Framework CLIs and synthetic tests |
| `lean/` | Pinned frozen-target verifier and known-theorem/invalid-proof fixtures |
| `.codex/`, `tasks/`, `config/` | Configurable agent roles and research protocols |
| `catalog/`, `problems/`, `reports/` | Empty starting directories |
| `examples/` | Inactive deployment template |

## License

Original framework code and documentation are licensed under [MIT](LICENSE), to the extent the owner holds the rights. See [third-party notices](THIRD_PARTY_NOTICES.md) for applicable upstream terms. No model weights, external data rights, or private research materials are distributed. No ongoing maintenance or support is promised.
