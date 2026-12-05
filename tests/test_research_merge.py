import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import research_merge as m
# Include cleanup tests in the existing trusted workflow's test pattern.
from test_research_cleanup import CleanupTests

RUN = "20261202t010000z-abcdef12"
PREFIX = f"reports/runs/{RUN}"
PROBLEM = f"problems/example-gamma/runs/{RUN}"
MANIFEST = dict(schema_version=1, run_id=RUN, kind="candidate_research", ready_for_merge=True, problem_ids=["example-gamma"], base_commit="a"*40)


class PolicyTests(unittest.TestCase):
    def validate(self, extra=None, manifest=None, change=None, base=None):
        data = {PREFIX + "/manifest.json": json.dumps(MANIFEST if manifest is None else manifest), PREFIX + "/report.md": "Candidate findings only", **(extra or {})}
        entries = {p: dict(path=p, type="blob", mode="100644", sha=f"{i+1:040x}", size=len(v.encode())) for i, (p, v) in enumerate(data.items())}
        files = m.pinned_diff({}, entries)
        if change:
            change(files, entries)
        return m.validate_pr_files(files, entries, base or {}, RUN, lambda e: data[e["path"]])

    def test_good_candidate(self):
        self.validate({PROBLEM + "/proof.lean": "-- not run", PROBLEM + "/experiment.py": "raise RuntimeError('must never execute')"})

    def test_bad_paths(self):
        for p in ("AGENTS.md", "lean/verify.py", ".github/workflows/evil.yml", "problems/example-gamma/progress.md", PROBLEM + "/AGENTS.md", PROBLEM + "/verified/claim.md", "problems/example-other/runs/" + RUN + "/proof.md"):
            with self.subTest(p=p), self.assertRaises(m.Hold):
                self.validate({p: "blocked"})

    def test_incomplete(self):
        with self.assertRaises(m.Hold):
            self.validate(manifest={**MANIFEST, "ready_for_merge": False})

    def test_existing_path(self):
        with self.assertRaises(m.Hold):
            self.validate(base={PREFIX: {"type": "tree"}})

    def test_symlink(self):
        with self.assertRaises(m.Hold):
            self.validate({PROBLEM + "/link.txt": "target"}, change=lambda f,e: e[PROBLEM+"/link.txt"].update(mode="120000"))

    def test_modification(self):
        with self.assertRaises(m.Hold):
            self.validate(change=lambda f,e: f[0].update(status="modified"))

    def test_pinned_diff_sees_deletion_and_mode_change(self):
        old = {"a": {"sha": "1", "type": "blob", "mode": "100644"}, "b": {"sha":"2", "type":"blob", "mode":"100644"}}
        new = {"b": {**old["b"], "mode":"100755"}}
        self.assertEqual([x["status"] for x in m.pinned_diff(old,new)], ["removed", "modified"])

    def test_bad_json_and_python(self):
        for name, content in [("bad.json", '{"a":1,"a":2}'), ("bad.py", "def invalid(:")]:
            with self.assertRaises(m.Hold):
                self.validate({PROBLEM + "/" + name: content})

    def test_official_status_rejected_even_if_schema_valid(self):
        with patch.object(m, "validate_catalog", return_value=[]), self.assertRaises(m.Hold):
            self.validate({"catalog/example-gamma.json": '{"id":"example-gamma","status":"VERIFIED"}'})

    def test_catalog_uses_base_validator(self):
        with patch.object(m, "validate_catalog", return_value=["schema error"]), self.assertRaises(m.Hold):
            self.validate({"catalog/example-gamma.json": '{"id":"example-gamma","status":"SCREENED"}'})

    def test_same_repo_owner_and_branch(self):
        p = {"state":"open", "base":{"ref":"master","repo":{"id":1}}, "head":{"ref":"codex/research/"+RUN,"repo":{"id":1}}, "user":{"login":"Owner"}}
        self.assertEqual(m.eligible(p,"owner","master"), RUN)
        p["base"]["ref"] = "main"
        self.assertEqual(m.eligible(p,"owner","main"), RUN)
        with self.assertRaises(m.Hold):
            m.eligible(p,"owner","master")
        p["base"]["ref"] = "master"
        p["head"]["repo"]["id"] = 2
        with self.assertRaises(m.Hold):
            m.eligible(p,"owner","master")

    def test_actual_default_branch_used_in_api(self):
        with patch.object(m.GitHub, "get") as get:
            get.side_effect = lambda path: ({"default_branch": "main"} if not path else
                {"object": {"sha": "a"*40}} if path == "/git/ref/heads/main" else
                [] if path == "/pulls?state=open&base=main&per_page=100&page=1" else
                self.fail(path))
            gh = m.GitHub("owner/repo", "test-token")
            self.assertEqual(gh.base_branch, "main")
            self.assertEqual(gh.master(), "a"*40)
            self.assertEqual(gh.queue(), [])
            get.side_effect = None
            get.return_value = {"default_branch": "other"}
            with self.assertRaises(m.Hold):
                gh.master()


if __name__ == "__main__":
    unittest.main()
