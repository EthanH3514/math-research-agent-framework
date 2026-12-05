import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import research_strategy as s
import research_queue as q
from catalog import DIMENSIONS
from test_research_queue import FakeMaster, R1, R2, R3, BASE, SCORES, args, state

POLICY = {'version': 2, 'closure_patience': 3, 'quick_max_rounds': 3, 'quick_max_usd': 1000,
          'quick_worker': 'worker-c', 'focus_by_worker': {'worker-a': 'example-alpha', 'worker-b': 'example-beta'},
          'focus_bonus': 0.18}
CFG = {'version': 2, 'lease_seconds': 7200, 'max_no_progress': 3, 'cas_retries': 8, 'strategy': POLICY}
FILES = {'proof.md', 'review.md', 'next_steps.json'}


def handoff(grade='B', lemma='bridge'):
    root = {'id': 'main', 'statement': 'Original target', 'scope': 'ROOT', 'depends_on': [lemma], 'before': 'OPEN', 'after': 'OPEN'}
    node = {'id': lemma, 'statement': 'Critical implication ' + lemma, 'scope': 'LEMMA', 'depends_on': [], 'before': 'OPEN', 'after': 'OPEN'}
    focus = lemma
    if grade in ('S', 'A', 'B'):
        node['after'] = 'CANDIDATE_CLOSED'
    if grade == 'A':
        node['scope'] = 'SUBPROBLEM'
    if grade == 'S':
        root['after'] = 'CANDIDATE_CLOSED'; focus = 'main'
    return {'decision': 'VERIFY' if grade == 'S' else 'CONTINUE', 'progress': 'NONE' if grade == 'D' else 'SUBSTANTIVE', 'priority': 0.95,
            'closure': {'grade': grade, 'root': 'main', 'focus': focus, 'obligations': [root, node], 'rationale': 'Explain the link to the original target.',
                        'evidence_files': ['proof.md'] if grade != 'D' else [], 'review_file': 'review.md', 'review_grade': grade}}


def row(id, amount=500, tier='L2', kind='DISCOVERY', rounds=2):
    link = 'https://example.com/task'
    return {'id': id, 'title': 'Fixture ' + id, 'source_url': link, 'statement_reference': link, 'statement': 'Fixture statement', 'field': 'number theory',
            'status': 'SCREENED', 'status_checked_at_utc': '2026-12-02T00:00:00Z', 'next_action': 'Check a concrete finite gap',
            'literature': [], 'problem_directory': None,
            'prize': {'amount': amount, 'currency': 'USD', 'sponsor': 'fixture', 'source_url': link, 'eligibility': 'fixture', 'ai_policy': None, 'deadline': None, 'checked_at_utc': None},
            'scores': {**{k: 4 for k in DIMENSIONS}, 'evidence': {k: 'fixture evidence' for k in DIMENSIONS}},
            'completion': {'tier': tier, 'kind': kind, 'expected_rounds': rounds, 'evidence': 'bounded gap', 'reward_source': link, 'reward_terms': 'fixture terms', 'proof_source': link}}


def claim(st, run, worker='worker-b', problem='example-beta'):
    return q.claim(st, SCORES, worker, run, problem, False, 7200, BASE, 100, POLICY)[1]


def merged(g, run, generation, grade, lemma='bridge'):
    g.add(run, generation, worker='worker-b')
    path = f'problems/example-beta/runs/{run}/'
    g.files[path + 'next_steps.json'].update(handoff(grade, lemma))
    g.files[path + 'proof.md'] = 'candidate'
    g.files[path + 'review.md'] = 'independent review'


class StrategyTests(unittest.TestCase):
    def test_grades_and_closed_dependencies(self):
        for grade, points in s.GRADES.items():
            self.assertEqual(s.assess(handoff(grade), FILES)['points'], points)
        d = handoff('S'); d['closure']['obligations'][1]['after'] = 'OPEN'
        with self.assertRaises(ValueError): s.assess(d, FILES)

    def test_cycle_or_disconnected_graph_rejected(self):
        d = handoff(); d['closure']['obligations'][1]['depends_on'] = ['main']
        with self.assertRaises(ValueError): s.assess(d, FILES)
        d = handoff(); d['closure']['obligations'][0]['depends_on'] = []
        with self.assertRaises(ValueError): s.assess(d, FILES)

    def test_high_grade_requires_fresh_gap_and_separate_review(self):
        d = handoff()
        with self.assertRaises(ValueError): s.assess(d, {'proof.md'})
        d['closure']['review_grade'] = 'C'
        with self.assertRaises(ValueError): s.assess(d, FILES)
        d = handoff(); d['closure']['evidence_files'] = ['../proof.md']
        with self.assertRaises(ValueError): s.assess(d, FILES | {'../proof.md'})
        d = handoff(); prior = s.assess(d, FILES)['credited']
        with self.assertRaises(ValueError): s.assess(d, FILES, prior)
        d['closure']['obligations'][1]['statement'] = 'Different lemma'
        with self.assertRaises(ValueError): s.assess(d, FILES, prior)

    def test_no_priority_verification_for_local_improvements(self):
        d = handoff('C'); d['decision'] = 'VERIFY'
        with self.assertRaises(ValueError): s.assess(d, FILES)
        d = handoff('S'); d['decision'] = 'CONTINUE'
        with self.assertRaises(ValueError): s.assess(d, FILES)

    def test_three_local_rounds_park_even_if_substantive(self):
        st = state(); g = FakeMaster()
        for generation, run in enumerate((R1, R2, R3), 1):
            self.assertEqual(claim(st, run)['policy_version'], 2)
            merged(g, run, generation, 'C')
            q.retire(st, args('finish', worker='worker-b', run=run, generation=generation), g, BASE, CFG, 200)
            self.assertEqual(st['problems']['example-beta']['closure_streak'], generation)
        e = st['problems']['example-beta']
        self.assertTrue(e['parked']); self.assertEqual(e['last']['priority'], .35)
        self.assertEqual(q.choices(st, SCORES, POLICY, 'worker-b'), [('example-gamma', .8)])

    def test_new_bridge_resets_streak_and_missing_assessment_blocks(self):
        st = state(); g = FakeMaster(); claim(st, R1); g.add(R1, 1, worker='worker-b')
        with self.assertRaises(ValueError): q.retire(st, args('finish', worker='worker-b'), g, BASE, CFG, 200)
        self.assertIsNotNone(st['problems']['example-beta']['active'])
        merged(g, R1, 1, 'C'); q.retire(st, args('finish', worker='worker-b'), g, BASE, CFG, 200)
        claim(st, R2); merged(g, R2, 2, 'B')
        q.retire(st, args('finish', worker='worker-b', run=R2, generation=2), g, BASE, CFG, 200)
        self.assertEqual(st['problems']['example-beta']['closure_streak'], 0)
        claim(st, R3); merged(g, R3, 3, 'B')
        with self.assertRaises(ValueError): q.retire(st, args('finish', worker='worker-b', run=R3, generation=3), g, BASE, CFG, 200)

    def test_legacy_claim_finishes_under_new_config(self):
        st = state(); g = FakeMaster(); q.claim(st, SCORES, 'worker-a', R1, 'example-beta', False, 7200, BASE, 100)
        g.add(R1, 1, progress='SUBSTANTIVE')
        self.assertTrue(q.retire(st, args('finish'), g, BASE, CFG, 200)[0])
        self.assertNotIn('closure_streak', st['problems']['example-beta'])

    def test_quick_lane_requires_explicit_path_and_prize_evidence(self):
        self.assertTrue(s.quick_eligible(row('small'), POLICY))
        self.assertFalse(s.quick_eligible(row('large', amount=10000), POLICY))
        self.assertFalse(s.quick_eligible(row('long', rounds=5), POLICY))
        formal = row('formal', amount=None, tier='L1', kind='FORMALIZATION')
        self.assertTrue(s.quick_eligible(formal, POLICY))
        del formal['completion']['proof_source']; self.assertFalse(s.quick_eligible(formal, POLICY))
        old = row('old'); del old['completion']; self.assertFalse(s.quick_eligible(old, POLICY))

    def test_worker_focus_and_scout_fallback(self):
        st = state(); scores = {'example-alpha': .7, 'example-beta': .8}
        self.assertEqual(q.choices(st, scores, POLICY, 'worker-a')[0][0], 'example-alpha')
        self.assertEqual(q.choices(st, scores, POLICY, 'worker-b')[0][0], 'example-beta')
        a = q.claim(st, {}, 'worker-c', R1, None, False, 7200, BASE, 100, POLICY)[1]
        self.assertEqual((a['problem_id'], a['mode']), (q.SCOUT, 'SCOUT'))
        self.assertEqual(q.claim(st, scores, 'worker-a', R2, None, True, 7200, BASE, 100, POLICY)[1]['status'], 'NO_WORK')


class LocalLifecycleTest(unittest.TestCase):
    def test_v2_cli_preflight_persist_finish_and_lane_master(self):
        self.lifecycle('master')

    def test_v2_cli_preflight_persist_finish_and_lane_main(self):
        self.lifecycle('main')

    def lifecycle(self, branch):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); repo = root / 'repo'; remote = root / 'remote.git'
            def git(*a):
                return subprocess.check_output(['git', *map(str, a)], cwd=repo if repo.exists() else root, stderr=subprocess.PIPE, text=True).strip()
            git('init', '--bare', '--initial-branch=' + branch, remote); git('init', '-b', branch, repo)
            git('config', 'user.name', 'Test'); git('config', 'user.email', 'test@example.invalid'); git('remote', 'add', 'origin', remote)
            (repo / 'tools').mkdir()
            for name in ('research_queue.py', 'research_strategy.py', 'catalog.py', 'repository_defaults.py'):
                shutil.copyfile(Path(__file__).resolve().parents[1] / 'tools' / name, repo / 'tools' / name)
            def write(path, value):
                p = repo / path; p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(value) if isinstance(value, dict) else value, encoding='utf-8')
            write('config/scheduler.json', CFG)
            write('config/research.json', {'ranking_weights': dict.fromkeys(DIMENSIONS, 1 / 6)})
            write('catalog/example-beta.json', row('example-beta', amount=3000, tier='L3'))
            write('catalog/example-alpha.json', row('example-alpha', amount=3000, tier='L3'))
            write('catalog/quick-1.json', row('quick-1'))
            git('add', '.'); git('commit', '-m', 'fixture'); git('push', 'origin', branch)
            def cli(*a, succeeds=True):
                result = subprocess.run([sys.executable, '-B', 'tools/research_queue.py', *a], cwd=repo, text=True, capture_output=True, timeout=30)
                if not succeeds:
                    self.assertNotEqual(result.returncode, 0); return
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)
            initial = cli('status')
            self.assertEqual(initial['default_branch'], branch)
            self.assertIsNone(initial['queue_tip'])
            self.assertEqual(initial['base_commit'], initial['master'])
            a = cli('claim', '--worker', 'worker-a', '--run-id', R1)
            b = cli('claim', '--worker', 'worker-b', '--run-id', R2)
            c = cli('claim', '--worker', 'worker-c', '--run-id', R3)
            self.assertEqual([a['problem_id'], b['problem_id'], c['problem_id']], ['example-alpha', 'example-beta', 'quick-1'])
            params = ['--worker', 'worker-b', '--run-id', R2, '--problem', 'example-beta', '--generation', '1']
            folder = f'problems/example-beta/runs/{R2}'
            d = {'schema_version': 1, 'problem_id': 'example-beta', 'run_id': R2, 'worker': 'worker-b', 'generation': 1, 'new_results': ['test'], 'remaining_obligations': ['test'], 'next_routes': ['test'], 'exhausted_routes': [], **handoff('B')}
            write(folder + '/next_steps.json', d); write(folder + '/proof.md', 'candidate'); write(folder + '/review.md', 'review')
            self.assertEqual(cli('check-handoff', *params)['grade'], 'B')
            cli('finish', *params, succeeds=False)
            write(f'reports/runs/{R2}/report.md', 'report')
            write(f'reports/runs/{R2}/manifest.json', {'run_id': R2, 'base_commit': b['base_commit'], 'kind': 'candidate_research', 'ready_for_merge': True, 'problem_ids': ['example-beta']})
            # Local bare remote simulates the already-reviewed merge; not GitHub Actions.
            git('add', 'problems', 'reports'); git('commit', '-m', 'fixture merged'); git('push', 'origin', branch)
            self.assertEqual(cli('finish', *params)['status'], 'RETIRED')
            self.assertEqual(cli('status')['closure_progress']['example-beta']['grade'], 'B')
            self.assertEqual(cli('finish', *params)['status'], 'RETIRED')


if __name__ == '__main__':
    unittest.main()
