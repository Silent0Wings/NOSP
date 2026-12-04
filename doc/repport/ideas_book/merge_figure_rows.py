"""Move figure B into the same row as figure A (owner, 2026-12-03: "figures collapse when logical to do so").

Usage: python merge_figure_rows.py <chapter id> <label A> <label B> [...more pairs as A B]
A and B are figure labels in winners/<id>_*.tex (without "fig:"). A may already sit in a nospchartrow. A figure is a
nospchart, a \\nosppie, or a \\begin{figure} that holds one \\includegraphics and a caption. B's one-line lead-in
("\\Cref{fig:B} ...") moves up to A's lead-in. The row gets one slot per figure, in A, B order.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find_block(lines, label):
    li = next(i for i, l in enumerate(lines) if '\\label{fig:%s}' % label in l)
    for i in range(li, -1, -1):
        t = lines[i].lstrip()
        if t.startswith('\\begin{nospchart}') or t.startswith('\\nosppie{'):
            kind, start = ('chart' if t.startswith('\\begin{nospchart}') else 'pie'), i
            break
        if t.startswith('\\begin{figure}'):
            kind, start = 'figure', i
            break
    end = start
    if kind == 'chart':
        while '\\end{nospchart}' not in lines[end]:
            end += 1
    elif kind == 'figure':
        while '\\end{figure}' not in lines[end]:
            end += 1
    while end + 1 < len(lines) and lines[end + 1].lstrip().startswith('% source'):
        end += 1
    return kind, start, end


def in_row(lines, start):
    for i in range(start, -1, -1):
        if lines[i].startswith('\\end{nospchartrow}'):
            return None
        if lines[i].startswith('\\begin{nospchartrow}'):
            j = i
            while not lines[j].startswith('\\end{nospchartrow}'):
                j += 1
            return i, j
    return None


def as_row_item(block, kind):
    if kind != 'figure':
        return block
    text = '\n'.join(block)
    imgs = re.findall(r'\\includegraphics(\[[^\]]*\])?\{([^}]*)\}', text)
    if not imgs and '\\begin{tikzpicture}' in text and '\\begin{minipage}' not in text:
        # a drawn figure: shrink the whole picture to the slot
        t0 = text.index('\\begin{tikzpicture}')
        t1 = text.index('\\end{tikzpicture}') + len('\\end{tikzpicture}')
        cap_start = text.index('\\caption')
        cap_end = text.index('\\end{figure}')
        rest = text[cap_end + len('\\end{figure}'):].strip('\n')
        out = ['\\begin{minipage}[t]{\\nsprowwd}\\centering',
               '\\resizebox{\\linewidth}{!}{%', text[t0:t1] + '}',
               text[cap_start:cap_end].strip(), '\\end{minipage}\\hfill']
        if rest:
            out.extend(rest.split('\n'))
        return out
    if len(imgs) != 1 or '\\begin{minipage}' in text:
        raise SystemExit('figure is not a single picture: cannot put it in a row')
    path = imgs[0][1]
    cap_start = text.index('\\caption')
    cap_end = text.index('\\end{figure}')
    caption = text[cap_start:cap_end].strip()
    rest = text[cap_end + len('\\end{figure}'):].strip('\n')
    out = ['\\begin{minipage}[t]{\\nsprowwd}\\centering',
           '\\includegraphics[width=\\linewidth,height=.34\\textheight,keepaspectratio]{%s}' % path,
           caption, '\\end{minipage}\\hfill']
    if rest:
        out.extend(rest.split('\n'))
    return out


def lead_index(lines, start, label):
    i = start - 1
    while i >= 0 and not lines[i].strip():
        i -= 1
    if i >= 0 and lines[i].lstrip().startswith('\\Cref{fig:%s}' % label) and len(lines[i]) < 300:
        return i
    return None


def merge(chapter, a, b):
    f = next((HERE / 'winners').glob('%s_*.tex' % chapter))
    lines = f.read_text(encoding='utf-8').split('\n')
    kb, sb, eb = find_block(lines, b)
    block_b = lines[sb:eb + 1]
    lb = lead_index(lines, sb, b)
    lead_b = lines[lb].strip() if lb is not None else None
    cut_from = lb if lb is not None else sb
    del lines[cut_from:eb + 1]
    # tidy a double blank line left behind
    if 0 < cut_from < len(lines) and not lines[cut_from].strip() and not lines[cut_from - 1].strip():
        del lines[cut_from]
    ka, sa, ea = find_block(lines, a)
    row = in_row(lines, sa)
    item_b = as_row_item(block_b, kb)
    if row:
        r0, r1 = row
        n = int(re.search(r'\{(\d+)\}', lines[r0]).group(1))
        lines[r0] = '\\begin{nospchartrow}{%d}' % (n + 1)
        lines[r1:r1] = item_b
        top = r0
    else:
        item_a = as_row_item(lines[sa:ea + 1], ka)
        lines[sa:ea + 1] = ['\\begin{nospchartrow}{2}'] + item_a + item_b + ['\\end{nospchartrow}']
        top = sa
    if lead_b:
        la = None
        i = top - 1
        while i >= 0 and not lines[i].strip():
            i -= 1
        if i >= 0 and lines[i].lstrip().startswith('\\Cref{fig:'):
            la = i
        if la is not None:
            lines[la] = lines[la].rstrip() + ' ' + lead_b
        else:
            lines[top:top] = [lead_b, '']
    with open(f, 'w', encoding='utf-8', newline='') as fh:
        fh.write('\n'.join(lines))
    print('merged', chapter, a, '+', b)


if __name__ == '__main__':
    args = sys.argv[1:]
    chapter = args[0]
    for k in range(1, len(args), 2):
        merge(chapter, args[k], args[k + 1])
