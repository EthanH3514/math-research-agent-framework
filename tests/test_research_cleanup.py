import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import research_cleanup as c

RUN = '20261202t010000z-abcdef12'
BRANCH = c.PREFIX + RUN
HEAD, BASE, MERGE, MASTER, QUEUE = [str(i) * 40 for i in range(1, 6)]
MP = f'reports/runs/{RUN}/manifest.json'
RP = f'reports/runs/{RUN}/report.md'
RECORD = {'run_id': RUN, 'status': 'RETIRED', 'action': 'finish', 'problem_id': 'example-gamma'}
MANIFEST = {'run_id': RUN, 'kind': 'candidate_research', 'ready_for_merge': True, 'problem_ids': ['example-gamma']}


def blob(path, n):
    return {'path': path, 'type': 'blob', 'mode': '100644', 'sha': str(n) * 40}


class FakeGitHub:
    owner = 'owner'
    base_branch = 'master'
    root = '/repos/owner/repo'
    token = 'test-token'

    def __init__(self):
        self.state = {'version': 1, 'problems': {}, 'retired': {RUN: copy.deepcopy(RECORD)}}
        self.pr = {'number': 3, 'state': 'closed', 'merged': True, 'merged_at': '2026-12-02T01:00:00Z', 'merge_commit_sha': MERGE, 'changed_files': 2,
                   'head': {'ref': BRANCH, 'sha': HEAD, 'repo': {'full_name': 'owner/repo'}},
                   'base': {'ref': 'master', 'repo': {'full_name': 'owner/repo'}}, 'user': {'login': 'owner'}}
        self.trees = {BASE: {'AGENTS.md': blob('AGENTS.md', 6)}, QUEUE: {'queue.json': blob('queue.json', 7)}}
        for ref in (HEAD, MERGE, MASTER):
            self.trees[ref] = {**copy.deepcopy(self.trees[BASE]), MP: blob(MP, 8), RP: blob(RP, 9)}
        self.open_pr = []
        self.live_head = HEAD
        self.ancestry = 'ahead'
        self.branches = [{'name': BRANCH, 'protected': False, 'commit': {'sha': HEAD}}, {'name': 'master', 'protected': False, 'commit': {'sha': MASTER}}, {'name': 'coordination/research-queue', 'protected': False, 'commit': {'sha': QUEUE}}]

    def get(self, path):
        if path == '/git/ref/heads/coordination/research-queue':
            return {'object': {'sha': QUEUE}}
        if path == '/git/ref/heads/' + BRANCH:
            return {'object': {'sha': self.live_head}}
        if path.startswith('/pulls?state=open'):
            return self.open_pr
        if path.startswith('/pulls?state=closed'):
            return [self.pr]
        if path == '/pulls/3':
            return self.pr
        if path == f'/compare/{MERGE}...{MASTER}?per_page=1':
            return {'status': self.ancestry, 'merge_base_commit': {'sha': MERGE}}
        if path == f'/compare/{BASE}...{HEAD}?per_page=1':
            return {'merge_base_commit': {'sha': BASE}}
        if path == '/git/commits/' + MERGE:
            return {'parents': [{'sha': BASE}]}
        if path == '/branches?per_page=100&page=1':
            return self.branches
        raise AssertionError(path)

    def master(self):
        return MASTER

    def tree(self, ref):
        return self.trees[ref]

    def blob(self, entry):
        return json.dumps(self.state if entry['path'] == 'queue.json' else MANIFEST)


class CleanupTests(unittest.TestCase):
    def check(self, gh):
        return c.check_branch(gh, BRANCH, HEAD, {'AGENTS.md': '6' * 40}, c.queue_state(gh))

    def test_exactly_archived_retired_branch(self):
        self.assertEqual(self.check(FakeGitHub()), 3)

    def test_main_default_branch_cleanup(self):
        gh = FakeGitHub(); gh.base_branch = 'main'; gh.pr['base']['ref'] = 'main'
        self.assertEqual(self.check(gh), 3)
        gh.pr['base']['ref'] = 'master'
        with self.assertRaises(c.CleanupHold):
            self.check(gh)

    def test_active_or_recovered_or_missing_retirement(self):
        for mode in ('active', 'recover', 'missing'):
            with self.subTest(mode=mode):
                gh = FakeGitHub()
                if mode == 'active':
                    gh.state['problems']['x'] = {'active': {'run_id': RUN}}
                elif mode == 'recover':
                    gh.state['retired'][RUN]['action'] = 'recover'
                else:
                    gh.state['retired'].clear()
                with self.assertRaises(c.CleanupHold): self.check(gh)

    def test_open_pr(self):
        gh = FakeGitHub(); gh.open_pr = [{'number': 8}]
        with self.assertRaises(c.CleanupHold): self.check(gh)

    def test_unmerged_or_mismatched_head(self):
        for field, value in (('merged', False), ('merge_commit_sha', '0' * 40)):
            gh = FakeGitHub(); gh.pr[field] = value
            if field == 'merge_commit_sha':
                gh.ancestry = 'diverged'
                gh.get = lambda path: {'status': 'diverged', 'merge_base_commit': {'sha': BASE}} if path.startswith('/compare/') else FakeGitHub.get(gh, path)
            with self.assertRaises(c.CleanupHold): self.check(gh)
        gh = FakeGitHub(); gh.pr['head']['sha'] = '0' * 40
        with self.assertRaises(c.CleanupHold): self.check(gh)

    def test_not_ancestor_or_policy_changed(self):
        gh = FakeGitHub(); gh.ancestry = 'diverged'
        with self.assertRaises(c.CleanupHold): self.check(gh)
        gh = FakeGitHub(); gh.trees[MASTER]['AGENTS.md']['sha'] = '0' * 40
        with self.assertRaises(c.CleanupHold): self.check(gh)

    def test_missing_or_changed_archived_data(self):
        for ref in (MERGE, MASTER):
            gh = FakeGitHub(); gh.trees[ref][RP]['sha'] = '0' * 40
            with self.assertRaises(c.CleanupHold): self.check(gh)
        gh = FakeGitHub(); del gh.trees[MASTER][RP]
        with self.assertRaises(c.CleanupHold): self.check(gh)

    def test_new_or_modified_branch_content(self):
        gh = FakeGitHub(); gh.trees[HEAD]['new.md'] = blob('new.md', 0)
        with self.assertRaises(c.CleanupHold): self.check(gh)
        gh = FakeGitHub(); gh.trees[HEAD]['AGENTS.md']['sha'] = '0' * 40
        with self.assertRaises(c.CleanupHold): self.check(gh)

    def test_live_head_changed(self):
        gh = FakeGitHub(); gh.live_head = '0' * 40
        with self.assertRaises(c.CleanupHold): self.check(gh)

    def test_dry_run_and_protected_refs(self):
        gh = FakeGitHub()
        with patch.object(c, 'delete_with_lease') as delete:
            self.assertIn('PASS (dry run)', c.sweep(gh, {'AGENTS.md': '6' * 40}, False, RuntimeError))
            delete.assert_not_called()
            self.assertIn('DELETED', c.sweep(gh, {'AGENTS.md': '6' * 40}, True, RuntimeError))
            delete.assert_called_once_with('https://github.com/owner/repo.git', BRANCH, HEAD, gh.token)
        for branch in ('master', 'coordination/research-queue', 'codex/research/not-a-run'):
            with self.assertRaises(c.CleanupHold): c.run_id(branch)

    def test_real_git_leased_deletion(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); repo = root / 'repo'; remote = root / 'remote.git'
            def git(*args):
                return subprocess.check_output(['git', *map(str, args)], cwd=repo if repo.exists() else root, stderr=subprocess.PIPE, text=True).strip()
            git('init', '--bare', remote); git('init', '-b', 'master', repo)
            git('config', 'user.name', 'Test'); git('config', 'user.email', 'test@example.invalid')
            git('commit', '--allow-empty', '-m', 'first'); first = git('rev-parse', 'HEAD')
            git('push', remote, 'HEAD:refs/heads/' + BRANCH)
            git('commit', '--allow-empty', '-m', 'second'); second = git('rev-parse', 'HEAD')
            git('push', remote, 'HEAD:refs/heads/' + BRANCH)
            import os
            old = Path.cwd()
            try:
                os.chdir(repo)
                with self.assertRaises(c.CleanupHold): c.delete_with_lease(str(remote), BRANCH, first)
                self.assertEqual(git('ls-remote', remote, 'refs/heads/' + BRANCH).split()[0], second)
                c.delete_with_lease(str(remote), BRANCH, second)
                self.assertEqual(git('ls-remote', remote, 'refs/heads/' + BRANCH), '')
            finally:
                os.chdir(old)


if __name__ == '__main__':
    unittest.main()
