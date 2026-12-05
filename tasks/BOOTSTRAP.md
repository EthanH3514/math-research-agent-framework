# Bootstrap a new deployment

This starter has an empty catalog and no live coordination state. Start research only with explicit owner authorization and a configured runtime. The installed workflow is read-only; the write-enabled example must be reviewed and installed explicitly.

1. Read AGENTS.md, RESEARCH_PLAN.md and the configuration. Inspect the environment and permissions.
2. Run `python3 tools/setup.py --run-tests` and the catalog validator. Verify the pinned Lean toolchain with the known-theorem and invalid-proof calibration in lean/README.md.
3. With owner approval, verify source access and add a small sourced catalog. Review exact target statements. Do not fabricate statuses or prizes.
4. Test Git read/write and queue behavior in a disposable deployment. Follow tasks/GOAL.md and tasks/RESEARCH_ROUND.md for a bounded run. Default to human-reviewed merges; see docs/DEPLOYMENT.md before enabling writes.
5. Keep frozen targets separate from candidate evidence. Record sources, reproducible commands, actual test outcomes and remaining gaps. Do not publish or spend money without explicit authorization.
