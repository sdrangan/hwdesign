"""Step a 3x3 systolic array through C = A·B, cycle by cycle, in both dataflows.

    python systolic_steps.py              # TikZ frames -> PNGs and animated GIFs
    python systolic_steps.py --check      # simulate and check against numpy only

Two dataflows, simulated register by register (not from a formula), each checked
against numpy's A @ B:

  * output-stationary (Waveflow's SystolicEngine): PE (i, j) holds c[i][j].  Row i of A
    enters from the left, i steps late; column j of B from the top, j steps late; each
    operand moves one PE a step.  PE (i, j) sees a[i][k] and b[k][j] at step k + i + j.
  * weight-stationary (the TPU's): PE (k, j) holds the weight b[k][j], preloaded.  Column
    k of A enters row k from the left, k steps late; the partial sums move down a PE a step
    and c[i][j] leaves the bottom of column j at step i + (K-1) + j.  Again the PE in row
    k, column j sees operand k of vector i at step i + k + j.

Writes, next to this file:

  systolic_steps.tex                 one tikzpicture per frame (built here, kept for reference)
  sys_os_<t>.png, sys_ws_<t>.png     one frame per step, 200 dpi, for the slides
  sys_os.gif, sys_ws.gif             the same frames animated

The slide builder (tools/build_arrays_slides.py) imports simulate_os / simulate_ws for the
step tables, so the numbers on the slides are the ones simulated here.

Needs numpy and Pillow; for the frames pdflatex (with TikZ and the standalone class) and
pdftocairo.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent

#: The example.  Small integers, so every partial sum fits in a PE on a slide.
A = np.array([[1, 2, 3],
              [4, 5, 6],
              [7, 8, 9]])
B = np.array([[1, 0, 2],
              [0, 1, 1],
              [1, 1, 0]])


# ------------------------------------------------------------------ simulation ---
@dataclass
class Frame:
    """The array after step t: what each PE's registers hold."""
    t: int
    a: list                     # a[r][c]: the A operand in PE (r, c) this step, or None
    b: list                     # OS: the B operand in each PE; WS: unused (None)
    acc: list                   # OS: the running c[i][j]; WS: the partial sum leaving the PE
    w: list | None              # WS: the stationary weight
    k: list                     # the inner index each PE worked on this step, or None
    i: list                     # WS: the vector (row of A) each PE worked on, or None
    out: dict = field(default_factory=dict)   # WS: c[i][j] that has left the array so far
    feed_a: list = field(default_factory=list)  # per row: the next values waiting, nearest first
    feed_b: list = field(default_factory=list)  # OS, per column: the next values waiting


def _grid(n, m, v=None):
    return [[v] * m for _ in range(n)]


def _feed(seq_at, rows, t, depth):
    """The values waiting to enter each row, for steps t+1 .. t+depth (None = a gap)."""
    return [[seq_at(r, s) for s in range(t + 1, t + 1 + depth)] for r in range(rows)]


def simulate_os(A, B):
    """Output-stationary: returns the frames for steps 0 .. T-1, and C as the PEs hold it."""
    M, K = A.shape
    _, N = B.shape
    a_in = lambda i, t: int(A[i, t - i]) if 0 <= t - i < K else None    # noqa: E731
    b_in = lambda j, t: int(B[t - j, j]) if 0 <= t - j < K else None    # noqa: E731
    ar, br, acc = _grid(M, N), _grid(M, N), _grid(M, N, 0)
    kk = _grid(M, N)
    frames = []
    T = K + M + N - 2
    for t in range(T):
        # every register takes its left (top) neighbour's old value; the edge takes the feed
        ar = [[a_in(i, t) if j == 0 else ar[i][j - 1] for j in range(N)] for i in range(M)]
        br = [[b_in(j, t) if i == 0 else br[i - 1][j] for j in range(N)] for i in range(M)]
        kk = _grid(M, N)
        for i in range(M):
            for j in range(N):
                if ar[i][j] is not None and br[i][j] is not None:
                    acc[i][j] += ar[i][j] * br[i][j]
                    kk[i][j] = t - i - j
        frames.append(Frame(t, ar, br, [row[:] for row in acc], None, kk, _grid(M, N),
                            feed_a=_feed(a_in, M, t, K + M),
                            feed_b=_feed(b_in, N, t, K + N)))
    C = np.array(acc)
    assert (C == A @ B).all(), "output-stationary array disagrees with A @ B"
    for f in frames:            # the schedule: PE (i, j) works on k = t - i - j
        for i in range(M):
            for j in range(N):
                assert f.k[i][j] == (f.t - i - j if 0 <= f.t - i - j < K else None)
    return frames, C


def simulate_ws(A, B):
    """Weight-stationary: PE (k, j) holds B[k][j]; returns the frames and C as it left."""
    M, K = A.shape
    _, N = B.shape
    w = [[int(B[k, j]) for j in range(N)] for k in range(K)]
    a_in = lambda k, t: int(A[t - k, k]) if 0 <= t - k < M else None    # noqa: E731
    ar = _grid(K, N)
    vec = _grid(K, N)              # which row of A the operand in each PE belongs to
    ps = _grid(K, N)               # the partial sum each PE sends down
    out = {}
    frames = []
    T = M + K + N - 2
    for t in range(T):
        old_ar, old_vec, old_ps = ar, vec, ps
        ar = [[a_in(k, t) if j == 0 else old_ar[k][j - 1] for j in range(N)] for k in range(K)]
        vec = [[(t - k if a_in(k, t) is not None else None) if j == 0 else old_vec[k][j - 1]
                for j in range(N)] for k in range(K)]
        ps = _grid(K, N)
        kk, ii = _grid(K, N), _grid(K, N)
        for k in range(K):
            for j in range(N):
                if ar[k][j] is None:
                    continue
                above = 0 if k == 0 else old_ps[k - 1][j]
                assert above is not None, "a partial sum missed its operand"
                ps[k][j] = above + ar[k][j] * w[k][j]
                kk[k][j], ii[k][j] = k, vec[k][j]
                assert vec[k][j] == t - k - j      # vector i reaches row k, column j at i + k + j
        for j in range(N):
            if ps[K - 1][j] is not None:
                out[(vec[K - 1][j], j)] = (ps[K - 1][j], t)
        frames.append(Frame(t, ar, None, ps, w, kk, ii, out=dict(out),
                            feed_a=_feed(a_in, K, t, M + K)))
    C = np.zeros((M, N), dtype=int)
    for (i, j), (v, t) in out.items():
        C[i, j] = v
        assert t == i + (K - 1) + j, "c[i][j] should leave at step i + K-1 + j"
    assert len(out) == M * N and (C == A @ B).all(), "weight-stationary array disagrees"
    return frames, C


# ------------------------------------------------------------------- drawing ---
PE, GAP = 1.75, 0.55          # PE box side and the space between boxes (cm)
PITCH = PE + GAP

PREAMBLE = r"""% Frames of a 3x3 systolic array, one tikzpicture per page.  Written by
% systolic_steps.py: edit that script, not this file.
\documentclass[tikz,border=6pt]{standalone}
\usepackage[scaled=0.92]{helvet}
\renewcommand{\familydefault}{\sfdefault}
\definecolor{violet}{HTML}{57068C}
\definecolor{tint}{HTML}{EEE6F3}
\definecolor{teal}{HTML}{00857C}
\definecolor{tealtint}{HTML}{DCEFEC}
\definecolor{slate}{HTML}{2F6FA8}
\definecolor{slatetint}{HTML}{EAF0F7}
\definecolor{amber}{HTML}{B4530F}
\definecolor{ambertint}{HTML}{FCEEE3}
\definecolor{ink}{HTML}{262626}
\definecolor{muted}{HTML}{6E6E6E}
\definecolor{grid}{HTML}{D9D9DE}
\tikzset{
  >=stealth,
  every picture/.style={line width=0.7pt, ink},
  pe/.style={draw=violet, minimum width=1.75cm, minimum height=1.75cm, rounded corners=2pt},
  idle/.style={pe, fill=white},
  busy/.style={pe, fill=tealtint, draw=teal, line width=1.3pt},
  opa/.style={fill=slatetint, draw=slate, text=slate, font=\small\bfseries,
              minimum width=0.62cm, minimum height=0.42cm, inner sep=1pt, rounded corners=1pt},
  opb/.style={fill=ambertint, draw=amber, text=amber, font=\small\bfseries,
              minimum width=0.62cm, minimum height=0.42cm, inner sep=1pt, rounded corners=1pt},
  wait/.style={opa, fill=white, draw=grid},
  waitb/.style={opb, fill=white, draw=grid},
  gap/.style={font=\small, text=grid},
}
\begin{document}
"""


def _v(x):
    return "" if x is None else str(x)


def _pe_xy(r, c):
    return c * PITCH, -r * PITCH


def _queue(lines, x0, y0, dx, dy, values, style, waitstyle):
    """Waiting operands, nearest the array first, as chips; gaps as faint dots (left queues)."""
    for q, v in enumerate(values):
        x, y = x0 + q * dx, y0 + q * dy
        if v is None:
            if dy == 0:
                lines.append(rf"\node[gap] at ({x:.2f},{y:.2f}) {{$\cdot$}};")
        else:
            lines.append(rf"\node[{waitstyle}] at ({x:.2f},{y:.2f}) {{{v}}};")


def _header(lines, title, sub, width):
    lines.append(rf"\node[anchor=west, font=\Large\bfseries, text=violet] at (-3.6,3.55) "
                 rf"{{{title}}};")
    lines.append(rf"\node[anchor=west, font=\small, text=muted] at (-3.6,3.0) {{{sub}}};")
    lines.append(rf"\path (-3.6,4.0) rectangle ({width:.2f},-7.6);")   # fixed canvas


def frame_os(f, K, final=False):
    M, N = len(f.acc), len(f.acc[0])
    lines = [r"\begin{tikzpicture}"]
    t_txt = "done: C stays in the array, then is read out" if final else f"step {f.t}"
    _header(lines, rf"Output-stationary \quad {t_txt}",
            r"PE $(i,j)$ keeps $c_{ij}$; $A$ moves right, $B$ moves down; "
            r"PE $(i,j)$ adds $a_{ik}b_{kj}$ at step $k+i+j$", N * PITCH + 1.0)
    for i in range(M):
        for j in range(N):
            x, y = _pe_xy(i, j)
            k = None if final else f.k[i][j]
            lines.append(rf"\node[{'busy' if k is not None else 'idle'}] (p{i}{j}) at "
                         rf"({x:.2f},{y:.2f}) {{}};")
            lines.append(rf"\node[font=\LARGE\bfseries, text=violet] at ({x:.2f},{y - 0.12:.2f}) "
                         rf"{{{f.acc[i][j]}}};")
            if not final:
                if f.a[i][j] is not None:
                    lines.append(rf"\node[opa] at ({x - 0.5:.2f},{y + 0.58:.2f}) {{{f.a[i][j]}}};")
                if f.b[i][j] is not None:
                    lines.append(rf"\node[opb] at ({x + 0.5:.2f},{y + 0.58:.2f}) {{{f.b[i][j]}}};")
                if k is not None:
                    lines.append(rf"\node[font=\scriptsize, text=teal] at ({x:.2f},{y - 0.66:.2f})"
                                 rf" {{$k={k}$}};")
            lines.append(rf"\node[font=\scriptsize, text=muted, anchor=north east] at "
                         rf"({x + PE / 2 - 0.04:.2f},{y - PE / 2 + 0.33:.2f}) {{}};")
    # arrows between PEs
    for i in range(M):
        for j in range(N - 1):
            lines.append(rf"\draw[->, slate] (p{i}{j}.east) -- (p{i}{j + 1}.west);")
    for i in range(M - 1):
        for j in range(N):
            lines.append(rf"\draw[->, amber] (p{i}{j}.south) -- (p{i + 1}{j}.north);")
    if not final:
        for i in range(M):
            x, y = _pe_xy(i, 0)
            lines.append(rf"\draw[->, slate] ({x - PE / 2 - 0.45:.2f},{y:.2f}) -- "
                         rf"(p{i}0.west);")
            _queue(lines, x - PE / 2 - 0.85, y, -0.72, 0, f.feed_a[i][:4], "opa", "wait")
            lines.append(rf"\node[font=\small, text=slate, anchor=east] at "
                         rf"({x - PE / 2 - 3.55:.2f},{y:.2f}) {{row {i} of $A$}};")
        for j in range(N):
            x, y = _pe_xy(0, j)
            lines.append(rf"\draw[->, amber] ({x:.2f},{y + PE / 2 + 0.4:.2f}) -- (p0{j}.north);")
            _queue(lines, x, y + PE / 2 + 0.72, 0, 0.5, f.feed_b[j][:2], "opb", "waitb")
    # legend
    lx, ly = -3.6, -(M - 1) * PITCH - PE / 2 - 0.9
    lines.append(rf"\node[opa, anchor=west] at ({lx:.2f},{ly:.2f}) {{a}};")
    lines.append(rf"\node[anchor=west, font=\small] at ({lx + 0.7:.2f},{ly:.2f}) "
                 r"{operand of $A$ in the PE};")
    lines.append(rf"\node[opb, anchor=west] at ({lx + 4.4:.2f},{ly:.2f}) {{b}};")
    lines.append(rf"\node[anchor=west, font=\small] at ({lx + 5.1:.2f},{ly:.2f}) "
                 r"{operand of $B$};")
    lines.append(rf"\node[anchor=west, font=\small\bfseries, text=violet] at "
                 rf"({lx + 7.6:.2f},{ly:.2f}) {{12}};")
    lines.append(rf"\node[anchor=west, font=\small] at ({lx + 8.1:.2f},{ly:.2f}) "
                 r"{running sum $c_{ij}$};")
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


def frame_ws(f, M, preload=False):
    K, N = len(f.w), len(f.w[0])
    lines = [r"\begin{tikzpicture}"]
    t_txt = "weights preloaded" if preload else f"step {f.t}"
    _header(lines, rf"Weight-stationary \quad {t_txt}",
            r"PE $(k,j)$ keeps $b_{kj}$; $A$ moves right, partial sums move down; "
            r"$c_{ij}$ leaves column $j$ at step $i+2+j$", N * PITCH + 1.0)
    for k in range(K):
        for j in range(N):
            x, y = _pe_xy(k, j)
            busy = not preload and f.k[k][j] is not None
            lines.append(rf"\node[{'busy' if busy else 'idle'}] (p{k}{j}) at ({x:.2f},{y:.2f}) {{}};")
            lines.append(rf"\node[opb, minimum width=0.9cm, minimum height=0.55cm, "
                         rf"font=\large\bfseries] at ({x + 0.3:.2f},{y + 0.38:.2f}) {{{f.w[k][j]}}};")
            if not preload and f.a[k][j] is not None:
                lines.append(rf"\node[opa] at ({x - 0.5:.2f},{y + 0.38:.2f}) {{{f.a[k][j]}}};")
            if busy:
                lines.append(rf"\node[font=\Large\bfseries, text=violet] at ({x:.2f},{y - 0.22:.2f}) "
                             rf"{{{f.acc[k][j]}}};")
                lines.append(rf"\node[font=\scriptsize, text=teal] at "
                             rf"({x:.2f},{y - 0.66:.2f}) {{$i={f.i[k][j]}$}};")
    for k in range(K):
        for j in range(N - 1):
            lines.append(rf"\draw[->, slate] (p{k}{j}.east) -- (p{k}{j + 1}.west);")
    for k in range(K - 1):
        for j in range(N):
            lines.append(rf"\draw[->, violet] (p{k}{j}.south) -- (p{k + 1}{j}.north);")
    for j in range(N):
        x, y = _pe_xy(K - 1, j)
        lines.append(rf"\draw[->, violet] (p{K - 1}{j}.south) -- ({x:.2f},{y - PE / 2 - 0.35:.2f});")
    for k in range(K):
        x, y = _pe_xy(k, 0)
        lines.append(rf"\draw[->, slate] ({x - PE / 2 - 0.45:.2f},{y:.2f}) -- (p{k}0.west);")
        feed = [None] * 4 if preload and False else f.feed_a[k][:4]
        if preload:
            feed = [int(A[s - k, k]) if 0 <= s - k < M else None for s in range(0, 4)]
        _queue(lines, x - PE / 2 - 0.85, y, -0.72, 0, feed, "opa", "wait")
        lines.append(rf"\node[font=\small, text=slate, anchor=east] at "
                     rf"({x - PE / 2 - 3.55:.2f},{y:.2f}) {{col {k} of $A$}};")
    # outputs that have left the array, under their column
    for j in range(N):
        x, y = _pe_xy(K - 1, j)
        got = sorted((i, v) for (i, jj), (v, _) in f.out.items() if jj == j) if not preload else []
        for q, (i, v) in enumerate(got):
            lines.append(rf"\node[font=\small, text=violet, anchor=north] at "
                         rf"({x:.2f},{y - PE / 2 - 0.4 - 0.48 * q:.2f}) "
                         rf"{{$c_{{{i}{j}}}={v}$}};")
    lx, ly = -3.6, -(K - 1) * PITCH - PE / 2 - 2.35
    lines.append(rf"\node[opa, anchor=west] at ({lx:.2f},{ly:.2f}) {{a}};")
    lines.append(rf"\node[anchor=west, font=\small] at ({lx + 0.7:.2f},{ly:.2f}) "
                 r"{operand of $A$};")
    lines.append(rf"\node[opb, anchor=west] at ({lx + 3.4:.2f},{ly:.2f}) {{w}};")
    lines.append(rf"\node[anchor=west, font=\small] at ({lx + 4.1:.2f},{ly:.2f}) "
                 r"{stationary weight $b_{kj}$};")
    lines.append(rf"\node[anchor=west, font=\small\bfseries, text=violet] at "
                 rf"({lx + 8.0:.2f},{ly:.2f}) {{12}};")
    lines.append(rf"\node[anchor=west, font=\small] at ({lx + 8.5:.2f},{ly:.2f}) "
                 r"{partial sum sent down};")
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


def all_frames():
    """[(name, tikz)] in page order."""
    fo, _ = simulate_os(A, B)
    fw, _ = simulate_ws(A, B)
    K = A.shape[1]
    pages = []
    blank_os = Frame(-1, [[None] * 3 for _ in range(3)], [[None] * 3 for _ in range(3)],
                     [[0] * 3 for _ in range(3)], None, [[None] * 3 for _ in range(3)],
                     [[None] * 3 for _ in range(3)],
                     feed_a=[[int(A[i, s - i]) if 0 <= s - i < K else None for s in range(7)]
                             for i in range(3)],
                     feed_b=[[int(B[s - j, j]) if 0 <= s - j < K else None for s in range(6)]
                             for j in range(3)])
    pages.append(("sys_os_start", frame_os(blank_os, K)))
    for f in fo:
        pages.append((f"sys_os_{f.t}", frame_os(f, K)))
    pages.append(("sys_os_done", frame_os(fo[-1], K, final=True)))
    pages.append(("sys_ws_start", frame_ws(fw[0], A.shape[0], preload=True)))
    for f in fw:
        pages.append((f"sys_ws_{f.t}", frame_ws(f, A.shape[0])))
    return pages


def render(out_dir: Path, dpi=200, gif_dpi=110):
    from PIL import Image
    pages = all_frames()
    tex = PREAMBLE + "\n\n".join(f"% fig: {n}\n{body}" for n, body in pages) + "\n\\end{document}\n"
    (HERE / "systolic_steps.tex").write_text(tex, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "f.tex").write_text(tex, encoding="utf-8")
        r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "f.tex"], cwd=tmp,
                           capture_output=True, text=True, errors="replace")
        if r.returncode or not (tmp / "f.pdf").exists():
            log = (tmp / "f.log").read_text(errors="replace")
            raise SystemExit("pdflatex failed:\n" + "\n".join(re.findall(r"^!.*$", log, re.M)[:10]))
        for k, (name, _) in enumerate(pages, 1):
            for res, dst in ((dpi, out_dir / name), (gif_dpi, tmp / f"g_{name}")):
                subprocess.run(["pdftocairo", "-png", "-r", str(res), "-singlefile", "-f", str(k),
                                "-l", str(k), str(tmp / "f.pdf"), str(dst)], check=True)
        for flow in ("os", "ws"):
            names = [n for n, _ in pages if n.startswith(f"sys_{flow}_")]
            ims = [Image.open(tmp / f"g_{n}.png").convert("RGB") for n in names]
            dur = [1600] + [1100] * (len(ims) - 2) + [3000]
            ims[0].save(out_dir / f"sys_{flow}.gif", save_all=True, append_images=ims[1:],
                        duration=dur, loop=0, optimize=True)
            print(f"sys_{flow}.gif: {len(ims)} frames")
    print(f"{len(pages)} frames -> {out_dir}")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--check", action="store_true", help="simulate and check only")
    a = ap.parse_args()
    fo, C1 = simulate_os(A, B)
    fw, C2 = simulate_ws(A, B)
    print("C = A·B =", C1.tolist(), f"(output-stationary {len(fo)} steps, "
          f"weight-stationary {len(fw)} steps; both match numpy)")
    if not a.check:
        render(a.out)


if __name__ == "__main__":
    main()
