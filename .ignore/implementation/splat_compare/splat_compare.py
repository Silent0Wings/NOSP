"""Data-only comparison of the splat line: where each arm wins and loses, per scene and per view.

Reads the per-view timing and quality files of the full runs of ideas 220, 230, 231, 232 and 236.
Writes nothing but its printed report (and a JSON next to this file)."""
import csv
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO = Path(r'C:\Users\Gica\Github_Clones\NOSP-')
OUT = REPO / 'playground' / '_output'
SCENES = ['bonsai', 'truck', 'garden', 'stump']
RUNS = {'230': '230_splat_cells_view_stop', '231': '231_splat_single_onion_cache',
        '232': '232_splat_frustum_cells_view_stop', '236': '236_onion_models_in_frame'}
LEAD = {'230': 'both', '231': 'onion', '232': 'frustum_level', '236': 'miss_trees'}
PARTS = ['decide_ns', 'frustum_ns', 'emit_ns', 'sort_ns', 'blend_ns']
LADDER = [0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20]


def one(pattern):
    hits = glob.glob(str(pattern))
    assert len(hits) == 1, (pattern, hits)
    return hits[0]


def rows(path):
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def med(v):
    return float(np.median(np.asarray(v, dtype=float)))


def spearman(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float)
    if len(a) < 4 or np.std(a) == 0 or np.std(b) == 0:
        return float('nan')
    ra = np.argsort(np.argsort(a)).astype(float); rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def load(run, scene):
    root = OUT / RUNS[run] / 'full'
    t = rows(one(root / f'*_time_{scene}' / f'timing_{scene}.csv'))
    q = rows(one(root / f'*_quality_{scene}' / scene / 'quality.csv'))
    vroot = OUT / RUNS['231' if run == '236' else run] / 'full' / '02_views' / scene
    views = {r['view_id']: r for r in rows(vroot / 'timed.csv')}
    per = defaultdict(lambda: defaultdict(list))   # arm -> view -> rows
    for r in t:
        if r['ok'] != '1':
            continue
        per[r['arm']][r['view_id']].append(r)
    tm = {}
    for arm, vs in per.items():
        tm[arm] = {}
        for v, rr in vs.items():
            d = {'total': med([x['total_ns'] for x in rr]) / 1e6}
            for p in PARTS:
                d[p] = med([x[p] for x in rr]) / 1e6
            if 'model_ns' in rr[0]:
                d['model_ns'] = med([x['model_ns'] for x in rr]) / 1e6
            for k in ('hit', 'rung', 'cells_kept', 'splats_walked', 'route'):
                if k in rr[0]:
                    d[k] = rr[0][k]
            tm[arm][v] = d
    qm = defaultdict(dict)
    for r in q:
        qm[r['arm']][r['view_id']] = r
    return tm, qm, views


def pct(r):
    return (1.0 - r) * 100.0


report = {}
P = print

P('# 1. Every timed arm, per scene: speed against the best constant, and the quality it keeps')
P('(speed: median over the 32 timed views of the per-view time ratio; "won" = views where the arm was faster;')
P(' quality: over the judged views of the same run, dB against the full sort)')
for run in RUNS:
    P(f'\n## Idea {run}')
    P('arm | scene | vs best constant | views won | vs 220 arm | vs full sort | median dB | worst dB | dB under best constant (median)')
    for scene in SCENES:
        tm, qm, views = load(run, scene)
        base = tm['const_best']
        for arm in sorted(tm):
            if arm in ('const_best',):
                continue
            vs = sorted(set(tm[arm]) & set(base))
            rc = [tm[arm][v]['total'] / base[v]['total'] for v in vs]
            r3 = [tm[arm][v]['total'] / tm['base_t03'][v]['total'] for v in vs]
            rf = [tm[arm][v]['total'] / tm['full'][v]['total'] for v in vs]
            ps = [float(r['psnr_vs_full']) for r in qm.get(arm, {}).values()]
            pc = [float(qm[arm][v]['psnr_vs_full']) - float(qm['const_best'][v]['psnr_vs_full'])
                  for v in qm.get(arm, {}) if v in qm['const_best']]
            won = sum(1 for x in rc if x < 1.0)
            line = (f'{arm} | {scene} | {pct(med(rc)):+.2f} % | {won}/{len(rc)} | {pct(med(r3)):+.2f} % | '
                    f'{pct(med(rf)):+.2f} % | ' + (f'{med(ps):.2f} | {min(ps):.2f} | {med(pc):+.2f}' if ps else '- | - | -'))
            P(line)
            report[f'{run}/{scene}/{arm}'] = {'vs_const_pct': pct(med(rc)), 'won': won, 'n': len(rc),
                                               'vs_220_pct': pct(med(r3)), 'vs_full_pct': pct(med(rf)),
                                               'median_db': med(ps) if ps else None, 'worst_db': min(ps) if ps else None}

P('\n# 2. Lead arm of each idea, view by view: where it wins and where it loses')
for run in RUNS:
    arm = LEAD[run]
    P(f'\n## Idea {run}, arm {arm} against the best constant of the scene')
    for scene in SCENES:
        tm, qm, views = load(run, scene)
        base = tm['const_best']
        vs = sorted(set(tm[arm]) & set(base))
        feat = []
        for v in vs:
            a = tm[arm][v]; b = base[v]
            vw = views.get(v, {})
            walked = float(a.get('splats_walked', 0) or 0); wbase = float(b.get('splats_walked', 0) or 0)
            qa = qm[arm].get(v); qb = qm['const_best'].get(v)
            feat.append({'v': v, 'ratio': a['total'] / b['total'], 'band': vw.get('band', '?'),
                         'elev': float(vw.get('elevation_deg', 'nan')), 'azim': float(vw.get('azimuth_deg', 'nan')),
                         'rung': int(a.get('rung', -1)), 'hit': a.get('hit', '?'), 'route': a.get('route', ''),
                         'walk_share': walked / wbase if wbase else float('nan'),
                         'cells': int(a.get('cells_kept', 0) or 0),
                         'base_ms': b['total'],
                         'db': float(qa['psnr_vs_full']) if qa else float('nan'),
                         'db_const': float(qb['psnr_vs_full']) if qb else float('nan'),
                         'd_blend': a['blend_ns'] - b['blend_ns'], 'd_front': sum(a[p] - b[p] for p in PARTS[:4]),
                         'model': a.get('model_ns', 0.0)})
        r = [f['ratio'] for f in feat]
        lost = [f for f in feat if f['ratio'] >= 1.0]
        P(f'\n### {scene}: median {pct(med(r)):+.2f} %, best view {pct(min(r)):+.2f} %, worst view {pct(max(r)):+.2f} %, '
          f'won {len(feat) - len(lost)} of {len(feat)}')
        # splits
        def split(name, key):
            groups = defaultdict(list)
            for f in feat:
                groups[key(f)].append(f['ratio'])
            P(f'  by {name}: ' + '; '.join(f'{k}: {pct(med(g)):+.2f} % (won {sum(1 for x in g if x < 1)}/{len(g)})'
                                         for k, g in sorted(groups.items(), key=lambda kv: str(kv[0]))))
        split('distance band', lambda f: f['band'])
        split('stop level picked (rung)', lambda f: f['rung'])
        split('cache', lambda f: f"hit={f['hit']}" + (f" route={f['route']}" if f['route'] else ''))
        em = med([f['elev'] for f in feat])
        split('camera height', lambda f: 'high' if f['elev'] >= em else 'low')
        wm = med([f['walk_share'] for f in feat])
        split('splats walked', lambda f: 'fewer' if f['walk_share'] <= wm else 'more')
        P(f'  splats walked: median share of all splats {med([f["walk_share"] for f in feat]) * 100:.1f} %')
        P('  rank link with the time ratio (-1 to 1; negative = more of it makes the arm faster): '
          + ', '.join(f'{n} {spearman([f[k] for f in feat], r):+.2f}' for n, k in
                      [('rung', 'rung'), ('walk share', 'walk_share'), ('height', 'elev'), ('frame cost', 'base_ms'),
                       ('dB given up', 'db')]))
        P(f'  time moved, median ms per frame: blend {med([f["d_blend"] for f in feat]):+.3f}, '
          f'everything before the blend {med([f["d_front"] for f in feat]):+.3f}'
          + (f', model {med([f["model"] for f in feat]):.3f}' if any(f['model'] for f in feat) else ''))
        P(f'  quality: arm median {np.nanmedian([f["db"] for f in feat]):.2f} dB against best constant '
          f'{np.nanmedian([f["db_const"] for f in feat]):.2f} dB on the timed views')
        for f in sorted(lost, key=lambda f: -f['ratio'])[:6]:
            P(f'  LOST view {f["v"]}: {pct(f["ratio"]):+.2f} %, band {f["band"]}, height {f["elev"]:.0f} deg, rung {f["rung"]}, '
              f'hit {f["hit"]}, walked {f["walk_share"] * 100:.0f} %, blend {f["d_blend"]:+.2f} ms, before blend {f["d_front"]:+.2f} ms')
        report[f'{run}/{scene}/lead'] = {'median': pct(med(r)), 'best': pct(min(r)), 'worst': pct(max(r)),
                                         'won': len(feat) - len(lost), 'n': len(feat)}

P('\n# 3. Time by part, median ms per frame (timed views), idea 232 and idea 236')
for run in ('232', '236', '231', '230'):
    for scene in SCENES:
        tm, qm, views = load(run, scene)
        P(f'\n{run} {scene}: arm | total | decide | frustum | emit | sort | blend | blend share' + (' | model' if run in ('231', '236') else ''))
        for arm in sorted(tm):
            if arm.endswith('_twin'):
                continue
            d = tm[arm]
            tot = med([x['total'] for x in d.values()])
            parts = [med([x[p] for x in d.values()]) for p in PARTS]
            extra = f' | {med([x.get("model_ns", 0) for x in d.values()]):.3f}' if run in ('231', '236') else ''
            P(f'  {arm} | {tot:.2f} | ' + ' | '.join(f'{p:.3f}' for p in parts) + f' | {parts[4] / tot * 100:.1f} %' + extra)

P('\n# 4. The trade: what each stop level costs in dB (truth files of idea 232, calibration + training views)')
for scene in SCENES:
    root = OUT / RUNS['232'] / 'full'
    tr = []
    for sub in ('truth_calib', 'truth_train'):
        tr += rows(one(root / f'*_truth_{scene}' / scene / sub / 'truth.csv'))
    P(f'\n{scene} ({len(tr)} views): stop level | median dB | worst dB | views under 30 dB | views under 28 dB | views under 25 dB')
    for i, lv in enumerate(LADDER):
        ps = np.array([float(r[f'psnr_{i}']) for r in tr])
        P(f'  {lv:g} | {np.median(ps):.2f} | {ps.min():.2f} | {(ps < 30).sum()} | {(ps < 28).sum()} | {(ps < 25).sum()}')
    best = [max([i for i in range(8) if float(r[f'psnr_{i}']) >= 30.0], default=-1) for r in tr]
    P('  loosest level that still holds 30 dB, share of views: ' + ', '.join(
        f'{("none" if i < 0 else LADDER[i])}: {best.count(i) * 100 / len(best):.0f} %' for i in sorted(set(best))))
    for floor in (28.0, 25.0):
        b2 = [max([i for i in range(8) if float(r[f'psnr_{i}']) >= floor], default=-1) for r in tr]
        P(f'  loosest level that still holds {floor:g} dB, share of views: ' + ', '.join(
            f'{("none" if i < 0 else LADDER[i])}: {b2.count(i) * 100 / len(b2):.0f} %' for i in sorted(set(b2))))

P('\n# 5. Winner 220: time against the full sort by stop level (its own run, its own views)')
for scene in SCENES:
    root = OUT / '220_opacity_stop_real_scenes' / 'full'
    t = rows(one(root / f'*_time_{scene}' / f'timing_{scene}.csv'))
    q = rows(one(root / f'*_quality_{scene}' / scene / 'quality.csv'))
    per = defaultdict(lambda: defaultdict(list))
    for r in t:
        per[r['arm']][r['view_id']].append(float(r['total_ns']))
    P(f'\n{scene}: arm | faster than full | median dB | worst dB')
    for arm in sorted(per):
        if arm.startswith('full'):
            continue
        rr = [med(per[arm][v]) / med(per['full'][v]) for v in per[arm]]
        ps = [float(r['psnr_vs_full']) for r in q if r['arm'] == arm]
        P(f'  {arm} | {pct(med(rr)):+.2f} % | {med(ps):.2f} | {min(ps):.2f}')

json.dump(report, open(Path(__file__).with_name('splat_compare.json'), 'w'), indent=1)
