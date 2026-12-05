"""Trusted, fail-closed auto-merger for append-only candidate research records."""
import argparse
import ast
import base64
import json
import os
from pathlib import PurePosixPath, Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import quote

from catalog import validate as validate_catalog
import research_cleanup
from repository_defaults import branch_name

RUN = re.compile(r"[0-9]{8}t[0-9]{6}z-[0-9a-f]{8}")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SHA = re.compile(r"[0-9a-f]{40}")
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")
SUFFIXES = {".md", ".txt", ".json", ".jsonl", ".csv", ".py", ".lean", ".sage", ".tex", ".cpp", ".h"}
CANDIDATE_STATUSES = {"DISCOVERED", "SCREENED", "EXPLORING", "PROMISING", "FORMALIZING", "PARKED"}
MAX_FILES, MAX_BLOB, MAX_TOTAL = 100, 256 * 1024, 2 * 1024 * 1024
TRUSTED = (".github/workflows/research-merge.yml", "tools/research_merge.py", "tools/catalog.py", "tests/test_research_merge.py", "tools/research_cleanup.py", "tests/test_research_cleanup.py", "tools/repository_defaults.py", "config/research.json", "AGENTS.md")


class Hold(Exception):
    """A PR or API response does not meet the automatic-merge policy."""


def require(condition, reason):
    if not condition:
        raise Hold(reason)


def unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key] = value
    return out


def reject_constant(_):
    raise ValueError("non-finite JSON number")


def parse_json(text):
    try:
        return json.loads(text, object_pairs_hook=unique_pairs, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise Hold("invalid or noncanonical JSON") from None


def manifest_ids(data, run):
    require(isinstance(data, dict), "manifest must be an object")
    require(set(data) == {"schema_version", "run_id", "kind", "ready_for_merge", "problem_ids", "base_commit"}, "manifest fields differ from schema")
    require(type(data["schema_version"]) is int and data["schema_version"] == 1, "unsupported manifest version")
    require(data["run_id"] == run and data["kind"] == "candidate_research" and data["ready_for_merge"] is True, "run not explicitly finished as candidate research")
    require(isinstance(data["base_commit"], str) and SHA.fullmatch(data["base_commit"]), "invalid base commit metadata")
    ids = data["problem_ids"]
    require(isinstance(ids, list) and len(ids) <= 30 and all(isinstance(x, str) and ID.fullmatch(x) for x in ids), "invalid problem ID list")
    require(len(set(ids)) == len(ids), "duplicate problem ID")
    return set(ids)


def path_kind(path, run, ids):
    parts = path.split("/")
    require(len(path) <= 300 and all(PART.fullmatch(x) and ".." not in x for x in parts), "unsafe path")
    require(all(x.lower() not in {"agents.md", "verified", "__init__.py", "conftest.py"} for x in parts), "reserved file or directory")
    if parts == ["reports", "runs", run, "manifest.json"]:
        return "manifest", None
    if parts == ["reports", "runs", run, "report.md"]:
        return "report", None
    if len(parts) == 2 and parts[0] == "catalog" and parts[1].endswith(".json") and parts[1][:-5] in ids:
        return "catalog", parts[1][:-5]
    if len(parts) >= 5 and parts[0] == "problems" and parts[1] in ids and parts[2:4] == ["runs", run]:
        require(PurePosixPath(path).suffix.lower() in SUFFIXES, "unsupported candidate file type")
        if parts[4:] == ["catalog-proposal.json"]:
            return "proposal", parts[1]
        return "candidate", parts[1]
    raise Hold("path outside append-only allowlist")


def validate_text(path, text, kind, identifier):
    require("\x00" not in text, "non-text blob")
    if kind == "report":
        require(bool(text.strip()), "empty research report")
    if kind in {"catalog", "proposal"}:
        data = parse_json(text)
        require(isinstance(data, dict) and data.get("id") == identifier, "catalog ID mismatch")
        require(isinstance(data.get("status"), str) and data["status"] in CANDIDATE_STATUSES, "authoritative status requires human review")
        require(not validate_catalog(data, identifier + ".json"), "catalog schema validation failed")
    elif PurePosixPath(path).suffix.lower() == ".json":
        parse_json(text)
    elif PurePosixPath(path).suffix.lower() == ".jsonl":
        for line in text.splitlines():
            if line.strip():
                parse_json(line)
    elif PurePosixPath(path).suffix.lower() == ".py":
        try:
            ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            raise Hold("candidate Python syntax check failed") from None


def pinned_diff(merge_tree, head_tree):
    """Compare immutable trees; do not trust a moving PR file listing."""
    old = {p: x for p, x in merge_tree.items() if x.get("type") != "tree"}
    new = {p: x for p, x in head_tree.items() if x.get("type") != "tree"}
    files = []
    for path in sorted(old.keys() | new.keys()):
        a, b = old.get(path), new.get(path)
        if a == b:
            continue
        status = "added" if a is None else "removed" if b is None else "modified"
        files.append({"filename": path, "status": status, "sha": (b or a)["sha"]})
    return files


def validate_pr_files(files, head_tree, base_tree, run, load):
    require(0 < len(files) <= MAX_FILES, "file count outside limits")
    by_path = {}
    total = 0
    for item in files:
        path = item.get("filename")
        require(isinstance(path, str) and path not in by_path, "missing or duplicate filename")
        require(item.get("status") == "added", "modification, rename or deletion requires review")
        entry = head_tree.get(path, {})
        require(entry.get("mode") == "100644" and entry.get("type") == "blob" and entry.get("sha") == item.get("sha") and isinstance(entry.get("sha"), str) and SHA.fullmatch(entry["sha"]), "non-regular file or blob mismatch")
        size = entry.get("size")
        require(type(size) is int and 0 <= size <= MAX_BLOB, "blob size outside limit")
        total += size
        require(total <= MAX_TOTAL, "total size outside limit")
        require(path not in base_tree, "path already exists on current base")
        parents = PurePosixPath(path).parents
        require(all(str(p) not in base_tree or base_tree[str(p)].get("type") == "tree" for p in parents), "base path collision")
        by_path[path] = entry
    prefix = f"reports/runs/{run}"
    mp, rp = prefix + "/manifest.json", prefix + "/report.md"
    require(mp in by_path and rp in by_path, "missing completion manifest or report")
    require(prefix not in base_tree, "run already exists on base")
    ids = manifest_ids(parse_json(load(by_path[mp])), run)
    for identifier in ids:
        require(f"problems/{identifier}/runs/{run}" not in base_tree, "problem run already exists on base")
    for path, entry in by_path.items():
        kind, identifier = path_kind(path, run, ids)
        validate_text(path, load(entry), kind, identifier)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class GitHub:
    def __init__(self, repo, token):
        require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo), "invalid repository")
        self.root = "/repos/" + repo
        self.owner = repo.split("/")[0].lower()
        self.token = token
        self.opener = build_opener(NoRedirect())
        self.base_branch = self.current_default_branch()

    def current_default_branch(self):
        try:
            return branch_name(self.get("")["default_branch"])
        except (KeyError, TypeError, ValueError) as exc:
            raise Hold("invalid or unavailable repository default branch") from None

    def call(self, path, method="GET", data=None):
        req = Request("https://api.github.com" + path, data=None if data is None else json.dumps(data).encode(), method=method, headers={"Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json", "Content-Type": "application/json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "research-record-merger"})
        try:
            with self.opener.open(req, timeout=20) as res:
                raw = res.read(8 * 1024 * 1024 + 1)
                require(len(raw) <= 8 * 1024 * 1024, "API response too large")
                return json.loads(raw)
        except HTTPError as e:
            raise Hold(f"GitHub API HTTP {e.code}") from None
        except (URLError, TimeoutError, ValueError):
            raise Hold("GitHub API unavailable or invalid response") from None

    def get(self, path):
        return self.call(self.root + path)

    def tree(self, commit):
        require(isinstance(commit, str) and SHA.fullmatch(commit), "invalid commit SHA")
        tree = self.get(f"/git/commits/{commit}")["tree"]["sha"]
        require(isinstance(tree, str) and SHA.fullmatch(tree), "invalid tree SHA")
        data = self.get(f"/git/trees/{tree}?recursive=1")
        require(data.get("truncated") is False, "tree response incomplete")
        return {x["path"]: x for x in data["tree"]}

    def blob(self, entry):
        obj = self.get("/git/blobs/" + entry["sha"])
        require(obj.get("encoding") == "base64" and obj.get("sha") == entry["sha"] and obj.get("size") == entry["size"], "blob metadata mismatch")
        try:
            raw = base64.b64decode("".join(obj["content"].split()), validate=True)
            require(len(raw) == entry["size"], "blob size mismatch")
            return raw.decode("utf-8")
        except (ValueError, UnicodeError):
            raise Hold("invalid UTF-8 blob") from None

    def master(self):
        """Legacy method name; always read the actual trusted default branch."""
        require(self.current_default_branch() == self.base_branch, "default branch changed; start a fresh workflow")
        return self.get("/git/ref/heads/" + quote(self.base_branch, safe="/"))["object"]["sha"]

    def queue(self):
        prs = []
        for page in range(1, 11):
            batch = self.get(f"/pulls?state=open&base={quote(self.base_branch, safe='')}&per_page=100&page={page}")
            require(isinstance(batch, list), "unexpected PR listing")
            prs.extend(batch)
            if len(batch) < 100:
                break
        return sorted(prs, key=lambda p: p["number"])


def eligible(pr, owner, base_branch):
    require(pr["state"] == "open" and pr["base"]["ref"] == base_branch, "PR not open against the default branch")
    require(pr["head"].get("repo") and pr["head"]["repo"]["id"] == pr["base"]["repo"]["id"], "external or deleted head repository")
    require(pr["user"]["login"].lower() == owner, "PR author not repository owner")
    branch = pr["head"]["ref"]
    prefix = "codex/research/"
    require(branch.startswith(prefix) and RUN.fullmatch(branch[len(prefix):]), "not a completed research branch")
    return branch[len(prefix):]


def trusted_blobs():
    return {p: subprocess.check_output(["git", "rev-parse", "HEAD:" + p], text=True).strip() for p in TRUSTED}


def process(gh, number, trusted, apply):
    pr = gh.get(f"/pulls/{number}")
    run = eligible(pr, gh.owner, gh.base_branch)
    head, base = pr["head"]["sha"], gh.master()
    count = pr.get("changed_files")
    require(type(count) is int and 0 < count <= MAX_FILES, "too many or no changed files")
    require(isinstance(head, str) and SHA.fullmatch(head) and isinstance(base, str) and SHA.fullmatch(base), "invalid PR commit")
    base_tree = gh.tree(base)
    require(all(base_tree.get(p, {}).get("sha") == sha for p, sha in trusted.items()), "trusted policy changed; start a fresh workflow")
    merge_base = gh.get(f"/compare/{base}...{head}?per_page=1")["merge_base_commit"]["sha"]
    head_tree = gh.tree(head)
    files = pinned_diff(base_tree if merge_base == base else gh.tree(merge_base), head_tree)
    require(len(files) == count, "PR change count disagrees with pinned diff")
    validate_pr_files(files, head_tree, base_tree, run, gh.blob)
    current = gh.get(f"/pulls/{number}")
    require(eligible(current, gh.owner, gh.base_branch) == run and current["head"]["sha"] == head and gh.master() == base, "head or base changed during check")
    if not apply:
        return "PASS (dry run; no write)"
    if current.get("draft"):
        result = gh.call("/graphql", "POST", {"query": "mutation($id: ID!) { markPullRequestReadyForReview(input:{pullRequestId:$id}) { pullRequest { isDraft } } }", "variables": {"id": current["node_id"]}})
        require(not result.get("errors") and result.get("data", {}).get("markPullRequestReadyForReview", {}).get("pullRequest", {}).get("isDraft") is False, "draft promotion failed; mark ready manually")
        for _ in range(3):
            current = gh.get(f"/pulls/{number}")
            if current.get("mergeable") is True and current.get("mergeable_state") == "clean":
                break
            time.sleep(2)
    require(eligible(current, gh.owner, gh.base_branch) == run and current["head"]["sha"] == head and gh.master() == base, "head or base changed before merge")
    require(current.get("draft") is False and current.get("mergeable") is True and current.get("mergeable_state") == "clean", "not clean/ready; retry or review")
    result = gh.call(gh.root + f"/pulls/{number}/merge", "PUT", {"sha": head, "merge_method": "squash", "commit_title": "Research record " + run})
    require(result.get("merged") is True, "GitHub did not merge the PR")
    return "MERGED (candidate record only)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    gh = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"])
    trusted = trusted_blobs()
    base_tree = gh.tree(gh.master())
    require(all(base_tree.get(p, {}).get("sha") == v for p, v in trusted.items()),
            "trusted policy changed; start a fresh workflow")
    if args.apply:
        cfg = parse_json(gh.blob(base_tree["config/research.json"]))
        require(cfg.get("limits", {}).get("auto_merge") is True,
                "automatic writes disabled in trusted config; review deployment setup")
    rows = []
    inspected = 0
    priority = os.getenv("PR_NUMBER", "")
    for pr in sorted(gh.queue(), key=lambda p: (str(p["number"]) != priority, p["number"])):
        try:
            eligible(pr, gh.owner, gh.base_branch)
        except Hold:
            continue
        number = pr["number"]
        if inspected >= 20:
            break
        inspected += 1
        try:
            outcome = process(gh, number, trusted, args.apply)
        except Hold as exc:
            outcome = "HELD: " + str(exc)
        except (KeyError, TypeError, AttributeError, RecursionError):
            outcome = "HELD: malformed API or candidate data"
        print(f"PR #{number}: {outcome}", flush=True)
        rows.append(f"- #{number}: {outcome}")
        if outcome.startswith("MERGED"):
            time.sleep(1)
    summary = "## Candidate research merge queue\n\n" + ("\n".join(rows) if rows else "No eligible research PRs.") + "\n"
    # Cleanup is separate from merge success; active runs remain untouched until finish.
    summary += research_cleanup.sweep(gh, trusted, args.apply, Hold)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as f:
            f.write(summary)
    print(summary, flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Hold, KeyError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print("Merge queue stopped safely: " + (str(exc) if isinstance(exc, Hold) else type(exc).__name__), file=sys.stderr)
        sys.exit(1)
