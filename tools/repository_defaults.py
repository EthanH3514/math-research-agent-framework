"""Resolve the actual deployment default branch; never guess master or main."""
import subprocess

QUEUE_BRANCH = "coordination/research-queue"


def branch_name(value):
    """Validate a branch usable as a trusted research base."""
    if (not isinstance(value, str) or not value or value.startswith("-")
            or value == QUEUE_BRANCH or value.startswith("codex/research/")):
        raise ValueError("invalid or reserved default branch")
    result = subprocess.run(["git", "check-ref-format", "refs/heads/" + value],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=10)
    if result.returncode:
        raise ValueError("invalid default branch ref")
    return value


def default_branch_from_symref(text):
    """Parse git ls-remote --symref origin HEAD, failing closed."""
    prefix = "ref: refs/heads/"
    names = [line[len(prefix):-len("\tHEAD")] for line in text.splitlines()
             if line.startswith(prefix) and line.endswith("\tHEAD")]
    if len(names) != 1:
        raise ValueError("origin HEAD has no unique symbolic default branch; configure the remote default branch first")
    return branch_name(names[0])
