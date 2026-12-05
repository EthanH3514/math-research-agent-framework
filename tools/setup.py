"""Read-only deployment preflight; explicitly opt in to local automation setup."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or newer is required")
import tomllib

from catalog import read_catalog, read_weights
from research_queue import Git, Blocked, validate_config
from repository_defaults import branch_name

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = Path(".github/workflows/research-merge.yml")
EXAMPLE = Path("examples/research-merge.active.yml")
CONFIG = Path("config/research.json")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def inspect(root, offline=False, expected=None):
    git = Git(root)
    if git.call("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        raise ValueError("run inside a Git working tree")
    validate_config(load_json(root / "config/scheduler.json"))
    research = load_json(root / CONFIG)
    read_weights(root / CONFIG)
    records = read_catalog(root / "catalog")
    roles = tomllib.loads((root / ".codex/config.toml").read_text(encoding="utf-8"))
    if type(research.get("limits", {}).get("auto_merge")) is not bool:
        raise ValueError("config/research.json requires a boolean limits.auto_merge")
    branch = None
    if expected is not None:
        expected = branch_name(expected)
    if not offline:
        branch = git.default_ref()[len("refs/heads/"):]
        if expected is not None and branch != expected:
            raise ValueError("origin default branch does not match --expect-branch")
    return {
        "default_branch": branch,
        "catalog_records": len(records),
        "automatic_write_config": research["limits"]["auto_merge"],
        "write_workflow_installed": (root / WORKFLOW).is_file(),
        "requested_model": roles.get("model"),
        "local_tools": {name: shutil.which(name) is not None
                        for name in ("codex", "lean", "lake")},
        "remote_checked": not offline,
    }


def enable(root):
    """Modify only local reviewed configuration; never commit or push."""
    cfg_path = root / CONFIG
    workflow_path = root / WORKFLOW
    example_path = root / EXAMPLE
    for p in (cfg_path, workflow_path, example_path):
        if p.is_symlink() or any(a.is_symlink() for a in p.parents if a != root and root in a.parents):
            raise ValueError("refusing symlinked automation paths")
    example = example_path.read_text(encoding="utf-8")
    if workflow_path.exists() and workflow_path.read_text(encoding="utf-8") != example:
        raise ValueError("different automation workflow already exists; review manually")
    cfg = load_json(cfg_path)
    if type(cfg.get("limits", {}).get("auto_merge")) is not bool:
        raise ValueError("missing boolean auto_merge setting")
    workflow_path.parent.mkdir(parents=True, exist_ok=True)
    if not workflow_path.exists():
        # Install first. A partially completed install remains blocked by the flag.
        with workflow_path.open("x", encoding="utf-8") as f:
            f.write(example)
    if cfg["limits"]["auto_merge"] is not True:
        cfg["limits"]["auto_merge"] = True
        # Keep other configuration intact; atomic replacement avoids partial JSON.
        import tempfile
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                             dir=cfg_path.parent, delete=False) as f:
                temp = Path(f.name)
                f.write(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
            temp.chmod(cfg_path.stat().st_mode & 0o777)
            temp.replace(cfg_path)
        finally:
            if temp is not None and temp.exists():
                temp.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="local checks only; no Git remote lookup")
    parser.add_argument("--expect-branch", help="assert the remote default branch, e.g. main")
    parser.add_argument("--run-tests", action="store_true", help="run the trusted Python test suite")
    parser.add_argument("--enable-auto-merge", action="store_true",
                        help="explicitly install the write-enabled workflow and set its local opt-in flag")
    args = parser.parse_args()
    if args.offline and (args.enable_auto_merge or args.expect_branch):
        parser.error("remote verification is required for this option")
    try:
        result = inspect(ROOT, args.offline, args.expect_branch)
        print(json.dumps(result, indent=2), flush=True)
        if args.run_tests:
            subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s",
                            "tests", "-p", "test_*.py"], cwd=ROOT, check=True)
        if args.enable_auto_merge:
            enable(ROOT)
            print("Local opt-in files prepared. Review the diff, submit a separate PR, and test dry-run before using automation.")
        else:
            print("Preflight only: no configuration, task claims, commits, or remote state changed.")
        print("Model/runtime availability and Git write permission are not certified by these checks.")
        return 0
    except (Blocked, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        print("SETUP_BLOCKED: " + (str(exc) if isinstance(exc, (Blocked, ValueError)) and
              not isinstance(exc, (json.JSONDecodeError, tomllib.TOMLDecodeError)) else type(exc).__name__), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
