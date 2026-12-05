"""Fail-closed cleanup of retired, fully archived research branches."""
import base64
import json
import os
import re
import subprocess
import time
from urllib.parse import quote

RUN = re.compile(r"[0-9]{8}t[0-9]{6}z-[0-9a-f]{8}")
SHA = re.compile(r"[0-9a-f]{40}")
PREFIX = "codex/research/"
MAX_INSPECT = 20
MAX_SECONDS = 120


class CleanupHold(Exception):
    pass


def need(ok, reason):
    if not ok:
        raise CleanupHold(reason)


def sha(value):
    need(isinstance(value, str) and SHA.fullmatch(value), "invalid SHA")
    return value


def run_id(branch):
    need(isinstance(branch, str) and branch.startswith(PREFIX) and RUN.fullmatch(branch[len(PREFIX):]), "not a research branch")
    return branch[len(PREFIX):]


def queue_state(gh):
    tip = sha(gh.get("/git/ref/heads/coordination/research-queue")["object"]["sha"])
    tree = gh.tree(tip)
    entry = tree.get("queue.json", {})
    need(set(tree) == {"queue.json"} and entry.get("type") == "blob" and entry.get("mode") == "100644", "unexpected queue tree")
    state = json.loads(gh.blob(entry))
    need(state.get("version") == 1 and isinstance(state.get("problems"), dict) and isinstance(state.get("retired"), dict), "invalid queue state")
    for record in state["problems"].values():
        active = record["active"]
        need(active is None or (isinstance(active, dict) and isinstance(active.get("run_id"), str)), "invalid active claim")
    return state


def retired(state, run):
    if any(e["active"] is not None and e["active"]["run_id"] == run for e in state["problems"].values()):
        return None
    record = state["retired"].get(run)
    if isinstance(record, dict) and record.get("run_id") == run and record.get("status") == "RETIRED" and record.get("action") == "finish":
        return record
    return None


def leaves(tree):
    return {path: (e.get("type"), e.get("mode"), e.get("sha")) for path, e in tree.items() if e.get("type") != "tree"}


def added_files(old, new):
    a, b = leaves(old), leaves(new)
    need(all(b.get(path) == value for path, value in a.items()), "head has modified or removed existing files")
    return {path: value for path, value in b.items() if path not in a}


def no_open_pr(gh, branch):
    encoded = quote(branch, safe="")
    head = quote(gh.owner + ":" + branch, safe="")
    for query in ("head=" + head, "base=" + encoded):
        result = gh.get("/pulls?state=open&per_page=1&" + query)
        need(isinstance(result, list) and not result, "branch has an open PR as head or base")


def merged_pr(gh, branch, head):
    result = gh.get("/pulls?state=closed&base=" + quote(gh.base_branch, safe="") + "&per_page=100&head=" + quote(gh.owner + ":" + branch, safe=""))
    need(isinstance(result, list) and len(result) < 100, "closed PR listing incomplete")
    matches = [p for p in result if p.get("head", {}).get("ref") == branch and p.get("head", {}).get("sha") == head and p.get("merged_at")]
    need(len(matches) == 1, "no unique merged PR with matching head")
    number = matches[0]["number"]
    need(type(number) is int and number > 0, "invalid PR number")
    pr = gh.get(f"/pulls/{number}")
    repo = gh.root[len("/repos/"):].lower()
    need(pr.get("state") == "closed" and pr.get("merged") is True and pr.get("merged_at") and pr["head"]["ref"] == branch and pr["head"]["sha"] == head and pr["base"]["ref"] == gh.base_branch, "PR no longer matches merged head")
    need(pr["head"]["repo"]["full_name"].lower() == repo and pr["base"]["repo"]["full_name"].lower() == repo and pr["user"]["login"].lower() == gh.owner, "PR not owned by this repository")
    return pr


def compare(gh, older, newer):
    return gh.get(f"/compare/{sha(older)}...{sha(newer)}?per_page=1")


def check_branch(gh, branch, head, trusted, state):
    run = run_id(branch)
    need(branch != gh.base_branch, "never delete the default branch")
    sha(head)
    record = retired(state, run)
    need(record is not None, "run has not finished and retired")
    no_open_pr(gh, branch)
    pr = merged_pr(gh, branch, head)
    merge = sha(pr["merge_commit_sha"])
    master = sha(gh.master())
    master_tree = gh.tree(master)
    need(all(master_tree.get(p, {}).get("sha") == v for p, v in trusted.items()), "trusted policy changed")
    ancestry = compare(gh, merge, master)
    need(ancestry.get("status") in ("ahead", "identical") and ancestry["merge_base_commit"]["sha"] == merge, "merge commit not on default branch")
    parents = gh.get("/git/commits/" + merge)["parents"]
    need(len(parents) == 1, "not a squash merge; manual review")
    parent = sha(parents[0]["sha"])
    common = sha(compare(gh, parent, head)["merge_base_commit"]["sha"])
    head_tree = gh.tree(head)
    changes = added_files(gh.tree(common), head_tree)
    count = pr.get("changed_files")
    need(type(count) is int and 0 < count <= 100 and len(changes) == count, "changed file count mismatch")
    merged = added_files(gh.tree(parent), gh.tree(merge))
    need(changes == merged, "squash commit does not exactly preserve branch additions")
    current = leaves(master_tree)
    need(all(current.get(p) == v for p, v in changes.items()), "research files missing or changed on default branch")
    prefix = f"reports/runs/{run}/"
    need(prefix + "manifest.json" in changes and prefix + "report.md" in changes, "missing archived report or manifest")
    manifest = json.loads(gh.blob(head_tree[prefix + "manifest.json"]))
    need(manifest.get("run_id") == run and manifest.get("kind") == "candidate_research" and manifest.get("ready_for_merge") is True and record.get("problem_id") in manifest.get("problem_ids", []), "manifest/retirement mismatch")
    # Recheck the live refs and claims immediately before the leased deletion.
    need(retired(queue_state(gh), run) == record, "queue ownership changed")
    no_open_pr(gh, branch)
    need(gh.master() == master, "default branch changed during cleanup check")
    need(gh.get("/git/ref/heads/" + branch)["object"]["sha"] == head, "branch head changed")
    return pr["number"]


def delete_with_lease(remote, branch, head, token=None):
    run_id(branch)
    sha(head)
    ref = "refs/heads/" + branch
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_TRACE", "GIT_CONFIG_")) and k != "GIT_CURL_VERBOSE"}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    config = [("credential.helper", ""), ("http.followRedirects", "false")]
    if token is not None:
        need(re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git", remote), "invalid GitHub remote")
        # No token in the URL, command arguments or logs. Do not print Git stderr.
        auth = base64.b64encode(("x-access-token:" + token).encode()).decode("ascii")
        config.extend([("http.https://github.com/.extraheader", ""), ("http.https://github.com/.extraheader", "AUTHORIZATION: basic " + auth)])
    env["GIT_CONFIG_COUNT"] = str(len(config))
    for i, (key, value) in enumerate(config):
        env[f"GIT_CONFIG_KEY_{i}"] = key
        env[f"GIT_CONFIG_VALUE_{i}"] = value
    try:
        result = subprocess.run(["git", "push", "--porcelain", "--no-verify", "--force-with-lease=" + ref + ":" + head, remote, ":" + ref], env=env, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        raise CleanupHold("leased deletion unavailable or outcome uncertain; recheck next scan") from None
    need(result.returncode == 0, "leased deletion refused (head changed, protection, or permission)")


def sweep(gh, trusted, apply, api_error):
    """Bounded, independent cleanup pass; failed cleanup never undoes a merge."""
    rows = []
    started = time.monotonic()
    errors = (CleanupHold, api_error, KeyError, TypeError, ValueError, AttributeError)
    try:
        state = queue_state(gh)
        branches = []
        for page in range(1, 11):
            batch = gh.get(f"/branches?per_page=100&page={page}")
            need(isinstance(batch, list), "invalid branch list")
            branches.extend(batch)
            if len(batch) < 100:
                break
        candidates = []
        for b in branches:
            try:
                run = run_id(b["name"])
                if b.get("protected") is False and retired(state, run):
                    candidates.append((b["name"], sha(b["commit"]["sha"])))
            except (CleanupHold, KeyError, TypeError):
                continue
        candidates.sort()
        # Rotate so permanently held old branches cannot starve later candidates.
        if candidates:
            offset = int(time.time() // 60) % len(candidates)
            candidates = candidates[offset:] + candidates[:offset]
        for branch, head in candidates[:MAX_INSPECT]:
            if time.monotonic() - started >= MAX_SECONDS:
                break
            try:
                number = check_branch(gh, branch, head, trusted, state)
                if apply:
                    remote = "https://github.com/" + gh.root[len("/repos/"):] + ".git"
                    delete_with_lease(remote, branch, head, gh.token)
                outcome = ("DELETED" if apply else "PASS (dry run)") + f" after PR #{number}"
            except errors as exc:
                outcome = "HELD: " + (str(exc) if isinstance(exc, (CleanupHold, api_error)) else "invalid or unavailable evidence")
            line = f"- {branch}: {outcome}"
            print(line, flush=True)
            rows.append(line)
    except errors as exc:
        rows.append("- Cleanup skipped: " + (str(exc) if isinstance(exc, (CleanupHold, api_error)) else "invalid or unavailable evidence"))
    return "\n## Retired research branch cleanup\n\n" + ("\n".join(rows) if rows else "No eligible retired research branches.") + "\n"
