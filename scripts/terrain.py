"""Draws the last year of GitHub contributions as a terrain: one ridge per weekday,
the vermilion line is the weekly total, like the road through Rihla's contour lines.

Run:  python scripts/terrain.py            (needs GITHUB_TOKEN or the gh CLI)
The workflow .github/workflows/terrain.yml runs it every day.
"""
import json
import math
import os
import subprocess
import urllib.request
from datetime import date, timedelta

from build_assets import DIM, FG, INK, MUTE, RED, Svg, end_frame, frame, mono_width, width

USER = 'ouhadi02'
QUERY = '''query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
  totalContributions weeks{contributionDays{date contributionCount}}}}}}'''


def fetch():
    token = os.environ.get('GITHUB_TOKEN')
    if not token:
        token = subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True, check=True).stdout.strip()
    req = urllib.request.Request(
        'https://api.github.com/graphql',
        data=json.dumps({'query': QUERY, 'variables': {'login': USER}}).encode(),
        headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
    )
    with urllib.request.urlopen(req) as r:
        cal = json.load(r)['data']['user']['contributionsCollection']['contributionCalendar']
    return cal['totalContributions'], [[(d['date'], d['contributionCount']) for d in w['contributionDays']] for w in cal['weeks']]


def smooth(points):
    d = f'M{points[0][0]:.1f} {points[0][1]:.1f}'
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        mx = (x0 + x1) / 2
        d += f' C{mx:.1f} {y0:.1f},{mx:.1f} {y1:.1f},{x1:.1f} {y1:.1f}'
    return d


def stats(days):
    counts = [c for _, c in days]
    active = sum(1 for c in counts if c)
    best_date, best = max(days, key=lambda d: d[1])
    streak = run = 0
    for c in counts:
        run = run + 1 if c else 0
        streak = max(streak, run)
    return active, best, best_date, streak


def fmt(d):
    return date.fromisoformat(d).strftime('%b %d, %Y').replace(' 0', ' ')


def main():
    total, weeks = fetch()
    days = [d for w in weeks for d in w]
    active, best, best_date, streak = stats(days)
    peak = max(1, best)

    W, H = 1200, 470
    s = Svg(W, H, f'{total} contributions in the last year, {active} active days, best day {best} contributions on {fmt(best_date)}, longest streak {streak} days.')
    frame(s, 26)
    s.defs.append(
        f'<radialGradient id="tg" cx=".5" cy=".9" r=".75"><stop offset="0" stop-color="#173458"/><stop offset="1" stop-color="{INK}"/></radialGradient>'
        '<filter id="tb" x="-5%" y="-50%" width="110%" height="200%"><feGaussianBlur stdDeviation="4"/></filter>'
    )
    s.add(f'<rect width="{W}" height="{H}" fill="url(#tg)"/>')

    # stats
    x = 56
    for big, label in [(str(total), 'contributions'), (str(active), 'active days'), (str(best), 'best day'), (str(streak), 'longest streak')]:
        s.text(x, 92, big, 54, FG, weight=500, spacing=-2)
        s.text(x + 2, 120, label.upper(), 12, MUTE, family='mono', spacing=1.6)
        x += max(width(big, 54, 500), mono_width(label.upper(), 12, 1.6)) + 64

    # ridges: back row (Sunday) first, each filled with ink so nearer rows hide farther ones
    x0, x1 = 64, W - 64
    n = len(weeks)
    step = (x1 - x0) / max(1, n - 1)
    base = 392
    gap = 18
    amp = 104
    for row in range(7):
        y_base = base - (6 - row) * gap
        pts = []
        for i, w in enumerate(weeks):
            c = next((cnt for k, (_, cnt) in enumerate(w) if k == row), 0) if row < len(w) else 0
            pts.append((x0 + i * step + (6 - row) * 4, y_base - math.sqrt(c / peak) * amp))
        d = smooth(pts)
        fill = f'{d} L{pts[-1][0]:.1f} {y_base + 30} L{pts[0][0]:.1f} {y_base + 30} Z'
        s.add(f'<g class="rg" style="animation-delay:{row * 0.14:.2f}s"><path d="{fill}" fill="{INK}" fill-opacity=".92"/>'
              f'<path d="{d}" fill="none" stroke="{MUTE}" stroke-opacity="{0.22 + row * 0.07:.2f}" stroke-width="1.2"/></g>')
    s.css.append('.rg{animation:rise 1.6s cubic-bezier(.22,1,.36,1) both}@keyframes rise{from{opacity:0;transform:translateY(36px)}to{opacity:1;transform:none}}')

    # the road: weekly totals, in front
    wk = [sum(c for _, c in w) for w in weeks]
    top = max(1, max(wk))
    road = [(x0 + i * step, base + 34 - math.sqrt(t / top) * 58) for i, t in enumerate(wk)]
    rd = smooth(road)
    s.add(f'<path d="{rd}" fill="none" stroke="{RED}" stroke-width="8" stroke-opacity=".45" filter="url(#tb)"/>')
    s.add(f'<path d="{rd}" fill="none" stroke="{RED}" stroke-width="2.6" stroke-linecap="round" class="road"/>')
    s.css.append('.road{stroke-dasharray:2400;stroke-dashoffset:2400;animation:draw 3s .2s cubic-bezier(.22,1,.36,1) forwards}@keyframes draw{to{stroke-dashoffset:0}}')

    # best day marker
    for i, w in enumerate(weeks):
        for k, (dt, c) in enumerate(w):
            if dt == best_date:
                bx = x0 + i * step + (6 - k) * 4
                by = base - (6 - k) * gap - math.sqrt(c / peak) * amp
                s.add(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="5" fill="{RED}"/><circle cx="{bx:.1f}" cy="{by:.1f}" r="5" fill="none" stroke="{RED}" class="pulse"/>')
                s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3.4);opacity:0}}')
                label = f'{c} ON {fmt(dt).upper()}'
                anchor = 'end' if bx > W - 260 else 'start'
                s.text(bx + (-14 if anchor == 'end' else 14), by + 4, label, 12, FG, family='mono', anchor=anchor, spacing=1.2)

    # month ticks
    seen = set()
    for i, w in enumerate(weeks):
        m = date.fromisoformat(w[0][0]).replace(day=1)
        if m not in seen and date.fromisoformat(w[0][0]).day <= 7:
            seen.add(m)
            s.text(x0 + i * step, H - 22, m.strftime('%b').upper(), 11, DIM, family='mono', spacing=1.4)
    span = f'{fmt(days[0][0])}  →  {fmt(days[-1][0])}'.upper()
    s.text(W - 56, 92, span, 12, MUTE, family='mono', anchor='end', spacing=1.4)
    s.text(W - 56, 116, 'UPDATED EVERY DAY', 12, DIM, family='mono', anchor='end', spacing=1.4)
    end_frame(s, 26)
    s.save('terrain.svg')


if __name__ == '__main__':
    main()
