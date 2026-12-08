"""Validation metrics from handoff section 5, summarised from the `events` table.

The app is single-user per database, so "per user" means "this instance". Events hold counts and labels
only: never food names, chat text, photos or credentials.
"""
from collections import Counter, defaultdict
from datetime import datetime


def _week(at):
    year, week, _ = datetime.fromisoformat(at).isocalendar()
    return f'{year}-W{week:02d}'


def _rate(part, whole):
    return round(part / whole, 3) if whole else None


def summarize(events, current_mode=None):
    by = defaultdict(list)
    for e in events:
        by[e['name']].append(e)

    # Onboarding: a run is one pass through the flow, keyed by a random id the page creates.
    reached = defaultdict(set)
    for e in by['onboarding_step']:
        reached[e.get('step')].add(e.get('run'))
    runs = set().union(*reached.values()) if reached else set()
    done = {e.get('run') for e in by['onboarding_done']}
    steps = {str(s): len(reached.get(s, ())) for s in range(7)}
    losses = {s: steps[str(s)] - steps[str(s + 1)] for s in range(6) if steps[str(s)]}
    drop = max(losses, key=losses.get) if losses and max(losses.values()) > 0 else None

    extras = by['extra_logged']
    sources = Counter(e.get('source') for e in extras)
    weeks = Counter(_week(e['at']) for e in extras)
    offered = sum(1 for e in extras if e.get('adjust_offered'))
    confirmed = sum(1 for e in by['adjustment_confirmed'] if e.get('kind') == 'extra_adjust')
    dismissed = sum(1 for e in by['adjustment_dismissed'] if e.get('kind') == 'extra_adjust')

    scan = Counter()
    for e in by['scan_saved']:
        for key in ('matched', 'other', 'ignored', 'undecided'):
            scan[key] += e.get(key) or 0
    scanned = sum(scan.values())

    plans = [e for e in by['plan_approved'] if e.get('mode') != 'manual']  # manual = a servings edit
    return {
        'events': len(events),
        'onboarding': {'runs': len(runs), 'completed': len(runs & done) if runs else len(done),
                       'completion_rate': _rate(len(runs & done), len(runs)), 'reached_step': steps,
                       'biggest_drop_after_step': drop},
        'targets': {'current_mode': current_mode,
                    'onboarding_manual': sum(1 for e in by['onboarding_done'] if e.get('mode') == 'manual'),
                    'onboarding_total': len(by['onboarding_done']),
                    'switched_to_manual': sum(1 for e in by['profile_saved'] if e.get('switched_to_manual'))},
        'off_plan': {'logged': len(extras), 'undone': len(by['extra_undone']), 'by_source': dict(sources),
                     'estimate_share': _rate(sources.get('estimate', 0), len(extras)), 'per_week': dict(sorted(weeks.items()))},
        'adjustment': {'offered': offered, 'confirmed': confirmed, 'dismissed': dismissed,
                       'confirm_rate': _rate(confirmed, offered)},
        'scan': {**{k: scan[k] for k in ('matched', 'other', 'ignored', 'undecided')}, 'saves': len(by['scan_saved']),
                 'matched_share': _rate(scan['matched'], scanned)},
        'dishes': {'added': len(by['user_dish_added']), 'weekly_plans': len(plans),
                   'plans_using_a_dish': sum(1 for e in plans if e.get('user_dish_meals')),
                   'planned_dish_meals': sum(e.get('user_dish_meals') or 0 for e in plans)},
    }
