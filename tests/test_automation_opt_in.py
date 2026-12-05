import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import research_merge as merger


class AutomationOptInTests(unittest.TestCase):
    def invoke(self, flag, apply, trusted=True):
        gh = Mock()
        gh.master.return_value = "a"*40
        gh.tree.return_value = {"config/research.json": {"sha": "b"*40 if trusted else "c"*40}}
        gh.blob.return_value = json.dumps({"limits": {"auto_merge": flag}})
        gh.queue.return_value = []
        argv = ["research_merge.py"] + (["--apply"] if apply else [])
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "test-token"}), \
                patch.object(sys, "argv", argv), \
                patch.object(merger, "GitHub", return_value=gh), \
                patch.object(merger, "trusted_blobs", return_value={"config/research.json": "b"*40}), \
                patch.object(merger.research_cleanup, "sweep", return_value="") as cleanup:
            if not trusted or (apply and flag is not True):
                with self.assertRaises(merger.Hold):
                    merger.main()
                gh.queue.assert_not_called()
                cleanup.assert_not_called()
            else:
                merger.main()
                cleanup.assert_called_once_with(gh, {"config/research.json": "b"*40}, apply, merger.Hold)

    def test_flag_false_blocks_apply_before_queue_or_cleanup(self):
        for value in (False, None, "true"):
            with self.subTest(value=value):
                self.invoke(value, True)

    def test_flag_false_permits_dry_run(self):
        self.invoke(False, False)

    def test_explicit_true_permits_apply(self):
        self.invoke(True, True)

    def test_changed_trusted_configuration_blocks_apply(self):
        self.invoke(True, True, trusted=False)


if __name__ == "__main__":
    unittest.main()
