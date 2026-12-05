"""Completion-oriented scheduling; candidate evidence is never a proof verdict."""
import math
from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit

GRADES = {'D': 0, 'C': 1, 'B': 5, 'A': 20, 'S': 100}
NODE = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
HIGH = {'S', 'A', 'B'}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def nonempty(value, limit=2000):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit


def url(value):
    if not nonempty(value):
        return False
    try:
        p = urlsplit(value)
        return p.scheme in ('http', 'https') and bool(p.hostname)
    except ValueError:
        return False


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_policy(policy):
    if policy is None:
        return
    need(isinstance(policy, dict) and policy.get('version') == 2, 'invalid strategy version')
    for k in ('closure_patience', 'quick_max_rounds'):
        need(type(policy.get(k)) is int and 1 <= policy[k] <= 20, 'invalid strategy ' + k)
    need(numeric(policy.get('quick_max_usd')) and policy['quick_max_usd'] > 0, 'invalid quick prize limit')
    need(nonempty(policy.get('quick_worker')), 'invalid quick worker')
    focus = policy.get('focus_by_worker')
    need(isinstance(focus, dict) and all(NODE.fullmatch(k) and isinstance(v, str) and NODE.fullmatch(v) for k, v in focus.items()), 'invalid worker focus map')
    need(numeric(policy.get('focus_bonus')) and 0 <= policy['focus_bonus'] <= 1, 'invalid focus bonus')


def quick_eligible(row, policy):
    """Only explicitly screened, bounded completion tasks enter the quick lane."""
    c = row.get('completion')
    if not isinstance(c, dict):
        return False
    if not (type(c.get('expected_rounds')) is int and 1 <= c['expected_rounds'] <= policy['quick_max_rounds']
            and nonempty(c.get('evidence')) and url(c.get('reward_source')) and nonempty(c.get('reward_terms'))
            and (row['scores'].get('tractability') or 0) >= 3 and (row['scores'].get('prize_credibility') or 0) >= 3):
        return False
    if c.get('tier') == 'L1' and c.get('kind') == 'FORMALIZATION':
        return url(c.get('proof_source'))
    if c.get('tier') != 'L2' or c.get('kind') != 'DISCOVERY':
        return False
    prize = row['prize']
    amount = prize.get('amount') if prize.get('currency') == 'USD' else None
    if amount is None and prize.get('quote_kind') == 'live_unlocked':
        try:
            amount = float(prize.get('usd_display', ''))
        except (TypeError, ValueError):
            return False
    return numeric(amount) and 0 < amount <= policy['quick_max_usd']


def ranked_score(score, entry, worker, problem, policy):
    last = entry.get('last') or {}
    suggested = last.get('priority', score)
    if last.get('decision') == 'SWITCH':
        suggested *= 0.75
    value = 0.90 * score + 0.10 * suggested - 0.10 * entry.get('no_progress', 0) - 0.15 * entry.get('closure_streak', 0)
    if last.get('decision') == 'VERIFY' and last.get('grade') in HIGH:
        value += 0.15
    if policy['focus_by_worker'].get(worker) == problem:
        value += policy['focus_bonus']
    return round(value, 6)


def safe_file(name, files):
    if not nonempty(name, 250):
        return False
    p = PurePosixPath(name)
    return not p.is_absolute() and p.as_posix() == name and all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', x) and '..' not in x for x in p.parts) and name in files


def assess(handoff, files, credited=None):
    """Validate structural evidence and dependency coverage, not mathematical truth."""
    credited = dict(credited or {})
    c = handoff.get('closure')
    need(isinstance(c, dict), 'missing closure assessment for a new strategy claim')
    grade = c.get('grade')
    need(isinstance(grade, str) and grade in GRADES, 'invalid closure grade')
    need(nonempty(c.get('rationale')), 'missing closure rationale')
    nodes = c.get('obligations')
    need(isinstance(nodes, list) and 1 <= len(nodes) <= 50, 'invalid proof dependency graph size')
    by_id = {}
    for n in nodes:
        need(isinstance(n, dict), 'invalid obligation')
        i = n.get('id')
        need(isinstance(i, str) and len(i) <= 80 and NODE.fullmatch(i) and i not in by_id, 'invalid or duplicate obligation ID')
        need(nonempty(n.get('statement')), 'missing obligation statement')
        need(n.get('scope') in ('ROOT', 'SUBPROBLEM', 'LEMMA'), 'invalid obligation scope')
        need(n.get('before') in ('OPEN', 'CANDIDATE_CLOSED') and n.get('after') in ('OPEN', 'CANDIDATE_CLOSED'), 'invalid obligation status')
        deps = n.get('depends_on')
        need(isinstance(deps, list) and all(isinstance(x, str) for x in deps) and len(deps) == len(set(deps)), 'invalid dependency list')
        if i in credited:
            need(credited[i] == n['statement'], 'previously credited obligation ID was repurposed')
        by_id[i] = n
    root = c.get('root')
    focus = c.get('focus')
    need(isinstance(root, str) and root in by_id and by_id[root]['scope'] == 'ROOT', 'invalid proof root')
    need(sum(n['scope'] == 'ROOT' for n in nodes) == 1, 'expected exactly one root')
    need(isinstance(focus, str) and focus in by_id and by_id[focus]['before'] == 'OPEN', 'focus must be an initially open obligation')
    seen, stack = set(), set()
    def visit(i):
        need(i in by_id and i not in stack, 'missing dependency or cycle')
        if i in seen:
            return
        stack.add(i)
        n = by_id[i]
        for j in n['depends_on']:
            visit(j)
            for stage in ('before', 'after'):
                if n[stage] == 'CANDIDATE_CLOSED':
                    need(by_id[j][stage] == 'CANDIDATE_CLOSED', 'closed parent has an open dependency')
        stack.remove(i)
        seen.add(i)
    visit(root)
    need(seen == set(by_id), 'obligations must be reachable from the root')
    evidence = c.get('evidence_files')
    need(isinstance(evidence, list) and len(evidence) <= 30 and all(safe_file(x, files) for x in evidence), 'missing or unsafe evidence file')
    review = c.get('review_file')
    reviewer_grade = c.get('review_grade')
    need(review is None or safe_file(review, files), 'missing or unsafe review file')
    need(reviewer_grade is None or (isinstance(reviewer_grade, str) and reviewer_grade in GRADES and review is not None), 'invalid independent review grade')
    new = {i: n for i, n in by_id.items() if n['before'] == 'OPEN' and n['after'] == 'CANDIDATE_CLOSED' and i not in credited}
    need(root not in new or grade == 'S', 'new complete candidate must be graded S and independently verified')
    if grade in HIGH:
        required_scope = {'S': 'ROOT', 'A': 'SUBPROBLEM', 'B': 'LEMMA'}[grade]
        need(focus in new and by_id[focus]['scope'] == required_scope, 'high grade requires a newly closed planned obligation of matching scope')
        need(bool(evidence) and review is not None and review not in evidence and reviewer_grade in GRADES and GRADES[reviewer_grade] >= GRADES[grade], 'high grade needs separate proof evidence and independent review')
        need(handoff.get('progress') == 'SUBSTANTIVE', 'high grade requires substantive progress')
        if grade == 'S':
            need(handoff.get('decision') == 'VERIFY', 'complete candidate must be sent to verification')
    else:
        need(handoff.get('decision') != 'VERIFY', 'local or no-progress result cannot request priority verification')
    # Keep IDs of newly closed nodes even if the round was graded C; renaming an
    # equivalent proposition is a semantic review issue, not machine-verifiable.
    credited.update({i: n['statement'] for i, n in new.items()})
    return {'grade': grade, 'points': GRADES[grade], 'focus': focus, 'newly_closed': sorted(new), 'credited': credited}


def apply_assessment(entry, handoff, assessment, policy):
    """S/A/B reset closure stagnation; C/D count even if called SUBSTANTIVE."""
    grade = assessment['grade']
    entry['closure_streak'] = 0 if grade in HIGH else entry.get('closure_streak', 0) + 1
    entry['no_progress'] = entry.get('no_progress', 0) + 1 if grade == 'D' else 0
    entry['credited_obligations'] = assessment['credited']
    entry['parked'] = handoff['decision'] == 'PARK' or entry['closure_streak'] >= policy['closure_patience']
    if entry['parked']:
        entry['park_reason'] = 'explicit PARK' if handoff['decision'] == 'PARK' else 'repeated rounds without a critical closure'
    else:
        entry.pop('park_reason', None)
    cap = {'D': 0.15, 'C': 0.35}.get(grade, 1.0)
    return min(handoff['priority'], cap)
