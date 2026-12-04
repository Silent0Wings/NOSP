"""List pairs of neighbouring figures in the winner chapters that could share one row (owner, 2026-12-03).

A candidate: two results figures (a nospchart, a pie, or a single-picture figure that is not a strip, pipeline,
poster or gate diagram) in the same subsection, with at most two short lead-in lines between them and neither
already in a row. Pictures wider than 2.6 times their height are left out (multi-panel strips)."""
import re
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKIP = ('steps', 'pipe', 'poster', 'gate', 'arch', 'state', 'flow')


def png_aspect(path):
    for base in (HERE, HERE.parent, HERE.parent / 'diagrams', HERE.parents[2]):
      for ext in ('', '.png'):
        p = base / (path + ext)
        if p.exists() and p.suffix == '.png':
            with open(p, 'rb') as fh:
                head = fh.read(24)
            w, h = struct.unpack('>II', head[16:24])
            return w / h
    return None


def figures(lines):
    out, i, row = [], 0, False
    while i < len(lines):
        t = lines[i].lstrip()
        if t.startswith('\\begin{nospchartrow}'):
            row = True
        if t.startswith('\\end{nospchartrow}'):
            row = False
        if t.startswith('\\subsection') or t.startswith('\\section'):
            out.append(('SECTION', i, i, None, None))
        kind = None
        if t.startswith('\\begin{nospchart}'):
            kind, endtok = 'chart', '\\end{nospchart}'
        elif t.startswith('\\nosppie{'):
            kind, endtok = 'pie', None
        elif t.startswith('\\begin{figure}'):
            kind, endtok = 'figure', '\\end{figure}'
        elif t.startswith('\\begin{nosppipeline}') or t.startswith('\\winnerposter'):
            kind, endtok = 'other', '\\end{nosppipeline}' if 'nosppipeline' in t else None
        if kind:
            j = i
            if endtok:
                while endtok not in lines[j]:
                    j += 1
            block = '\n'.join(lines[i:j + 1])
            m = re.search(r'\\label\{fig:([^}]+)\}', block)
            label = m.group(1) if m else None
            ok = kind in ('chart', 'pie') and not row
            if kind == 'figure' and not row and label and not any(k in label for k in SKIP):
                imgs = re.findall(r'\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}', block)
                tikz = '\\begin{tikzpicture}' in block
                if len(imgs) == 1:
                    a = png_aspect(imgs[0])
                    ok = a is not None and a <= 2.6 and 'steps' not in imgs[0]
                elif not imgs and tikz and 'nosp/gate' not in block and 'diamond' not in block:
                    ok = True
            out.append((kind if ok else 'other', i, j, label, block))
            i = j + 1
            continue
        i += 1
    return out


for f in sorted((HERE / 'winners').glob('[0-9]*.tex')):
    lines = f.read_text(encoding='utf-8').split('\n')
    figs = figures(lines)
    for a, b in zip(figs, figs[1:]):
        if a[0] in ('SECTION', 'other') or b[0] in ('SECTION', 'other'):
            continue
        between = [l.strip() for l in lines[a[2] + 1:b[1]] if l.strip() and not l.strip().startswith('%')]
        if len(between) > 4 or any(len(l) > 400 or l.startswith(('\\begin', '\\paragraph', '\\item', '\\end'))
                                   for l in between):
            continue
        print(f.name.split('_')[0], a[3], b[3], a[0], b[0])
