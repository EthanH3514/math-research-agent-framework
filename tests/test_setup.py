import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from repository_defaults import branch_name, default_branch_from_symref
import setup as setup_tool


class DefaultBranchTests(unittest.TestCase):
    def test_symref_main_master_and_slash(self):
        for name in ("main", "master", "release/current"):
            self.assertEqual(default_branch_from_symref(
                "ref: refs/heads/" + name + "\tHEAD\n" + "a"*40 + "\tHEAD\n"), name)

    def test_fail_closed(self):
        for text in ("", "a"*40 + "\tHEAD\n",
                     "ref: refs/heads/main\tHEAD\nref: refs/heads/master\tHEAD\n"):
            with self.assertRaises(ValueError):
                default_branch_from_symref(text)
        for name in ("", "-bad", "a..b", "coordination/research-queue",
                     "codex/research/20260101t000000z-aaaaaaaa"):
            with self.assertRaises(ValueError):
                branch_name(name)


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        for folder in ("tools", "config", "catalog", ".codex", "examples"):
            shutil.copytree(ROOT / folder, self.repo / folder,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for p in (self.repo / "catalog").glob("*.json"):
            p.unlink()
        cfg = self.repo / "config/research.json"
        data = json.loads(cfg.read_text())
        data["limits"]["auto_merge"] = False
        cfg.write_text(json.dumps(data))
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("add", ".")
        self.git("commit", "-m", "fixture")
        self.git("init", "--bare", "--initial-branch=main", str(self.root / "remote.git"))
        self.git("remote", "add", "origin", str(self.root / "remote.git"))
        self.git("push", "origin", "main")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo,
                                       stderr=subprocess.PIPE, text=True).strip()

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", "tools/setup.py", *args],
                              cwd=self.repo, capture_output=True, text=True, timeout=30)

    def test_readonly_preflight(self):
        result = self.cli("--expect-branch", "main")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"default_branch": "main"', result.stdout)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("ls-remote", "--heads", "origin").count("\n"), 0)
        self.assertIn("refs/heads/main", self.git("ls-remote", "--heads", "origin"))
        self.assertNotEqual(self.cli("--expect-branch", "master").returncode, 0)
        self.assertEqual(self.cli("--offline").returncode, 0)

    def test_local_opt_in_idempotent_no_push(self):
        remote = self.git("ls-remote", "--heads", "origin")
        self.assertNotEqual(self.cli("--offline", "--enable-auto-merge").returncode, 0)
        for _ in range(2):
            result = self.cli("--enable-auto-merge")
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads((self.repo / "config/research.json").read_text())["limits"]["auto_merge"])
        self.assertEqual((self.repo / setup_tool.WORKFLOW).read_bytes(),
                         (self.repo / setup_tool.EXAMPLE).read_bytes())
        self.assertEqual(self.git("ls-remote", "--heads", "origin"), remote)

    def test_refuse_overwrite(self):
        path = self.repo / setup_tool.WORKFLOW
        path.parent.mkdir(parents=True)
        path.write_text("different workflow\n")
        self.assertNotEqual(self.cli("--enable-auto-merge").returncode, 0)
        self.assertEqual(path.read_text(), "different workflow\n")
        self.assertFalse(json.loads((self.repo / "config/research.json").read_text())["limits"]["auto_merge"])


if __name__ == "__main__":
    unittest.main()
