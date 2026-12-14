"""Build the PA Compact delivery status page (index.html) from live Jira and GitHub data.

The hand-written parts (vision, since our last meeting, risks, code link and the page's CSS)
live in template/static.html. Everything else is recomputed from Jira and GitHub each run.

Live run (GitHub Action):   python scripts/build.py
  needs JIRA_EMAIL and JIRA_API_TOKEN; GITHUB_TOKEN is optional (raises the rate limit).
Skip runs before 6 am Eastern: python scripts/build.py --only-at-hour 6  (a late GitHub start still runs)
Offline test:               python scripts/build.py --jira-json a.json b.json --merges-json m.json
"""
import argparse, base64, datetime, html, json, os, re, sys, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://focusdigital.atlassian.net'
REPO = 'focusconsulting/pa-compact-licensing-platform'
FIELDS = 'summary,status,parent,resolutiondate,labels'
QUERIES = [
    'project = SCRUM AND issuetype in (Task, Story) AND parent in (SCRUM-67, SCRUM-68, SCRUM-69, SCRUM-70, SCRUM-169) ORDER BY rank ASC',
    'project = SCRUM AND issuetype in (Task, Story) AND parent in (SCRUM-92, SCRUM-93, SCRUM-167, SCRUM-94, SCRUM-168, SCRUM-100, SCRUM-101, SCRUM-95, SCRUM-96, SCRUM-97, SCRUM-98, SCRUM-99) ORDER BY rank ASC',
]
POST_MVP_QUERY = 'project = SCRUM AND labels = "post-mvp" ORDER BY rank ASC'
esc = html.escape
ET = ZoneInfo('America/New_York')

ap = argparse.ArgumentParser()
ap.add_argument('--only-at-hour', type=int)
ap.add_argument('--jira-json', nargs='*')
ap.add_argument('--merges-json')
ap.add_argument('--out', default=os.path.join(ROOT, 'index.html'))
args = ap.parse_args()
now = datetime.datetime.now(ET)
if args.only_at_hour is not None and now.hour < args.only_at_hour:
    print(f'Skipping: it is {now:%H:%M} in New York, before {args.only_at_hour}:00.')
    sys.exit(0)
AS_OF = f'{now.day} {now:%B %Y}'


def get(url, headers):
    req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'pa-compact-status', **headers})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def jira_auth():
    email, token = os.environ.get('JIRA_EMAIL'), os.environ.get('JIRA_API_TOKEN')
    if not email or not token:
        sys.exit('JIRA_EMAIL and JIRA_API_TOKEN must be set.')
    return {'Authorization': 'Basic ' + base64.b64encode(f'{email}:{token}'.encode()).decode()}


def jira_search(jql):
    out, token = [], None
    while True:
        q = {'jql': jql, 'fields': FIELDS, 'maxResults': 100}
        if token: q['nextPageToken'] = token
        page = get(f'{SITE}/rest/api/3/search/jql?' + urllib.parse.urlencode(q), jira_auth())
        out += page.get('issues', [])
        token = page.get('nextPageToken')
        if page.get('isLast', True) or not token:
            return out


def to_row(n):
    fl = n['fields']; s = fl['status']; lab = fl.get('labels') or []
    return dict(key=n['key'], summary=fl['summary'], status=s['name'], cat=s['statusCategory']['key'],
                epic=(fl.get('parent') or {}).get('key', ''), resolved=(fl.get('resolutiondate') or '')[:10],
                req='mvp-required' in lab, cp='criticalpath' in lab, post='post-mvp' in lab)


def recent_merges():
    h = {'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN']} if os.environ.get('GITHUB_TOKEN') else {}
    prs = get(f'https://api.github.com/repos/{REPO}/pulls?state=closed&sort=updated&direction=desc&per_page=100', h)
    m = [dict(pr=p['number'], title=p['title'], merged=p['merged_at'][:10]) for p in prs
         if p.get('merged_at') and re.search(r'SCRUM-\d+', p['title'])]
    return sorted(m, key=lambda x: (x['merged'], x['pr']), reverse=True)[:20]


if args.jira_json:
    nodes = []
    for f in args.jira_json:
        d = json.load(open(f)); nodes += d['issues']['nodes'] if 'nodes' in d.get('issues', {}) else d['issues']
    rows = [to_row(n) for n in nodes]
    MERGE_LIST = json.load(open(args.merges_json))
    post_rows = [r for r in rows if r['post']]
else:
    rows = [to_row(n) for q in QUERIES for n in jira_search(q)]
    MERGE_LIST = recent_merges()
    post_rows = [to_row(n) for n in jira_search(POST_MVP_QUERY)]

known = {r['key'] for r in rows}
missing = sorted({re.search(r'SCRUM-\d+', m['title']).group() for m in MERGE_LIST} - known)
EXTRA = {}
if missing and not args.jira_json:
    for n in jira_search(f"key in ({', '.join(missing)})"):
        EXTRA[n['key']] = (n['fields']['status']['name'], n['fields']['status']['statusCategory']['key'])

tpl = open(os.path.join(ROOT, 'template', 'static.html')).read()
style = re.search(r'<style id="page-style">(.*?)</style>', tpl, re.S).group(1)
def section(name):
    return re.search(rf'<!-- section:{name} -->\n(.*?)(?=\n<!-- section:|\Z)', tpl, re.S).group(1).strip()
vision, recent, risks, code = section('vision'), section('since-last-meeting'), section('risks'), section('code')

FEAT = [(1, 'Platform foundations', ['SCRUM-67', 'SCRUM-68', 'SCRUM-69', 'SCRUM-70', 'SCRUM-169'], [1, 2, 3, 4], 'Hosting environments, data model, email notifications, security baseline and the shared screen components.'),
        (2, 'Sign-in and accounts', ['SCRUM-92'], [5], 'PA registration, state and Commission staff accounts, roles and two-factor sign-in.'),
        (3, 'Applying to join the compact', ['SCRUM-93', 'SCRUM-167'], [6], 'A PA applies through their state of qualifying license, accepts the attestations and follows the application on their dashboard.'),
        (4, 'License and certification data', ['SCRUM-168', 'SCRUM-100', 'SCRUM-101'], [13, 14], 'Licensure and discipline from FSMB, certification from NCCPA, and state uploads. Mock data until the agreements are signed.'),
        (5, 'State eligibility review', ['SCRUM-94'], [7], 'The state of qualifying license reviews the application, checks license records and records its decision.'),
        (6, 'Buying a compact privilege', ['SCRUM-95'], [8], 'A PA applies for privileges in remote states, pays the Commission and state fees, and the remote state authorizes issuance.'),
        (7, 'Status changes, discipline and renewal', ['SCRUM-96'], [9], 'License status updates, adverse actions, expiry notices and privilege renewal.'),
        (8, 'Records, Commission dashboard and reports', ['SCRUM-97'], [10], 'Practitioner search, the Commission dashboard, and operational and financial reports.'),
        (9, 'Public privilege lookup', ['SCRUM-98'], [11], "A public page and API to verify a PA's compact privileges."),
        (10, 'Pilot readiness', ['SCRUM-99'], [12], 'User acceptance testing, accessibility and security checks, a live operations test and handover.')]
be = {e: f for f in FEAT for e in f[2]}; bp = {p: f for f in FEAT for p in f[3]}
def feat(r):
    m = re.search(r'\(epic (\d+)\b', r['summary'], re.I)
    return (m and bp.get(int(m.group(1)))) or be.get(r['epic'])
def kind(r):
    return 'done' if r['cat'] == 'done' else 'review' if 'review' in r['status'].lower() else 'progress' if r['cat'] == 'indeterminate' else 'todo'
fs = {f[0]: dict(order=f[0], name=f[1], desc=f[4], done=0, review=0, progress=0, todo=0, total=0) for f in FEAT}
for r in rows:
    f = feat(r)
    if f:
        r['feature'] = f[1]; c = fs[f[0]]; c['total'] += 1; c[kind(r)] += 1
nxt = False
for c in fs.values():
    if c['order'] == 1 or (c['total'] and c['done'] / c['total'] >= 0.7): c['state'] = 'Complete'
    elif c['done'] + c['review'] + c['progress']: c['state'] = 'In progress'
    elif not nxt: c['state'] = 'Up next'; nxt = True
    else: c['state'] = 'Not started'
feats = list(fs.values())
req = [r for r in rows if r['req']]; cp = [r for r in rows if r['cp']]
dn = lambda L: sum(kind(r) == 'done' for r in L); rv = lambda L: sum(kind(r) == 'review' for r in L)
pct = lambda a, b: round(100 * a / b) if b else 0
fdone = sum(c['state'] == 'Complete' for c in feats); factive = sum(c['state'] == 'In progress' for c in feats)
mvp_d, mvp_t, mvp_r = dn(req), len(req), rv(req); cp_d, cp_t, cp_r = dn(cp), len(cp), rv(cp)

def fmt(d):
    if not d: return ''
    x = datetime.date.fromisoformat(d); return f"{x.day} {x.strftime('%b %Y')}"
PILL_PM = {'done': 'is-complete', 'review': 'is-active', 'progress': 'is-next', 'todo': 'is-later'}
PILL = {'Complete': 'is-complete', 'In progress': 'is-active', 'Up next': 'is-next', 'Not started': 'is-later'}

# --- dynamic sections ---
active = [c['name'] for c in feats if c['state'] == 'In progress']
upnext = next((c['name'] for c in feats if c['state'] == 'Up next'), None)
take = (f"{pct(mvp_d, mvp_t)}% of MVP-required work is done, rising to {pct(mvp_d + mvp_r, mvp_t)}% once the {mvp_r} {'item' if mvp_r == 1 else 'items'} in code review {'merges' if mvp_r == 1 else 'merge'}. "
        f"{fdone} of 10 features {'is' if fdone == 1 else 'are'} complete. Work is under way on {', '.join(active[:-1]) + ' and ' + active[-1] if len(active) > 1 else active[0]}.")
if upnext: take += f" {upnext} is next."

tiles = f'''<section class="pa-sec" id="progress"><h2>Progress</h2><div class="pa-tiles">
<div class="pa-tile"><span class="pa-tile-label">Features complete</span><span class="pa-tile-num">{fdone} <span class="pa-tile-of">of 10</span></span><span class="pa-tile-note">Complete at 70% of a feature's work items done</span></div>
<div class="pa-tile"><span class="pa-tile-label">Features in progress</span><span class="pa-tile-num">{factive}</span><span class="pa-tile-note">{10 - fdone - factive} not started yet</span></div>
<div class="pa-tile"><span class="pa-tile-label">MVP % complete</span><span class="pa-tile-num">{pct(mvp_d, mvp_t)}%</span><span class="pa-tile-note">{mvp_d} of {mvp_t} MVP-required items. {pct(mvp_d + mvp_r, mvp_t)}% once code in review merges.</span></div>
<div class="pa-tile"><span class="pa-tile-label">Critical path % complete</span><span class="pa-tile-num">{pct(cp_d, cp_t)}%</span><span class="pa-tile-note">{cp_d} of {cp_t} critical-path items. {pct(cp_d + cp_r, cp_t)}% once code in review merges.</span></div>
</div></section>'''

def bar(c):
    segs = ''.join(f'<span style="width:{100 * c[k] / c["total"]:.2f}%;background:{col}"></span>' for k, col in (('done', 'var(--color-fg)'), ('review', 'var(--color-fg-muted)'), ('progress', 'var(--cds-chart-reference)')) if c[k] and c['total'])
    parts = [f"{c['done']} of {c['total']} done ({pct(c['done'], c['total'])}%)"] + ([f"{c['review']} in review"] if c['review'] else []) + ([f"{c['progress']} in progress"] if c['progress'] else [])
    return f'<div class="pa-bar" role="img" aria-label="{c["done"]} done, {c["review"]} in code review, {c["progress"]} in progress, {c["todo"]} to do">{segs}</div><div class="pa-bar-text">{" · ".join(parts)}</div>'
scope_rows = ''.join(f'<tr><td class="pa-order pa-num">{c["order"]}</td><td><div class="pa-fname">{esc(c["name"])}</div><div class="pa-fdesc">{esc(c["desc"])}</div></td><td><span class="pa-pill {PILL[c["state"]]}">{c["state"]}</span></td><td>{bar(c)}</td></tr>' for c in feats)
scope = f'''<section class="pa-sec" id="scope"><h2>Scope and order of delivery</h2>
<p class="pa-sec-intro">The ten features below make up the MVP backlog in Jira, listed in the order we plan to finish them. Each bar counts the work items under that feature, and a feature counts as complete once 70% of them are done.</p>
<div class="pa-legend" aria-hidden="true"><span><i style="background:var(--color-fg)"></i>Done</span><span><i style="background:var(--color-fg-muted)"></i>In code review</span><span><i style="background:var(--cds-chart-reference)"></i>In progress</span><span><i style="background:var(--cds-chart-grid);outline:1px solid var(--color-border-line)"></i>To do</span></div>
<div class="pa-wrap"><table class="pa-table"><thead><tr><th>Order</th><th>Feature</th><th>Status</th><th>Progress</th></tr></thead><tbody>{scope_rows}</tbody></table></div></section>'''

openc = sorted([r for r in cp if kind(r) != 'done'], key=lambda r: ([f[0] for f in FEAT if f[1] == r.get('feature')] or [99])[0] * 1000 + int(r['key'][6:]))
pk = lambda r: 'is-active' if kind(r) == 'review' else 'is-next' if kind(r) == 'progress' else 'is-later'
cp_rows = ''.join(f'<tr><td>{esc(r.get("feature", ""))}</td><td>{esc(r["summary"])}</td><td><span class="pa-pill {pk(r)}">{esc(r["status"])}</span></td><td class="pa-key">{r["key"]}</td></tr>' for r in openc)
crit = f'''<section class="pa-sec" id="critical-path"><h2>Critical path to the pilot</h2>
<p class="pa-sec-intro">{cp_d} of {cp_t} critical-path items are done. These {cp_t - cp_d} open items are the chain where any slip moves the pilot date; {cp_r} are in code review. The NCCPA agreement gates the certification data items.</p>
<div class="pa-wrap"><table class="pa-table"><thead><tr><th>Feature</th><th>Open work item</th><th>Status</th><th>Jira</th></tr></thead><tbody>{cp_rows}</tbody></table></div></section>'''

done = sorted([r for r in rows if r.get('feature') and kind(r) == 'done'], key=lambda r: r['resolved'], reverse=True)
d_rows = ''.join(f'<tr><td class="pa-num">{fmt(r["resolved"])}</td><td>{esc(r["summary"])}</td><td>{esc(r["feature"])}</td><td class="pa-key">{r["key"]}</td></tr>' for r in done[:12])
completed = f'''<section class="pa-sec" id="completed"><h2>Recently completed</h2>
<p class="pa-sec-intro">The 12 most recently finished of {len(done)} completed work items.</p>
<div class="pa-wrap"><table class="pa-table"><thead><tr><th>Finished</th><th>Work item</th><th>Feature</th><th>Jira</th></tr></thead><tbody>{d_rows}</tbody></table></div></section>'''

post_rows = sorted(post_rows, key=lambda r: int(r['key'][6:]))
pm_done = dn(post_rows)
pm_body = ''.join(f'<tr><td>{esc(re.sub(r"^Post-MVP:\s*", "", r["summary"]))}</td><td><span class="pa-pill {PILL_PM[kind(r)]}">{esc(r["status"])}</span></td><td class="pa-key"><a href="{SITE}/browse/{r["key"]}">{r["key"]}</a></td></tr>' for r in post_rows)
postmvp = f'''<section class="pa-sec" id="post-mvp"><h2>After the MVP</h2>
<p class="pa-sec-intro">{len(post_rows)} work item{'' if len(post_rows) == 1 else 's'} labelled post-mvp in Jira. They are not needed for the pilot and are not counted in the MVP or critical path numbers above; {pm_done} {'is' if pm_done == 1 else 'are'} done.</p>
<div class="pa-wrap"><table class="pa-table"><thead><tr><th>Work item</th><th>Status</th><th>Jira</th></tr></thead><tbody>{pm_body}</tbody></table></div></section>''' if post_rows else ''

bykey = {r['key']: r for r in rows}
mrows = ''
mlist = MERGE_LIST
for m in mlist:
    k = re.search(r'SCRUM-\d+', m['title']).group()
    if k in bykey: st, cat = bykey[k]['status'], bykey[k]['cat']
    else: st, cat = EXTRA.get(k, ('Outside the feature backlog', ''))
    cls = 'is-complete' if cat == 'done' else 'is-next' if cat else 'is-later'
    label = st if cat in ('done', '') else st + ' in Jira'
    mrows += f'<tr><td class="pa-num">{fmt(m["merged"])}</td><td><a href="https://github.com/focusconsulting/pa-compact-licensing-platform/pull/{m["pr"]}">#{m["pr"]}</a> {esc(m["title"])}</td><td class="pa-key">{k}</td><td><span class="pa-pill {cls}">{esc(label)}</span></td></tr>'
since = fmt(min(m['merged'] for m in mlist))
merged = f'''<section class="pa-sec" id="merged"><h2>Code merged recently</h2>
<p class="pa-sec-intro">The {len(mlist)} most recent pull requests linked to Jira tickets, merged since {since}.</p>
<div class="pa-wrap"><table class="pa-table"><thead><tr><th>Merged</th><th>Change</th><th>Jira</th><th>Ticket status</th></tr></thead><tbody>{mrows}</tbody></table></div></section>'''

tokens = '''
:root { --color-fg:#1a1a1a; --color-fg-muted:#5c5751; --color-bg:#f7f6f3; --color-panel:#ffffff; --color-border-line:#dfdbd5;
  --cds-chart-grid:#e6e3df; --cds-chart-reference:#bfc3c9; --font-anthropic-sans:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif;
  --font-anthropic-serif:'DM Serif Display',Georgia,serif; --cds-font-size-caption:12.5px; --cds-font-size-body:15px; --cds-font-size-heading:20px;
  --cds-font-size-title:36px; --cds-font-weight-medium:600; --cds-gap-xs:4px; --cds-gap-sm:8px; --cds-gap-md:14px; --cds-gap-lg:20px; --cds-gap-xl:36px;
  --cds-pad-xs:4px; --cds-pad-sm:8px; --cds-pad-md:12px; --cds-pad-lg:18px; --cds-radius:8px; color-scheme:light; }
@media (prefers-color-scheme: dark) { :root { --color-fg:#ecebe8; --color-fg-muted:#a9a49d; --color-bg:#17181a; --color-panel:#212225;
  --color-border-line:#34363a; --cds-chart-grid:#2c2e31; --cds-chart-reference:#6c717a; color-scheme:dark; } }
* { box-sizing:border-box; }
html, body { margin:0; background:var(--color-bg); color:var(--color-fg); }
body { font-family:var(--font-anthropic-sans); font-size:var(--cds-font-size-body); line-height:1.45; }
.pa-page { max-width:1100px; margin:0 auto; padding-block:40px 64px; padding-left:max(16px, env(safe-area-inset-left, 0px)); padding-right:max(16px, env(safe-area-inset-right, 0px)); }
a { color:inherit; }
.pa-asof { font-size:var(--cds-font-size-caption); color:var(--color-fg-muted); margin:0; }
'''
head = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>PA Compact Delivery Status</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>{tokens}{style}</style></head><body><main class="pa-page"><div class="pa">
<header class="pa-head" id="summary"><p class="pa-eyebrow">PA Compact Licensing Platform · Focus Consulting</p><h1 class="pa-title">Delivery status</h1>
<p class="pa-take">{esc(take)}</p><p class="pa-asof">Snapshot as of {AS_OF}, from Jira and GitHub.</p></header>
'''
foot = '''<details class="pa-foot" id="how-to-read"><summary>How to read this page</summary><ul>
<li>This is a snapshot exported on ''' + AS_OF + '''. Work items come from the Jira backlog; an item is done when it is marked Done in Jira, after its code is merged. A feature counts as complete once 70% of its items are done.</li>
<li>MVP % complete counts the work items labelled mvp-required: what the pilot needs. Bars and feature status count every planned work item.</li>
<li>The critical path is the items labelled criticalpath: the chain where any slip moves the pilot date.</li>
<li>Platform foundations is marked complete because its critical items are done.</li>
<li>The order is the planned build sequence, not a set of dates.</li>
</ul></details></div></main></body></html>'''
# 'since-last-meeting' stays in template/static.html as notes for the monthly exec deck; it is not published.
out = head + vision + tiles + scope + crit + postmvp + completed + merged + risks + code + foot
open(args.out, 'w').write(out)
print('wrote', args.out, len(out), 'bytes;', f'MVP {mvp_d}/{mvp_t}, CP {cp_d}/{cp_t}, features {fdone} done {factive} active')
