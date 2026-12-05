# Math Research Agent Framework

English | [简体中文](README.zh-CN.md)

A multi-agent framework for mathematical research, from discovering open problems to exploring proofs, running exact computations, and verifying results.

Built around Codex and Lean 4, the framework coordinates independent research agents and preserves their progress in Git, so each new research round can build on previous work.

## Features

- **Problem discovery and ranking** — build a catalog of conjectures and prioritize promising research directions.
- **Parallel research** — coordinate independent mathematical approaches, computational experiments, and proof review.
- **Persistent task queue** — use Git-backed claims and leases to coordinate multiple workers without duplicating research.
- **Proof-oriented progress tracking** — decompose conjectures into proof obligations and prioritize closing meaningful gaps.
- **Formal verification** — check candidate proofs against fixed Lean targets with pinned dependencies.
- **Automated research archive** — preserve proofs, experiments, reviews, and next steps through pull requests, with optional automatic merging and branch cleanup.

## Research workflow

```mermaid
flowchart TD
  C[Problem catalog] --> Q[Task queue]
  Q --> O[Research orchestrator]
  O --> M[Mathematical agents]
  O --> E[Computational experiments]
  M --> P[Candidate proof]
  E --> P
  P --> R[Independent review]
  P --> V[Formal verification]
  R --> H[Research handoff]
  V --> H
  H --> G[Git research archive]
  G --> Q
```

## Quick start

1. Click **Use this template** to create your own research repository, then clone it locally.
2. Install Python 3.11+ and Git. From the repository root, run:

   ```bash
   python3 tools/setup.py --run-tests
   ```

   The setup tool checks your configuration and automatically detects the default branch.

3. Connect the repository to Codex and start a task with the following prompt:

   > Read AGENTS.md, RESEARCH_PLAN.md and tasks/BOOTSTRAP.md. Initialize the research workspace, identify promising problems, and complete a bounded research round following the project's verification and persistence protocols.

   You can also define your own research problems using the [catalog format](catalog/README.md).

For parallel, long-running research, follow the [Goal Mode guide](tasks/GOAL.md) to launch workers with distinct IDs. The coordination branch and task queue are initialized automatically on the first successful claim.

## Research automation

GitHub Actions runs framework tests and catalog validation by default. To configure automatic merging and cleanup of research PRs, run:

```bash
python3 tools/setup.py --enable-auto-merge
```

Review and merge the generated configuration in your research repository. See the [deployment guide](docs/DEPLOYMENT.md) for workflow permissions and setup details.

Useful commands:

| Command | Description |
| --- | --- |
| `python3 tools/catalog.py report` | View ranked research problems |
| `python3 tools/research_queue.py status` | Inspect worker claims and research priorities |
| `python3 tools/research_runs.py --limit 10` | Browse recent research rounds |

## Documentation

| Guide | Contents |
| --- | --- |
| [Research plan](RESEARCH_PLAN.md) | Research lifecycle and ranking strategy |
| [Agent instructions](AGENTS.md) | Agent roles, collaboration, and verification |
| [Goal Mode](tasks/GOAL.md) | Parallel workers and task coordination |
| [Completion strategy](tasks/COMPLETION_STRATEGY.md) | Proof obligations and progress grading |
| [Research persistence](tasks/RESEARCH_PERSISTENCE.md) | Research records, PRs, and branch cleanup |
| [Lean verification](lean/README.md) | Formal proof checking and calibration |
| [Deployment](docs/DEPLOYMENT.md) | Environment setup and optional automation |

Research records live in `catalog/`, `problems/`, and `reports/`. Core tools, tests, and agent configuration live in `tools/`, `tests/`, `.codex/`, and `config/`.

## License

[MIT](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for dependency licenses.
