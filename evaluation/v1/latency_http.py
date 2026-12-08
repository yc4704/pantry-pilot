"""§12.7 change-meal option latency over real local HTTP (uvicorn), model and USDA off.

Starts the app in a subprocess on a temporary database, plans and approves a search-only week for the demo
profile, then times POST /api/proposals/replace-options for every editable meal, several rounds.
The server uses the real clock, so the editable days are today..Sunday of the current week.
Evidence type: 本地真实API (local HTTP, not Render; no model call).
"""
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

from evaluation.v1.common import ROOT, TZ, finish, start
from scripts.seed_mobile_demo import DEMO_PROFILE

ROUNDS = 5
SLOTS = ('breakfast', 'lunch', 'dinner')


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, round(q * (len(values) - 1)))]


def main():
    report = start('replace-options latency over local HTTP', 'local_api', '§12.7')
    tmp = Path(tempfile.mkdtemp(prefix='pp-latency-'))
    port = free_port()
    env = {**os.environ, 'STATE_DB': str(tmp / 'planner.db'), 'DEMO_DB': str(tmp / 'demo.db'),
           'ZHIPU_API_KEY': '', 'FDC_API_KEY': '', 'DEMO_PASSCODE': ''}
    proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:create_app', '--factory', '--port', str(port),
                             '--log-level', 'warning'], cwd=ROOT, env=env)
    base = f'http://127.0.0.1:{port}'
    try:
        with httpx.Client(base_url=base, timeout=30) as c:
            for _ in range(100):
                try:
                    if c.get('/api/profile').status_code == 200:
                        break
                except httpx.TransportError:
                    time.sleep(0.1)
            today = date.today()
            week = (today - timedelta(days=today.weekday())).isoformat()
            version = c.get('/api/profile').json()['version']
            c.put('/api/profile', json={'version': version, 'profile': DEMO_PROFILE}).raise_for_status()
            proposal = c.post('/api/proposals', json={'profile': DEMO_PROFILE, 'week_start': week, 'timezone': TZ}).json()
            assert proposal['assessment']['passed'], proposal['assessment']
            approved = c.post(f"/api/proposals/{proposal['id']}/approve", json={'confirm': True}).json()
            plan_version = approved.get('plan_version') or approved.get('version')
            days = [(today + timedelta(days=i)).isoformat() for i in range(7 - today.weekday())]
            latencies, statuses, option_counts = [], {}, []
            for _ in range(ROUNDS):
                for d in days:
                    for slot in SLOTS:
                        body = {'date': d, 'meal': slot, 'plan_version': plan_version, 'timezone': TZ, 'week_start': week}
                        t0 = time.perf_counter()
                        r = c.post('/api/proposals/replace-options', json=body)
                        latencies.append((time.perf_counter() - t0) * 1000)
                        statuses[r.status_code] = statuses.get(r.status_code, 0) + 1
                        if r.status_code == 200:
                            option_counts.append(len(r.json().get('options', [])))
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    report.update({
        'environment': 'localhost uvicorn, temporary database, real clock (not the fixed clock)',
        'week_start': week, 'editable_days': days, 'rounds': ROUNDS, 'calls': len(latencies), 'status_counts': statuses,
        'options_per_call': {'min': min(option_counts), 'max': max(option_counts)} if option_counts else None,
        'latency_ms': {'p50': round(statistics.median(latencies), 1), 'p95': round(pct(latencies, 0.95), 1),
                       'max': round(max(latencies), 1), 'mean': round(statistics.mean(latencies), 1)},
        'note': 'Local machine only; Render latency is not measured here (needs the live site).',
    })
    print(finish(report, 'artifacts/v1-latency-http-20261208.json'))
    print(report['calls'], report['status_counts'], report['latency_ms'], report['options_per_call'])


if __name__ == '__main__':
    main()
