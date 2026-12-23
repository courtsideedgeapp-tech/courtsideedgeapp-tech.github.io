"""trkmerge.py OLD.json DELTA(.gz or base64) OUT.json
Builds a full Courtside Edge data/tracking.json (v4) from the previous full file and a daily
delta pulled from NBA.com in the desktop browser. Prints one JSON line."""
import sys, json, base64, gzip
old = json.load(open(sys.argv[1]))
raw = open(sys.argv[2], 'rb').read()
D = json.loads(gzip.decompress(raw if raw[:2] == b'\x1f\x8b' else base64.b64decode(raw.strip())))
assert D.get('v') == 'd1', 'not a delta'
out = dict(old)
out['v'] = 4; out['at'] = D['at']; out['season'] = D['season']; out['F'] = D['F']
if len(D['cur']) < 200 or len(D['teams']) != 30: raise SystemExit(json.dumps({'ok': False, 'why': 'delta incomplete', 'players': len(D['cur']), 'teams': len(D['teams'])}))
out['cur'] = D['cur']; out['l5'] = D['l5']; out['teams'] = D['teams']
names = dict(old.get('names') or {}); names.update(D['names']); out['names'] = names
pt = dict(old.get('pt') or {})
for k in ('T', 'D', 'P'):
    if D['pt'].get(k): pt[k] = D['pt'][k]
out['pt'] = pt
since = D['since']
# vs: per-opponent game rows (min >= 12), season averages, positions, names
vs = dict(old.get('vs') or {})
games = dict(vs.get('games') or {}); cg = {t: [r for r in rows if r[1] < since] for t, rows in (games.get('cur') or {}).items()}
for pid, opp, d, mn, pts, reb, ast, f3 in D['G']:
    cg.setdefault(opp, []).append([pid, d, mn, pts, reb, ast, f3])
for t in cg: cg[t].sort(key=lambda r: r[1], reverse=True)
games['cur'] = cg; vs['games'] = games
avg = dict(vs.get('avg') or {}); avg['cur'] = D['avg']; vs['avg'] = avg
pos = dict(vs.get('pos') or {}); pos.update({str(k): v for k, v in D['pos'].items()}); vs['pos'] = pos
vn = dict(vs.get('names') or {}); vn.update(D['gn']); vs['names'] = vn
out['vs'] = vs
# qm: last 20 games per player, [d, m1..m4, p1..p4]
qm = {pid: [e for e in v if e[0] < since] for pid, v in (old.get('qm') or {}).items()}
new = {}
for pid, d, p, mn, pts in D['Q']:
    e = new.setdefault((str(pid), d), [d, 0, 0, 0, 0, 0, 0, 0, 0]); e[p] = mn; e[4 + p] = pts
for (pid, d), e in new.items(): qm.setdefault(pid, []).append(e)
out['qm'] = {pid: sorted(v, key=lambda e: e[0], reverse=True)[:20] for pid, v in qm.items() if v}
txt = json.dumps(out, separators=(',', ':'))
open(sys.argv[3], 'w').write(txt)
print(json.dumps({'ok': True, 'at': D['at'], 'players': len(out['cur']), 'teams': len(out['teams']), 'newGames': len(D['G']), 'qmPlayers': len(out['qm']), 'bytes': len(txt)}))
