import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import research_queue as q

R1 = '20261202t010000z-abcdef12'
R2 = '20261202t010001z-abcdef13'
R3 = '20261202t010002z-abcdef14'
BASE = 'a' * 40
SCORES = {'example-beta': 0.9, 'example-gamma': 0.8}
CFG = {'max_no_progress': 3}


def state():
    return {'version': 1, 'problems': {}, 'retired': {}}


def claim(s, worker, run, problem=None, scout=False):
    return q.claim(s, SCORES, worker, run, problem, scout, 7200, BASE, 100)


def args(action, worker='worker-a', run=R1, generation=1, confirm=False):
    return SimpleNamespace(action=action, problem='example-beta', worker=worker, run_id=run,
                           generation=generation, confirm_stopped=confirm)


class FakeMaster:
    def __init__(self):
        self.files = {}

    def read(self, sha, path):
        q.check(path in self.files, 'missing merged file')
        return self.files[path]

    def paths(self, sha, prefix):
        return [p for p in self.files if p.startswith(prefix)]

    def add(self, run, generation, progress='NONE', decision='CONTINUE', worker='worker-a'):
        self.files[f'reports/runs/{run}/manifest.json'] = {'run_id': run, 'base_commit': BASE, 'kind': 'candidate_research', 'ready_for_merge': True, 'problem_ids': ['example-beta']}
        self.files[f'reports/runs/{run}/report.md'] = 'report'
        self.files[f'problems/example-beta/runs/{run}/next_steps.json'] = {'schema_version': 1, 'problem_id': 'example-beta', 'run_id': run, 'worker': worker, 'generation': generation, 'decision': decision, 'progress': progress, 'priority': 0.8, 'new_results': [], 'remaining_obligations': ['gap'], 'next_routes': ['new route'], 'exhausted_routes': ['old route']}


class QueueTests(unittest.TestCase):
    def test_unique_problem_and_idempotence(self):
        s = state()
        _, a = claim(s, 'worker-a', R1)
        _, b = claim(s, 'worker-b', R2)
        self.assertNotEqual(a['problem_id'], b['problem_id'])
        self.assertEqual(claim(s, 'worker-a', R1), (False, a))
        self.assertEqual(claim(s, 'worker-c', R3)[1]['status'], 'NO_WORK')
        with self.assertRaises(q.Blocked):
            claim(s, 'worker-a', R3)

    def test_scout_is_exclusive(self):
        s = state()
        self.assertEqual(claim(s, 'worker-a', R1, scout=True)[1]['problem_id'], q.SCOUT)
        self.assertEqual(claim(s, 'worker-b', R2, scout=True)[1]['status'], 'NO_WORK')

    def test_expiry_does_not_release(self):
        s = state(); claim(s, 'worker-a', R1)
        self.assertEqual(q.claim(s, SCORES, 'worker-b', R2, 'example-beta', False, 7200, BASE, 100000)[1]['status'], 'NO_WORK')
        with self.assertRaises(q.Blocked):
            q.retire(s, args('recover', confirm=True), None, BASE, CFG, 101)
        with self.assertRaises(q.Blocked):
            q.retire(s, args('recover'), None, BASE, CFG, 100000)
        q.retire(s, args('recover', confirm=True), None, BASE, CFG, 100000)
        a = claim(s, 'worker-b', R2, 'example-beta')[1]
        self.assertEqual(a['generation'], 2)
        with self.assertRaises(q.Blocked):
            q.owned(s, 'example-beta', 'worker-a', R1, 1)
        with self.assertRaises(q.Blocked):
            claim(s, 'worker-c', R1)

    def test_finish_requires_merged_handoff(self):
        s = state(); claim(s, 'worker-a', R1); g = FakeMaster()
        with self.assertRaises(q.Blocked):
            q.retire(s, args('finish'), g, BASE, CFG, 200)
        g.add(R1, 2)
        with self.assertRaises(q.Blocked):
            q.retire(s, args('finish'), g, BASE, CFG, 200)
        g.add(R1, 1, decision='VERIFY')
        changed, result = q.retire(s, args('finish'), g, BASE, CFG, 200)
        self.assertTrue(changed)
        self.assertEqual(q.retire(s, args('finish'), g, BASE, CFG, 200), (False, result))
        self.assertEqual(claim(s, 'worker-b', R2, 'example-beta')[1]['mode'], 'VERIFY')

    def test_three_unproductive_rounds_park(self):
        s = state(); g = FakeMaster()
        for generation, run in enumerate((R1, R2, R3), 1):
            claim(s, 'worker-a', run, 'example-beta'); g.add(run, generation)
            q.retire(s, args('finish', run=run, generation=generation), g, BASE, CFG, 200)
        self.assertTrue(s['problems']['example-beta']['parked'])
        self.assertEqual([p for p, _ in q.choices(s, SCORES)], ['example-gamma'])

    def test_history_and_base_not_misrepresented(self):
        s = state(); claim(s, 'worker-a', R1); g = FakeMaster(); g.add(R1, 1)
        g.files[f'reports/runs/{R1}/manifest.json']['base_commit'] = 'b' * 40
        with self.assertRaises(q.Blocked):
            q.retire(s, args('finish'), g, BASE, CFG, 200)


class GitRaceTests(unittest.TestCase):
    def test_two_concurrent_claims_from_missing_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*a):
                subprocess.run(['git', *map(str, a)], check=True, capture_output=True)
            git('init', '--bare', root / 'remote.git')
            for name in ('a', 'b'):
                git('clone', root / 'remote.git', root / name)
            barrier = threading.Barrier(2)
            def worker(name, run):
                g = q.Git(root / name)
                first = True
                def op(s):
                    nonlocal first
                    result = claim(s, 'worker-' + name, run)
                    if first:
                        first = False
                        barrier.wait(timeout=15)
                    return result
                return g.transact(op, 8)
            with ThreadPoolExecutor(max_workers=2) as pool:
                a = pool.submit(worker, 'a', R1)
                b = pool.submit(worker, 'b', R2)
                results = [a.result(timeout=30), b.result(timeout=30)]
            self.assertEqual({r['problem_id'] for r in results}, set(SCORES))
            g = q.Git(root / 'a')
            final = g.state(g.snapshot(q.QUEUE))
            self.assertEqual(len(q.active_runs(final)), 2)
            self.assertEqual(len(g.call('rev-list', g.snapshot(q.QUEUE)).stdout.splitlines()), 2)


if __name__ == '__main__':
    unittest.main()
