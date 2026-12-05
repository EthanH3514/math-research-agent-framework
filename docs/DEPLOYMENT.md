# Deployment checklist

Use a fresh repository and fresh Git history with master as its default branch. Never reuse another deployment's coordination branch, PRs or credentials. Configure a GitHub noreply commit email to avoid exposing personal addresses.

## Safe default

The catalog and run directories are empty. The installed workflow runs read-only framework tests and catalog validation. No autonomous tasks are scheduled. Configure a supported agent runtime and bounded budget. Require owner approval for research, spending and publication. Review the Lean trust model and run untrusted computations in an isolated, credential-free environment.

## Optional automatic persistence

1. Test the trusted tools and human-reviewed candidate merges on a disposable repository.
2. Review `examples/research-merge.active.yml`, the merge and cleanup tools, and tasks/RESEARCH_PERSISTENCE.md. The gate assumes an individual repository owner and same-repository owner-authored PRs against master.
3. With explicit authorization, install the template at `.github/workflows/research-merge.yml`. Review repository permissions and branch protection, update the deployment configuration, and test dry-run before enabling writes. Never execute arbitrary candidate code with a privileged token.
4. Initialize a fresh coordination branch through the CLI, not by hand. Expired claims require verified human recovery. Use exact evidence and independent review for candidate closure.
5. Stop external Tasks and disable write-enabled automation when ending the deployment.

The framework is experimental. Local tests do not prove mathematical correctness, live GitHub permissions, agent runtime behavior, or protection against principals with arbitrary repository writes.
