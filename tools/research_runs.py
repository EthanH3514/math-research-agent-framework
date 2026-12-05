"""List merged append-only candidate runs and proposed catalog updates; never execute research files."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
RUN = re.compile(r"[0-9]{8}t[0-9]{6}z-[0-9a-f]{8}")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--problem")
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    if args.problem and not ID.fullmatch(args.problem):
        parser.error("invalid problem ID")
    if args.limit < 1:
        parser.error("limit must be positive")
    shown = 0
    for path in sorted((ROOT / "reports/runs").glob("*/manifest.json"), reverse=True):
        run = path.parent.name
        if not RUN.fullmatch(run):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            ids = data["problem_ids"]
            if data.get("run_id") != run or data.get("kind") != "candidate_research" or data.get("ready_for_merge") is not True:
                continue
            if not isinstance(ids, list) or not all(isinstance(i, str) and ID.fullmatch(i) for i in ids):
                continue
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if args.problem and args.problem not in ids:
            continue
        print(f"{run}: candidate only; problems={','.join(ids) or '-'}")
        print("  " + str((path.parent / "report.md").relative_to(ROOT)))
        for identifier in ids:
            proposal = ROOT / "problems" / identifier / "runs" / run / "catalog-proposal.json"
            if proposal.is_file():
                print("  proposed catalog update: " + str(proposal.relative_to(ROOT)))
        shown += 1
        if shown >= args.limit:
            break
    if not shown:
        print("No matching merged candidate runs.")


if __name__ == "__main__":
    main()
