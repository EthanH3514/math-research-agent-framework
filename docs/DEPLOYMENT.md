# Deployment checklist

Use a fresh repository created from the template (or from a clean file copy), with a symbolic remote default branch. The queue discovers origin HEAD and the merge controller checks GitHub's actual default branch. Python 3.11+ and Git are required. Never reuse another deployment's coordination branch, PRs or credentials. Configure a GitHub noreply commit email to avoid exposing personal addresses.

## Initialization

Run `python3 tools/setup.py --run-tests` for a read-only preflight. Use `--offline` for local-only checks, or `--expect-branch main` to assert the remote default. No task locks, remote writes, or paid/model calls occur. Local tool presence does not establish effective model settings or write permission.

## Safe default

The catalog and run directories are empty. The installed workflow runs read-only framework tests and catalog validation. No autonomous tasks are scheduled. Configure a supported agent runtime and bounded budget. Require owner approval for research, spending and publication. Review the Lean trust model and run untrusted computations in an isolated, credential-free environment.

## Optional automatic persistence

1. Test the trusted tools and human-reviewed candidate merges on a disposable repository.
2. Review `examples/research-merge.active.yml`, the merge and cleanup tools, and tasks/RESEARCH_PERSISTENCE.md. The gate assumes an individual repository owner and same-repository owner-authored PRs against the actual default branch.
3. With explicit authorization, run `python3 tools/setup.py --enable-auto-merge`. It installs the example at `.github/workflows/research-merge.yml` and sets `limits.auto_merge=true` locally, refusing to overwrite a different workflow. Review the diff. In a disposable deployment, first test the workflow with `apply` unchecked and the flag disabled. Review permissions, branch protection and billing, then deliberately merge the approved activation changes. The template applies eligible writes on its automatic triggers only when the trusted default-branch config explicitly allows them. Do not enable it on a framework template merely to distribute the capability. Never execute arbitrary candidate code with a privileged token.
4. Initialize a fresh coordination branch through the CLI, not by hand. Expired claims require verified human recovery. Use exact evidence and independent review for candidate closure.
5. Stop external Tasks and disable write-enabled automation when ending the deployment.

The framework is experimental. Local tests do not prove mathematical correctness, live GitHub permissions, agent runtime behavior, or protection against principals with arbitrary repository writes.
