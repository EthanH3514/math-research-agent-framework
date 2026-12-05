"""Cooperative research leases stored in a fast-forward-only Git branch."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

import research_strategy as strategy
from repository_defaults import default_branch_from_symref

QUEUE = 'refs/heads/coordination/research-queue'
RUN = re.compile(r'[0-9]{8}t[0-9]{6}z-[0-9a-f]{8}')
ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
SHA = re.compile(r'[0-9a-f]{40}')
SCOUT = 'scout-catalog'
OPEN = {'DISCOVERED', 'SCREENED', 'EXPLORING', 'PROMISING', 'FORMALIZING'}
DECISIONS = {'CONTINUE', 'SWITCH', 'PARK', 'VERIFY'}


class Blocked(Exception):
    pass


def check(ok, reason):
    if not ok:
        raise Blocked(reason)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'


def now():
    return int(time.time())


def new_run():
    return datetime.now(timezone.utc).strftime('%Y%m%dt%H%M%Sz') + '-' + uuid.uuid4().hex[:8]


class Git:
    def __init__(self, root):
        self.root = root

    def call(self, *args, data=None, allowed=(0,)):
        result = subprocess.run(['git', '-C', str(self.root), *args], input=data,
                                text=True, capture_output=True, timeout=60,
                                env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
        check(result.returncode in allowed, f'git {args[0]} failed (exit {result.returncode}); check permissions/network')
        return result

    def default_ref(self):
        branch = default_branch_from_symref(self.call('ls-remote', '--symref', 'origin', 'HEAD').stdout)
        return 'refs/heads/' + branch

    def snapshot(self, ref, optional=False):
        # Distinguish missing branch from failed authentication or connectivity.
        result = self.call('ls-remote', '--exit-code', '--refs', 'origin', ref, allowed=(0, 2))
        if result.returncode == 2:
            check(optional, f'missing {ref}')
            return None
        local = 'refs/research-queue/snapshots/' + uuid.uuid4().hex
        try:
            self.call('fetch', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules', 'origin', ref + ':' + local)
            sha = self.call('rev-parse', local).stdout.strip()
            check(SHA.fullmatch(sha), 'invalid snapshot SHA')
            return sha
        finally:
            self.call('update-ref', '-d', local)

    def read(self, sha, path):
        return json.loads(self.call('show', f'{sha}:{path}').stdout)

    def paths(self, sha, prefix):
        args = ['ls-tree', '-r', '--name-only', sha]
        if prefix:
            args += ['--', prefix]
        return self.call(*args).stdout.splitlines()

    def state(self, sha):
        if sha is None:
            return {'version': 1, 'problems': {}, 'retired': {}}
        check(self.paths(sha, '') == ['queue.json'], 'unexpected coordination tree; do not reset it')
        state = self.read(sha, 'queue.json')
        check(state['version'] == 1 and isinstance(state['problems'], dict) and isinstance(state['retired'], dict), 'unsupported queue state')
        return state

    def commit(self, parent, state):
        blob = self.call('hash-object', '-w', '--stdin', data=encode(state)).stdout.strip()
        tree = self.call('mktree', data=f'100644 blob {blob}\tqueue.json\n').stdout.strip()
        args = ['-c', 'user.name=Research Queue', '-c', 'user.email=research-queue@users.noreply.github.com',
                '-c', 'commit.gpgsign=false', 'commit-tree', tree]
        if parent:
            args += ['-p', parent]
        return self.call(*args, '-m', 'Update cooperative research leases').stdout.strip()

    def transact(self, operation, retries):
        for attempt in range(retries):
            parent = self.snapshot(QUEUE, optional=True)
            state = self.state(parent)
            changed, output = operation(state)
            if not changed:
                return output
            commit = self.commit(parent, state)
            # No force or rebase: two children of one tip cannot both win.
            try:
                result = self.call('push', '--porcelain', 'origin', f'{commit}:{QUEUE}', allowed=(0, 1, 128))
                if result.returncode == 0:
                    return output
            except subprocess.TimeoutExpired:
                pass  # unknown outcome: reread remote and retry idempotently
            latest = self.snapshot(QUEUE, optional=True)
            if latest == parent:
                raise Blocked('queue push did not advance remote; no research may start; check write permission')
            time.sleep(min(0.1 * (attempt + 1), 1.0))
        raise Blocked('queue contention retry limit reached; retry with the same run ID')


def validate_config(cfg):
    check(cfg['version'] in (1, 2) and type(cfg['lease_seconds']) is int and 60 <= cfg['lease_seconds'] <= 86400
          and type(cfg['max_no_progress']) is int and 1 <= cfg['max_no_progress'] <= 20
          and type(cfg['cas_retries']) is int and 1 <= cfg['cas_retries'] <= 30, 'invalid scheduler config')
    strategy.validate_policy(cfg.get('strategy'))
    check(cfg['version'] == 1 or cfg.get('strategy') is not None, 'strategy missing from v2 scheduler config')
    return cfg


def config(git, master):
    return validate_config(git.read(master, 'config/scheduler.json'))


def catalog(git, master, policy=None, worker=None):
    from catalog import validate, DIMENSIONS
    weights = git.read(master, 'config/research.json')['ranking_weights']
    check(set(weights) == set(DIMENSIONS), 'invalid ranking weights')
    result = {}
    for path in git.paths(master, 'catalog'):
        if not re.fullmatch(r'catalog/[a-z0-9-]+\.json', path):
            continue
        row = git.read(master, path)
        check(not validate(row, path.split('/')[-1]), 'invalid authoritative catalog record: ' + path)
        if row['status'] not in OPEN or row['id'] == SCOUT:
            continue
        if policy and worker == policy['quick_worker'] and not strategy.quick_eligible(row, policy):
            continue
        # Unknown evidence receives zero weight contribution, not an inflated mean.
        score = sum(weights[k] * (row['scores'][k] or 0) / 5 for k in DIMENSIONS)
        result[row['id']] = score
    return result


def entry(state, problem):
    return state['problems'].setdefault(problem, {'generation': 0, 'active': None, 'parked': False, 'no_progress': 0, 'last': None})


def active_runs(state):
    return [(p, e['active']) for p, e in state['problems'].items() if e['active'] is not None]


def choices(state, scores, policy=None, worker=None):
    available = []
    for p, score in scores.items():
        e = state['problems'].get(p, {})
        if e.get('active') or e.get('parked'):
            continue
        if policy:
            available.append((p, strategy.ranked_score(score, e, worker, p, policy)))
            continue
        last = e.get('last') or {}
        suggested = last.get('priority', score)
        if last.get('decision') == 'SWITCH':
            suggested *= 0.75
        priority = 0.75 * score + 0.25 * suggested - 0.10 * e.get('no_progress', 0)
        if last.get('decision') == 'VERIFY':
            priority += 0.15
        available.append((p, round(priority, 6)))
    return sorted(available, key=lambda x: (-x[1], x[0]))


def claim(state, scores, worker, run, problem, scout, ttl, master, stamp, policy=None):
    for p, a in active_runs(state):
        if a['run_id'] == run:
            check(a['worker'] == worker and (not problem or p == problem) and (not scout or p == SCOUT), 'run already belongs to another claim')
            return False, {'status': 'CLAIMED', 'problem_id': p, **a}
        check(a['worker'] != worker, 'worker already holds a claim; resume or finish it')
    check(run not in state['retired'], 'run ID has already been retired')
    if scout:
        candidates = [SCOUT] if not state['problems'].get(SCOUT, {}).get('active') else []
    else:
        candidates = [p for p, _ in choices(state, scores, policy, worker) if not problem or p == problem]
        if not candidates and not problem and policy and worker == policy['quick_worker'] and not state['problems'].get(SCOUT, {}).get('active'):
            candidates = [SCOUT]
    if not candidates:
        return False, {'status': 'NO_WORK'}
    p = candidates[0]
    e = entry(state, p)
    e['generation'] += 1
    a = {'worker': worker, 'run_id': run, 'generation': e['generation'], 'lease_until': stamp + ttl,
         'base_commit': master, 'mode': 'SCOUT' if p == SCOUT else 'VERIFY' if (e['last'] or {}).get('decision') == 'VERIFY' else 'RESEARCH'}
    if policy:
        a['policy_version'] = policy['version']
    e['active'] = a
    return True, {'status': 'CLAIMED', 'problem_id': p, **a}


def owned(state, problem, worker, run, generation):
    e = state['problems'].get(problem, {})
    a = e.get('active')
    check(a and (a['worker'], a['run_id'], a['generation']) == (worker, run, generation), 'claim lost or fencing token mismatch')
    return e, a


def decision(git, master, problem, run, worker, generation, base):
    prefix = f'reports/runs/{run}'
    manifest = git.read(master, prefix + '/manifest.json')
    check(manifest.get('run_id') == run and manifest.get('base_commit') == base and manifest.get('kind') == 'candidate_research' and manifest.get('ready_for_merge') is True
          and problem in manifest.get('problem_ids', []) and prefix + '/report.md' in git.paths(master, prefix), 'completed run not on the default branch')
    path = f'problems/{problem}/runs/{run}/next_steps.json'
    d = git.read(master, path)
    validate_handoff(d, problem, run, worker, generation)
    return {**d, 'path': path, 'merged_commit': master}


def validate_handoff(d, problem, run, worker, generation):
    check(isinstance(d, dict) and d.get('schema_version') == 1 and (d.get('problem_id'), d.get('run_id'), d.get('worker'), d.get('generation')) == (problem, run, worker, generation), 'handoff identity mismatch')
    check(d.get('decision') in DECISIONS and type(d.get('priority')) in (int, float) and 0 <= d['priority'] <= 1
          and d.get('progress') in {'SUBSTANTIVE', 'NONE'}, 'invalid next-step decision')
    for field in ('new_results', 'remaining_obligations', 'next_routes', 'exhausted_routes'):
        check(isinstance(d.get(field), list) and len(d[field]) <= 30 and all(isinstance(x, str) and 0 < len(x.strip()) <= 2000 for x in d[field]), 'invalid handoff field: ' + field)
    check(d['decision'] == 'PARK' or bool(d['next_routes']), 'active decision requires next route')


def retire(state, args, git, master, cfg, stamp):
    previous = state['retired'].get(args.run_id)
    identity = (args.problem, args.worker, args.generation)
    if previous:
        check((previous['problem_id'], previous['worker'], previous['generation']) == identity and previous['action'] == args.action, 'run retired differently')
        return False, previous
    e, a = owned(state, args.problem, args.worker, args.run_id, args.generation)
    if args.action == 'finish':
        d = decision(git, master, args.problem, args.run_id, args.worker, args.generation, a['base_commit'])
        last = {k: d[k] for k in ('decision', 'priority', 'path', 'merged_commit')}
        if a.get('policy_version', 1) >= 2 and args.problem != SCOUT:
            policy = cfg.get('strategy')
            check(policy is not None, 'strategy configuration missing for a v2 claim')
            prefix = f'problems/{args.problem}/runs/{args.run_id}/'
            files = {p[len(prefix):] for p in git.paths(master, prefix) if p.startswith(prefix)}
            assessment = strategy.assess(d, files, e.get('credited_obligations'))
            last['priority'] = strategy.apply_assessment(e, d, assessment, policy)
            last.update({k: assessment[k] for k in ('grade', 'points', 'focus', 'newly_closed')})
        else:
            # Existing claims and the exclusive scouting lane retain v1 handoffs.
            e['no_progress'] = 0 if d['progress'] == 'SUBSTANTIVE' else e['no_progress'] + 1
            e['parked'] = args.problem != SCOUT and (d['decision'] == 'PARK' or (e['no_progress'] >= cfg['max_no_progress'] and d['decision'] != 'VERIFY'))
        e['last'] = last
    else:
        check(args.confirm_stopped and a['lease_until'] <= stamp, 'recover only an expired claim after confirming old Task and subagents stopped')
    e['active'] = None
    result = {'status': 'RETIRED', 'action': args.action, 'problem_id': args.problem, 'worker': args.worker,
              'run_id': args.run_id, 'generation': args.generation, 'parked': e['parked']}
    state['retired'][args.run_id] = result
    return True, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='action', required=True)
    subs.add_parser('new-run-id')
    subs.add_parser('status')
    h = subs.add_parser('history'); h.add_argument('--problem', required=True)
    c = subs.add_parser('claim'); c.add_argument('--worker', required=True); c.add_argument('--run-id', required=True)
    group = c.add_mutually_exclusive_group(); group.add_argument('--problem'); group.add_argument('--scout', action='store_true')
    for name in ('renew', 'finish', 'recover', 'check-handoff'):
        p = subs.add_parser(name)
        p.add_argument('--worker', required=True); p.add_argument('--run-id', required=True)
        p.add_argument('--problem', required=True); p.add_argument('--generation', required=True, type=int)
        if name == 'recover':
            p.add_argument('--confirm-stopped', action='store_true', required=True)
    u = subs.add_parser('unpark'); u.add_argument('--problem', required=True); u.add_argument('--confirm-review', required=True, action='store_true')
    args = parser.parse_args()
    if args.action == 'new-run-id':
        print(new_run()); return
    for key, pattern in [('worker', ID), ('problem', ID), ('run_id', RUN)]:
        val = getattr(args, key, None)
        check(val is None or (len(val) <= 100 and pattern.fullmatch(val)), 'invalid ' + key)
    git = Git(Path(__file__).resolve().parents[1])
    base_ref = git.default_ref()
    master = git.snapshot(base_ref)
    cfg = config(git, master)
    if args.action == 'history':
        paths = git.paths(master, 'problems/' + args.problem)
        print(encode({'default_branch': base_ref[len('refs/heads/'):], 'base_commit': master, 'master': master, 'paths': paths, 'next_steps': [git.read(master, p) for p in paths if p.endswith('/next_steps.json')]})); return
    if args.action == 'check-handoff':
        state = git.state(git.snapshot(QUEUE))
        e, a = owned(state, args.problem, args.worker, args.run_id, args.generation)
        folder = git.root / 'problems' / args.problem / 'runs' / args.run_id
        d = json.loads((folder / 'next_steps.json').read_text(encoding='utf-8'))
        validate_handoff(d, args.problem, args.run_id, args.worker, args.generation)
        result = {'status': 'HANDOFF_STRUCTURE_OK', 'policy_version': a.get('policy_version', 1)}
        if a.get('policy_version', 1) >= 2 and args.problem != SCOUT:
            files = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file() and not p.is_symlink()}
            assessment = strategy.assess(d, files, e.get('credited_obligations'))
            result.update({k: assessment[k] for k in ('grade', 'points', 'focus', 'newly_closed')})
        print(encode(result)); return
    if args.action == 'status':
        tip = git.snapshot(QUEUE, optional=True)
        state = git.state(tip)
        policy = cfg.get('strategy')
        result = {'queue_tip': tip, 'default_branch': base_ref[len('refs/heads/'):], 'base_commit': master, 'master': master, 'available': choices(state, catalog(git, master), policy),
                  'active': [{'problem_id': p, **a, 'expired': a['lease_until'] <= now()} for p, a in active_runs(state)],
                  'parked': sorted(p for p, e in state['problems'].items() if e['parked']),
                  'closure_progress': {p: {'streak': e.get('closure_streak', 0), 'grade': (e.get('last') or {}).get('grade'), 'park_reason': e.get('park_reason')} for p, e in state['problems'].items() if p != SCOUT}}
        if policy:
            workers = sorted(set(policy['focus_by_worker']) | {policy['quick_worker']})
            result['available_by_worker'] = {w: choices(state, catalog(git, master, policy, w), policy, w) for w in workers}
        print(encode(result)); return
    def op(state):
        check(git.default_ref() == base_ref, 'remote default branch changed; restart from a trusted checkout')
        latest = git.snapshot(base_ref)
        conf = config(git, latest)
        stamp = now()
        if args.action == 'claim':
            policy = conf.get('strategy')
            return claim(state, catalog(git, latest, policy, args.worker), args.worker, args.run_id, args.problem, args.scout, conf['lease_seconds'], latest, stamp, policy)
        if args.action == 'unpark':
            e = state['problems'].get(args.problem)
            check(e and not e['active'] and e['parked'] and args.problem in catalog(git, latest), 'problem not eligible for unpark')
            e['parked'] = False; e['no_progress'] = 0; e['closure_streak'] = 0
            e.pop('park_reason', None)
            return True, {'status': 'UNPARKED', 'problem_id': args.problem}
        if args.action == 'renew':
            _, a = owned(state, args.problem, args.worker, args.run_id, args.generation)
            a['lease_until'] = max(a['lease_until'], stamp + conf['lease_seconds'])
            return True, {'status': 'RENEWED', 'problem_id': args.problem, **a}
        return retire(state, args, git, latest, conf, stamp)
    print(encode(git.transact(op, cfg['cas_retries'])))


if __name__ == '__main__':
    try:
        main()
    except (Blocked, KeyError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
        print('QUEUE_BLOCKED: ' + (str(e) if isinstance(e, Blocked) else type(e).__name__), file=sys.stderr)
        sys.exit(1)
