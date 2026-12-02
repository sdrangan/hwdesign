"""Build unit 11's slide deck, arrays.pptx, in the style of units 8 to 10.

WHAT THIS IS
------------
A builder, like tools/build_taskpipelining_slides.py, whose drawing kit it uses
(tools/build_fifo_slides.py, build_loopopt_slides.py, build_sharedmem_slides.py).  It starts
from unit 10's deck as committed (TEMPLATE_COMMIT), keeps only its title slide and its
objectives slide (as the donor every new slide copies), and builds the rest.  It replaces the
Spring 2026 deck, units/unit11_arrays/array.pptx (36 slides), whose sections 1 and 2 it
redraws and tightens, and whose one-slide systolic section and three-slide tiling section it
rebuilds.

Seven sections:

  1. the cost of a matrix product: MACs, values moved, arithmetic intensity
  2. broadcast and fanout: the row-at-a-time multiplier, fanout, the delay line
  3. systolic arrays: one PE, the skew, a 3x3 example step by step in both dataflows, and
     one tile: how it is fed and how long it takes
  4. tiling, in two stages: tiles the size of the array, counted and pipelined (read, compute,
     drain, write; shadow registers; LW >= R + C); then two-level tiles held in BRAM, which cut
     only the reads; K panels, loop order, and what panels cost; output- against
     weight-stationary, counted
  5. case study, Google's TPU v1, and its later generations
  6. case study, Waveflow's systolic engine, measured: tiles back to back, the three bounds,
     resources, timing at 16x16
  7. load, compute and store over tiles: SystolicEngineMem, feeding a large array

Where the numbers come from:
  * units/unit11_arrays/figs/numbers.json -- Waveflow's measurements (examples/systolic,
    Vitis HLS / Vivado 2025.1, xczu48dr, 4 ns), written by figs/make_figs.py from a Waveflow
    checkout, with its commit
  * figs/make_figs.py's TPU_V1 and TPU_GENS -- the TPU paper (Jouppi et al., ISCA 2017,
    arXiv:1704.04760) and Google Cloud's TPU pages, each value with its source
  * figs/systolic_steps.py -- the 3x3 example, simulated register by register; the practice
    problem's numbers come from the same simulator

Once the deck is edited in PowerPoint, re-running this script overwrites those edits: move them
into the script first, or stop using it.

USAGE
-----
From the repo root:

    python units/unit11_arrays/figs/systolic_steps.py
    python units/unit11_arrays/figs/make_figs.py
    python tools/build_arrays_slides.py

Validate and render (PowerPoint draws what the class sees; LibreOffice is close enough to
check layout):

    python <skill>/scripts/office/validate.py units/unit11_arrays/arrays.pptx
    tools/export_pdf.ps1 -Deck units/unit11_arrays/arrays.pptx
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import build_fifo_slides as kit
import build_loopopt_slides as lo
import build_sharedmem_slides as sm
from build_fifo_slides import (AMBER, AMBERTINT, GRAYFILL, GRAYLINE, L, MUTED, SLATE, SLATETINT,
                               TEAL, TEALTINT, TEXT, TINT, VIOLET, W, WHITE, Ids, arrow, card,
                               para, part, pill, shape, sldnum_ph, table, textbox, title_ph)

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_COMMIT, TEMPLATE_PATH = "787b385", "units/unit10_taskpipelining/taskpipelining.pptx"
UNIT_DIR = ROOT / "units/unit11_arrays"
FIGS = UNIT_DIR / "figs"
UNIT = "Unit 11"
TITLE = "Arrays and Matrix Multiplication"

sys.path.insert(0, str(FIGS))
import make_figs as mf            # noqa: E402  (the TPU numbers and the bound formulas)
import systolic_steps as ss       # noqa: E402  (the 3x3 simulator)

col, band, errcard, label = lo.col, lo.band, lo.errcard, kit.label
PH_LOAD, PH_COMP, PH_STORE = "257DE0", "F47230", "00B894"     # unit 10's phase colours


def _parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--src", type=Path, default=None,
                   help=f"the template deck; by default {TEMPLATE_COMMIT}:{TEMPLATE_PATH} from git")
    p.add_argument("--out", type=Path, default=UNIT_DIR / "arrays.pptx")
    p.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()) / "arrays_build")
    p.add_argument("--skill-scripts", type=Path, default=None)
    a = p.parse_args()
    a.skill_scripts = a.skill_scripts or kit._find_skill_scripts()
    return a


N = json.loads((FIGS / "numbers.json").read_text(encoding="utf-8"))
WF = N["source"]["commit"]
MEASURED = ("Measured: Waveflow examples/systolic (waveflow " + WF + "), Vitis HLS / Vivado xsim "
            "2025.1, xczu48dr at 4 ns (250 MHz).")
TPU_SRC = ("Jouppi et al., \"In-Datacenter Performance Analysis of a Tensor Processing Unit,\" "
           "ISCA 2017, arXiv:1704.04760")


def foot(ids, text, y=6.2):
    return label(ids, L, y, W, 0.32, text, sz=11)


def homework(ids, names, y=6.2):
    names = [names] if isinstance(names, str) else names
    return label(ids, L, y, W, 0.32, "Homework in the LLM grader: " +
                 ";  ".join(f"{UNIT} › {n}" for n in names), sz=12)


def box(ids, x, y, w, h, name, fill=TINT, line=VIOLET, sz=14, sub=None, color=TEXT, lw=1.25):
    paras = [para(name, sz=sz, color=color, b=True, align="ctr")]
    if sub:
        paras.append(para(sub, sz=sz - 3, color=MUTED, align="ctr"))
    return shape(ids, x, y, w, h, fill=fill, line=line, lw=lw, prst="roundRect", adj=12000,
                 paras=paras)


def grid(ids, x, y, nr, nc, cw, ch, fill=WHITE, line=GRAYLINE, text=None, sz=11, hi=None,
         color=TEXT):
    """A grid of cells; hi = {(r, c): fill}; text(r, c) -> str."""
    out = []
    for r in range(nr):
        for c in range(nc):
            f = (hi or {}).get((r, c), fill)
            t = text(r, c) if text else ""
            out.append(shape(ids, x + c * cw, y + r * ch, cw, ch, fill=f, line=line, lw=0.75,
                             paras=[para(t, sz=sz, color=color, align="ctr")]))
    return out


def matrix(ids, x, y, nr, nc, cw, ch, name, dims, fill, line, sz=13):
    """A matrix as a grid with its name below and its size beside."""
    return (grid(ids, x, y, nr, nc, cw, ch, fill=fill, line=line) +
            [label(ids, x, y + nr * ch + 0.04, nc * cw, 0.3, name, sz=sz, color=TEXT, b=True,
                   align="ctr"),
             label(ids, x, y - 0.32, nc * cw, 0.3, dims, sz=11, align="ctr")])


# ------------------------------------------------------------------ outline ---
SECTIONS = ["The Cost of a Matrix Product", "Broadcast and Fanout", "Systolic Arrays",
            "Tiling", "Case Study: Google's TPU", "Case Study: Waveflow's Systolic Engine",
            "Load, Compute and Store over Tiles"]


def s_outline(active):
    def build(ids):
        paras = []
        for k, name in enumerate(SECTIONS):
            on = k == active
            paras.append(para(f"**{name}**" if on else name, sz=22, spcBef=0 if k == 0 else 10,
                              color=VIOLET if on else "8C8C8C"))
        return [title_ph(ids, "Outline"), textbox(ids, 1.2, 1.8, 10.5, 4.4, paras),
                sldnum_ph(ids)]
    return build


def s_objectives(ids):
    rows = [["Skill", "You will be able to"],
            ["Count a matrix product's cost",
             "Find its MACs, the values it moves and its arithmetic intensity; say whether it "
             "is compute- or memory-bound"],
            ["Find fanout", "Spot a broadcast in an unrolled loop, and replace it with a delay line"],
            ["Run a systolic array by hand",
             "Skew the inputs, step an array cycle by cycle in both dataflows, and time one tile"],
            ["Tile a large product",
             "Count reads, writes and steps at one and two levels, pipeline the tiles, and say "
             "when it is compute-bound"],
            ["Read a roofline", "Place a workload on TPU v1's roofline and say what limits it"],
            ["Bound a systolic engine",
             "Find its compute, input and output bounds, and compare them with the RTL"],
            ["Overlap load, compute, store",
             "Draw a tile pipeline's timeline and find what sets its pace"]]
    return [title_ph(ids, "Learning Objectives"),
            table(ids, 0.9, 1.7, [3.4, 8.1], rows, rowh=0.48, sz=14),
            label(ids, 0.9, 5.65, 11.3, 0.4, "Builds on unit 8 (unrolling, partitioning), unit 6 "
                  "(timing) and unit 10 (load, compute and store as tasks).", sz=12),
            sldnum_ph(ids)]


# ============================================================ section 1 ======
def s_matmul(ids):
    cw = 0.3
    xa, ya = 6.6, 2.35
    out = [title_ph(ids, "Matrix Multiplication"),
           col(ids, L, 5.4, [
               "The core of most signal processing and ML",
               ("-", "A network layer: activations × weights"),
               ("-", "MIMO and beamforming: channel matrices"),
               ("-", "Covariance, least squares, CG solvers"),
               "Notation for the whole unit (Waveflow's):",
               ("-", "C = A·B, A is **m × k**, B is **k × n**, C is **m × n**"),
               ("-", "c_{ij} = Σ_{kk} a_{i,kk} · b_{kk,j}: a row of A against a column of B"),
               ("-", "One **MAC** (multiply-accumulate) per term")], h=4.2, sz=18, sub=15)]
    out += matrix(ids, xa, ya, 4, 3, cw, cw, "A", "m × k", SLATETINT, SLATE)
    out += [label(ids, xa + 3 * cw + 0.05, ya + 0.45, 0.4, 0.4, "·", sz=24, color=TEXT,
                  align="ctr")]
    xb = xa + 3 * cw + 0.5
    out += matrix(ids, xb, ya, 3, 5, cw, cw, "B", "k × n", AMBERTINT, AMBER)
    out += [label(ids, xb + 5 * cw + 0.05, ya + 0.45, 0.4, 0.4, "=", sz=24, color=TEXT,
                  align="ctr")]
    xc = xb + 5 * cw + 0.5
    out += matrix(ids, xc, ya, 4, 5, cw, cw, "C", "m × n", TINT, VIOLET)
    # highlight a row of A, a column of B and their c
    out += [shape(ids, xa, ya + cw, 3 * cw, cw, line=VIOLET, lw=2.25),
            shape(ids, xb + 3 * cw, ya, cw, 3 * cw, line=VIOLET, lw=2.25),
            shape(ids, xc + 3 * cw, ya + cw, cw, cw, fill="B08AD0", line=VIOLET, lw=2.25)]
    out += [band(ids, "m·n outputs, each a sum of k products: **m·n·k MACs**.", y=5.5, sz=16),
            label(ids, L, 6.2, W, 0.3, "The Spring 2026 deck wrote Y = X·W with N, K, M; this "
                  "deck uses Waveflow's names throughout.", sz=11),
            sldnum_ph(ids)]
    return out


def s_storage(ids):
    cw = 0.42
    x0, y0 = 7.0, 1.9
    vals = lambda r, c: f"{r},{c}"       # noqa: E731
    out = [title_ph(ids, "Storing a Matrix in Memory"),
           col(ids, L, 5.7, [
               "Memory is a line of addresses; a matrix is 2-D",
               "**Row-major** (C, HLS arrays): a row is contiguous",
               ("-", "addr(i, j) = base + i·n + j"),
               "**Column-major** (Fortran, MATLAB): a column is",
               ("-", "addr(i, j) = base + j·m + i"),
               "A wide word holds **LW** neighbours",
               ("-", "Row-major: LW elements of one row a read"),
               ("-", "A column needs a read per element"),
               "Order the data the way the hardware reads it"], h=4.3, sz=17, sub=15)]
    out += [label(ids, x0, y0 - 0.35, 3 * cw, 0.3, "A, 3 × 3", sz=12, color=TEXT, b=True)]
    out += grid(ids, x0, y0, 3, 3, cw, cw, text=vals, sz=10,
                hi={(0, c): SLATETINT for c in range(3)} | {(1, c): TEALTINT for c in range(3)})
    xr = x0 + 1.6
    out += [label(ids, xr, y0 - 0.35, 4.0, 0.3, "row-major: rows one after another", sz=12)]
    order = [(r, c) for r in range(3) for c in range(3)]
    for k, (r, c) in enumerate(order):
        f = SLATETINT if r == 0 else TEALTINT if r == 1 else WHITE
        out.append(shape(ids, xr + k * cw, y0, cw, cw, fill=f, line=GRAYLINE, lw=0.75,
                         paras=[para(f"{r},{c}", sz=10, align="ctr")]))
    y2 = y0 + 1.75
    out += [label(ids, x0, y2 - 0.35, 3 * cw, 0.3, "A, 3 × 3", sz=12, color=TEXT, b=True)]
    out += grid(ids, x0, y2, 3, 3, cw, cw, text=vals, sz=10,
                hi={(r, 0): SLATETINT for r in range(3)} | {(r, 1): TEALTINT for r in range(3)})
    out += [label(ids, xr, y2 - 0.35, 4.0, 0.3, "column-major: columns one after another",
                  sz=12)]
    order = [(r, c) for c in range(3) for r in range(3)]
    for k, (r, c) in enumerate(order):
        f = SLATETINT if c == 0 else TEALTINT if c == 1 else WHITE
        out.append(shape(ids, xr + k * cw, y2, cw, cw, fill=f, line=GRAYLINE, lw=0.75,
                         paras=[para(f"{r},{c}", sz=10, align="ctr")]))
    out += [band(ids, "Contiguous elements come a word at a time; strided ones, one at a time.",
                 y=5.5, sz=16),
            homework(ids, "Array addressing"),
            sldnum_ph(ids)]
    return out


def s_cost(ids):
    rows = [["", "C = A + B  (m × n)", "C = A·B  (m×k by k×n)", "Square, n × n"],
            ["Values read", "2·m·n", "k·(m + n)", "2n²"],
            ["Values written", "m·n", "m·n", "n²"],
            ["Operations", "m·n adds", "**m·n·k MACs**", "**n³**"],
            ["Operations per value moved", "1/3", "mnk / (k(m+n) + mn)", "**n/3**"]]
    return [title_ph(ids, "What a Matrix Operation Costs"),
            table(ids, L, 1.75, [3.1, 2.6, 3.4, 2.7], lo.ctr(rows), rowh=0.5, sz=15),
            textbox(ids, L, 4.4, W, 1.1, [
                kit.bullet("Addition: every value is used **once**.  No amount of adders helps: "
                           "the time is the reading and writing (**memory-bound**)", sz=15,
                           spcBef=0),
                kit.bullet("Multiplication: each value is used **k** (or m, or n) times.  The "
                           "work grows as n³, the data as n²", sz=15)]),
            band(ids, "Matrix multiply is the operation where parallel hardware can pay: it "
                      "reuses its data.", y=5.55, sz=16),
            sldnum_ph(ids)]


def s_intensity(ids):
    return [title_ph(ids, "Arithmetic Intensity"),
            col(ids, L, 6.2, [
                "**Arithmetic intensity** I = operations per value moved",
                ("-", "A property of the algorithm (and its data order)"),
                "A machine with **P** MACs a cycle and a port of **LW** values a cycle:",
                ("-", "compute time ≥ MACs / P"),
                ("-", "memory time ≥ values / LW"),
                "Compute-bound when compute time is the larger:",
                ("-", "**I ≥ P / LW**, the machine's **ridge point**"),
                "Below the ridge, more MACs buy nothing"], h=4.2, sz=17, sub=15),
            card(ids, 7.3, 1.8, 5.25, 1.6, [
                para("time ≥ max( MACs / P ,  values / LW )", sz=17, color=VIOLET, b=True,
                     align="ctr", spcAft=8),
                para("I = MACs / values", sz=15, color=TEXT, align="ctr", spcAft=4),
                para("compute-bound  ⇔  I ≥ P / LW", sz=15, color=TEXT, align="ctr")]),
            card(ids, 7.3, 3.6, 5.25, 1.25, [
                para("This one inequality returns four times:", sz=14, color=TEXT, spcAft=2),
                para("a tile's traffic (§4), the TPU's roofline (§5), the engine's bounds (§6), "
                     "the feeder (§7)", sz=13, color=MUTED)], fill=SLATETINT),
            band(ids, "Count the MACs and the values moved; their ratio tells you which one "
                      "limits you.", y=5.55, sz=16),
            sldnum_ph(ids)]


def s_cost_practice(ids):
    return [title_ph(ids, "Compute or Memory?"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.7, W, 1.2, [
                para("A kernel computes C = A·B with A **64 × 256** and B **256 × 32**, 16-bit "
                     "elements.  A, B and C are in memory behind one **128-bit** port that moves "
                     "a word a cycle (reads and writes share it).  The kernel has **P** "
                     "multipliers, each a MAC a cycle.", sz=15, color=TEXT)]),
            textbox(ids, L, 3.0, 7.0, 2.6, [
                part("(a)", "How many cycles to read A and B?", 15, spcBef=0),
                part("(b)", "How many to write C?", 15, spcBef=4),
                part("(c)", "How many to compute, in terms of P?", 15, spcBef=4),
                part("(d)", "For which P is the kernel compute-bound?", 15, spcBef=4),
                part("(e)", "What is its arithmetic intensity?", 15, spcBef=4)]),
            homework(ids, "Multiplication complexity"),
            sldnum_ph(ids)]


def s_cost_solution(ids):
    m, k, n, lw = 64, 256, 32, 8
    rd, wr, macs = k * (m + n) // lw, m * n // lw, m * n * k
    pmax = macs // (rd + wr)
    inten = macs / (k * (m + n) + m * n)
    assert (rd, wr, macs, pmax) == (3072, 256, 524288, 157)
    return [title_ph(ids, "Compute or Memory?"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, 7.3, 3.8, [
                part("(a)", f"128 bits = **8** elements a word.  k(m + n) = {k * (m + n):,} values "
                            f"→ **{rd:,}** cycles", 15, spcBef=0),
                part("(b)", f"mn = {m * n:,} values → **{wr}** cycles", 15, spcBef=6),
                part("(c)", f"mnk = {macs:,} MACs → **{macs:,} / P** cycles", 15, spcBef=6),
                part("(d)", f"Memory takes {rd + wr:,} cycles.  Compute-bound while "
                            f"{macs:,} / P ≥ {rd + wr:,}: **P ≤ {pmax}**.  More multipliers wait "
                            "on the port", 15, spcBef=6),
                part("(e)", f"{macs:,} / {k * (m + n) + m * n:,} ≈ **{inten:.1f} MACs a value**: "
                            f"the ridge P / LW at P = {pmax} is {pmax} / 8 ≈ {inten:.0f}", 15, spcBef=6)]),
            errcard(ids, 8.35, 1.75, 4.2, 1.9, "Common error", [
                "Counting reads of A and B per MAC (2mnk).  Each value is read **once** if it "
                "is kept on chip while it is reused: that reuse is the whole point."], sz=13),
            sldnum_ph(ids)]


# ============================================================ section 2 ======
NAIVE_SRC = """
for (int i = 0; i < m; i++)
  for (int j = 0; j < n; j++) {
    acc_t s = 0;
    for (int kk = 0; kk < k; kk++)
      s += A[i][kk] * B[kk][j];
    C[i][j] = s;
  }
"""

ROW_SRC = """
// B in registers (fully partitioned); A and C a row at a time
ROWS: for (int i = 0; i < m; i++) {
#pragma HLS PIPELINE II=1
  for (int j = 0; j < n; j++) {
#pragma HLS UNROLL
    acc_t s = 0;
    for (int kk = 0; kk < k; kk++) {
#pragma HLS UNROLL
      s += Arow[kk] * B[kk][j];      // k·n MACs a cycle
    }
    Crow[j] = s;
  }
}
"""


def s_row_mult(ids):
    return [title_ph(ids, "From a Triple Loop to a Row a Cycle"),
            label(ids, L, 1.65, 5.4, 0.3, "Naive: one MAC a cycle, m·n·k cycles", sz=13,
                  color=TEXT, b=True),
            lo.code(ids, L, 1.98, 5.4, NAIVE_SRC, sz=12),
            label(ids, 6.45, 1.65, 6.1, 0.3, "Unrolled (unit 8): a row of C a cycle", sz=13,
                  color=TEXT, b=True),
            lo.code(ids, 6.45, 1.98, 6.1, ROW_SRC, sz=11),
            textbox(ids, L, 4.0, 5.4, 1.5, [
                kit.bullet("Unrolling needs every operand **at once**: B fully partitioned "
                           "(k·n registers), A and C in row buffers", sz=14, spcBef=0),
                kit.bullet("Pipelined: load a row of A, compute, store a row of C: about "
                           "**m + 2** cycles", sz=14)]),
            band(ids, "k·n MACs working every cycle.  Now look at the wires.", y=5.55, sz=16),
            sldnum_ph(ids)]


def s_broadcast(ids):
    """The row multiplier's layout: each a[kk] wired to n MACs; each column summed."""
    k, n = 3, 4
    bw, bh, gx, gy = 1.05, 0.5, 0.35, 0.42
    x0, y0 = 1.9, 2.05
    out = [title_ph(ids, "The Row Multiplier Is a Broadcast")]
    for kk in range(k):
        y = y0 + kk * (bh + gy)
        out.append(box(ids, L, y, 0.85, bh, f"a_{{{kk}}}", fill=SLATETINT, line=SLATE, sz=13))
        for j in range(n):
            x = x0 + j * (bw + gx)
            out.append(box(ids, x, y, bw, bh, f"×  b_{{{kk}{j}}}", fill=AMBERTINT, line=AMBER,
                           sz=12))
        # the broadcast wire along the row, a tap down to each MAC
        out.append(arrow(ids, L + 0.85, y + bh / 2, x0 - 0.05, y + bh / 2, SLATE, lw=2.0))
        for j in range(1, n):
            x = x0 + j * (bw + gx)
            out.append(arrow(ids, x0 + 0.1, y - 0.08, x + 0.15, y - 0.08, SLATE, lw=1.5,
                             head=False))
            out.append(arrow(ids, x + 0.15, y - 0.08, x + 0.15, y, SLATE, lw=1.5))
    ys = y0 + k * (bh + gy) + 0.1
    for j in range(n):
        x = x0 + j * (bw + gx)
        out.append(box(ids, x, ys, bw, bh, f"Σ → c_{{{j}}}", fill=TINT, line=VIOLET, sz=12))
        out.append(arrow(ids, x + bw - 0.15, y0 + bh, x + bw - 0.15, ys, VIOLET, lw=1.5))
    out += [textbox(ids, 7.95, 1.75, 4.6, 3.6, [
                kit.bullet("Each a_{kk} drives **n** multipliers: a **fanout** of n", sz=15,
                           spcBef=0),
                kit.bullet("Each c_{j} sums **k** products: an adder tree of depth log₂k",
                           sz=15),
                kit.bullet("Every a reaches across the whole row of the layout, every "
                           "cycle", sz=15),
                kit.bullet("Grow the array and the wires grow with it", sz=15)]),
            band(ids, "Parallel arithmetic is cheap.  Getting one value to n places in one "
                      "cycle is not.", y=5.55, sz=16),
            sldnum_ph(ids)]
    return out


FAN_SRC = """
for (int i = 0; i < N; i++) {
#pragma HLS PIPELINE II=1
  for (int j = 0; j < M; j++) {
#pragma HLS UNROLL
    y[i][j] = f(x[i][j], b);   // b reaches M copies of f
  }
}
"""


def s_fanout(ids):
    out = [title_ph(ids, "Fanout"),
           lo.code(ids, L, 1.7, 5.7, FAN_SRC, sz=12),
           col(ids, L, 5.7, [
               "**Fanout**: how many inputs one signal drives",
               ("-", "Here b drives M copies of f: fanout M"),
               "One driver, M loads, long wires",
               ("-", "Delay grows with load and length (unit 6)"),
               ("-", "The tools buffer it: a tree of repeaters, more delay"),
               ("-", "Many long wires compete for routing")], y=3.45, h=2.1, sz=16, sub=14)]
    xb, yb = 8.95, 1.8
    out.append(box(ids, xb, yb, 0.9, 0.5, "b", fill=SLATETINT, line=SLATE))
    for j in range(4):
        x = 7.0 + j * 1.25
        out.append(box(ids, x, 3.2, 1.05, 0.55, f"f(x_{{{j}}}, b)", fill=TEALTINT, line=TEAL,
                       sz=12))
        out.append(arrow(ids, xb + 0.45, yb + 0.5, x + 0.52, 3.2, SLATE, lw=1.75))
    out += [label(ids, 7.0, 3.9, 5.0, 0.3, "fanout M = 4: every copy is one wire away from b",
                  sz=12, align="ctr"),
            band(ids, "High fanout is a timing problem: the clock waits for the farthest load.",
                 y=5.55, sz=16),
            homework(ids, "Fanout"),
            sldnum_ph(ids)]
    return out


DLY_SRC = """
for (int i = 0; i < N; i++) {
#pragma HLS PIPELINE II=1
  for (int j = M - 1; j > 0; j--) {
#pragma HLS UNROLL
    bdly[j] = bdly[j - 1];     // a shift register
  }
  bdly[0] = b;
  for (int j = 0; j < M; j++) {
#pragma HLS UNROLL
    y[i][j] = f(x[i][j], bdly[j]);
  }
}
"""


def s_delay_line(ids):
    out = [title_ph(ids, "A Delay Line"),
           lo.code(ids, L, 1.7, 5.7, DLY_SRC, sz=11),
           textbox(ids, 6.7, 3.45, 5.85, 2.0, [
               kit.bullet("Each register drives **two** things: its f and the next register",
                          sz=15, spcBef=0),
               kit.bullet("Every wire is short: neighbour to neighbour", sz=15),
               kit.bullet("Cost: M registers, and copy j sees a new b **j cycles late**", sz=15),
               kit.bullet("Fine when the data are delayed to match (the skew)", sz=15)])]
    y = 2.0
    out.append(box(ids, 6.7, y, 0.6, 0.5, "b", fill=SLATETINT, line=SLATE, sz=13))
    for j in range(4):
        x = 7.6 + j * 1.25
        out.append(shape(ids, x, y, 0.75, 0.5, fill=TINT, line=VIOLET, lw=1.25,
                         paras=[para(f"bdly_{{{j}}}", sz=11, align="ctr")]))
        out.append(arrow(ids, x - 0.3 if j else 7.3, y + 0.25, x, y + 0.25, SLATE, lw=1.5))
        out.append(box(ids, x - 0.1, y + 0.8, 0.95, 0.45, f"f_{{{j}}}", fill=TEALTINT, line=TEAL,
                       sz=12))
        out.append(arrow(ids, x + 0.37, y + 0.5, x + 0.37, y + 0.8, SLATE, lw=1.25))
        if j < 3:
            out.append(arrow(ids, x + 0.75, y + 0.25, x + 0.95, y + 0.25, SLATE, lw=1.5))
    out += [band(ids, "Trade a cycle of delay per stage for a fanout of 2.", y=5.55, sz=16),
            homework(ids, "Delay Line"),
            sldnum_ph(ids)]
    return out


SCALE_SRC = """
for (int i = 0; i < N; i++) {
#pragma HLS PIPELINE II=1
  for (int j = 0; j < M; j++) {
#pragma HLS UNROLL
    y[i][j] = b[i] * x[i][j];
  }
}
"""

SCALE_DLY_SRC = """
for (int i = 0; i < N + M - 1; i++) {
#pragma HLS PIPELINE II=1
  for (int j = M - 1; j > 0; j--) {
#pragma HLS UNROLL
    bdly[j] = bdly[j - 1];
  }
  bdly[0] = (i < N) ? b[i] : 0;
  for (int j = 0; j < M; j++) {
#pragma HLS UNROLL
    int r = i - j;         // the row column j works on
    if (r >= 0 && r < N)
      y[r][j] = bdly[j] * x[r][j];
  }
}
"""

SCALE_IDLY_SRC = """
// idly initialized to -1 (empty)
for (int i = 0; i < N + M - 1; i++) {
#pragma HLS PIPELINE II=1
  for (int j = M - 1; j > 0; j--) {
#pragma HLS UNROLL
    bdly[j] = bdly[j - 1];
    idly[j] = idly[j - 1];
  }
  bdly[0] = (i < N) ? b[i] : 0;
  idly[0] = (i < N) ? i : -1;
  for (int j = 0; j < M; j++) {
#pragma HLS UNROLL
    int r = idly[j];       // the row rides along
    if (r >= 0)
      y[r][j] = bdly[j] * x[r][j];
  }
}
"""


def _scale_trace(n=4, m=3):
    """Run SCALE_DLY_SRC: [(bdly as names, the row each column works on or None)] per i."""
    bdly, rows = [None] * m, []
    for i in range(n + m - 1):
        bdly = [f"b{i}" if i < n else None] + bdly[:-1]
        rows.append(([v or "0" for v in bdly],
                     [i - j if 0 <= i - j < n else None for j in range(m)]))
    return rows


def s_scale_practice(ids):
    return [title_ph(ids, "Scaling Each Row"), pill(ids, "PRACTICE"),
            label(ids, L, 1.6, 5.8, 0.6, "y[i][j] = b[i]·x[i][j]:  one b per row, a row a cycle.",
                  sz=15, color=TEXT),
            lo.code(ids, L, 2.05, 5.6, SCALE_SRC, sz=11),
            textbox(ids, L, 3.8, 5.8, 2.35, [
                part("(a)", "What is the fanout of b[i]?", 14, spcBef=0),
                part("(b)", "In the code on the right, take M = 3, N = 4.  Give bdly at the end "
                            "of each iteration i = 0 … 5, and the y[r][j] each column computes.",
                     14, spcBef=5),
                part("(c)", "What is the fanout of each bdly[j]?  Of the loop counter i?", 14,
                     spcBef=5),
                part("(d)", "Change the code so that no fanout grows with M.", 14, spcBef=5)]),
            label(ids, 6.6, 1.6, 5.9, 0.4, "With a delay line on b:", sz=13, color=TEXT,
                  b=True),
            lo.code(ids, 6.6, 1.95, 5.95, SCALE_DLY_SRC, sz=10),
            homework(ids, "Delay Line"),
            sldnum_ph(ids)]


def s_scale_solution(ids):
    trace = _scale_trace()
    assert trace[2] == (["b2", "b1", "b0"], [2, 1, 0])
    assert trace[5] == (["0", "0", "b3"], [None, None, 3])
    rows = [["i", "bdly", "col 0", "col 1", "col 2"]]
    for i, (b, r) in enumerate(trace):
        rows.append([str(i), "[" + ", ".join(b) + "]"] +
                    [f"y[{rr}][{j}]" if rr is not None else "–" for j, rr in enumerate(r)])
    return [title_ph(ids, "Scaling Each Row"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.6, 5.9, 0.4, [
                part("(a)", "b[i] reaches all M multipliers: fanout **M**", 14, spcBef=0)]),
            textbox(ids, L, 2.05, 5.9, 0.4, [
                part("(b)", "bdly[j] = b[i − j]: column j works on row **i − j**", 14,
                     spcBef=0)]),
            table(ids, L + 0.45, 2.45, [0.45, 1.45, 0.95, 0.95, 0.95], lo.ctr(rows), rowh=0.27,
                  sz=11),
            textbox(ids, L, 4.45, 5.9, 1.1, [
                para("A staircase: N + M − 1 = 6 iterations, each an anti-diagonal of y.", sz=13,
                     color=MUTED, spcBef=0),
                part("(c)", "bdly[j]: its multiplier and the next register, **2**.  But i drives "
                            "M subtractors (r = i − j): fanout **M** again.  The broadcast moved.",
                     14, spcBef=6)]),
            label(ids, 6.6, 1.6, 5.9, 0.4, "(d)  Put the row index on a delay line too:", sz=14,
                  color=TEXT, b=True),
            lo.code(ids, 6.6, 1.95, 5.95, SCALE_IDLY_SRC, sz=10),
            band(ids, "idly[j] drives the next register, r ≥ 0 and two addresses: fanout 4, for "
                      "any M.  Cost: M more registers.", y=5.6, sz=14),
            sldnum_ph(ids)]


def s_neighbors(ids):
    return [title_ph(ids, "Only to a Neighbour?"),
            col(ids, L, 6.0, [
                "**What if every wire went only to a neighbour?**",
                "The row multiplier broadcasts **both** operands",
                ("-", "a_{kk} along a row of MACs: fanout n"),
                ("-", "the partial sums down a column: an adder tree"),
                "Put a delay line on each",
                ("-", "a moves right one MAC a cycle"),
                ("-", "b (or the sum) moves down one MAC a cycle"),
                "Every MAC talks only to its neighbours",
                ("-", "Short wires, a fanout of 2, any size"),
                ("-", "The price: data arrive **skewed**, a cycle later per hop")], h=4.2,
                sz=17, sub=15),
            card(ids, 7.2, 1.8, 5.35, 3.4, [
                para("**A systolic array**", sz=18, spcAft=6),
                para("A grid of identical processing elements (PEs), each connected only to "
                     "its neighbours, through which data pulse in step.", sz=15, color=TEXT,
                     spcAft=8),
                para("H. T. Kung and C. E. Leiserson, 1978; H. T. Kung, \"Why Systolic "
                     "Architectures?\", IEEE Computer, 1982.", sz=12, color=MUTED, spcAft=6),
                para("\"The design is called systolic because the data flows through the chip "
                     "in waves, reminiscent of the way that the heart pumps blood.\"  (Sato and "
                     "Young, Google Cloud blog, 2017)", sz=12, color=MUTED)]),
            band(ids, "A systolic array is the delay line, in two dimensions.", y=5.55, sz=16),
            sldnum_ph(ids)]


# ============================================================ section 3 ======
def _pe(ids, x, y, kind):
    """One PE: registers and a MAC.  kind "os" (keeps c) or "ws" (keeps the weight)."""
    out = [shape(ids, x, y, 3.6, 2.9, fill="FBFAFD", line=VIOLET, lw=1.5, prst="roundRect",
                 adj=6000)]
    out.append(label(ids, x + 0.1, y + 0.05, 3.4, 0.3,
                     "output-stationary PE (i, j)" if kind == "os" else
                     "weight-stationary PE (k, j)", sz=12, color=VIOLET, b=True))
    # the a register, in from the left, out to the right
    out += [arrow(ids, x - 0.7, y + 0.85, x + 0.25, y + 0.85, SLATE, lw=1.75),
            label(ids, x - 0.75, y + 0.5, 0.7, 0.3, "a in", sz=11, color=SLATE),
            shape(ids, x + 0.25, y + 0.65, 0.65, 0.4, fill=SLATETINT, line=SLATE,
                  paras=[para("a reg", sz=10, align="ctr")]),
            arrow(ids, x + 0.9, y + 0.85, x + 4.3, y + 0.85, SLATE, lw=1.75),
            label(ids, x + 3.65, y + 0.5, 0.7, 0.3, "a out", sz=11, color=SLATE)]
    mul = shape(ids, x + 1.45, y + 1.35, 0.5, 0.5, fill=WHITE, line=TEXT, prst="ellipse",
                paras=[para("×", sz=14, align="ctr", b=True)])
    add = shape(ids, x + 1.45, y + 2.05, 0.5, 0.5, fill=WHITE, line=TEXT, prst="ellipse",
                paras=[para("+", sz=14, align="ctr", b=True)])
    out += [mul, add, arrow(ids, x + 0.57, y + 1.05, x + 1.45, y + 1.55, SLATE, lw=1.25),
            arrow(ids, x + 1.7, y + 1.85, x + 1.7, y + 2.05, TEXT, lw=1.25)]
    if kind == "os":
        out += [arrow(ids, x + 2.62, y - 0.4, x + 2.62, y + 0.25, AMBER, lw=1.75),
                label(ids, x + 2.72, y - 0.42, 0.8, 0.3, "b in", sz=11, color=AMBER),
                shape(ids, x + 2.3, y + 0.25, 0.65, 0.4, fill=AMBERTINT, line=AMBER,
                      paras=[para("b reg", sz=10, align="ctr")]),
                arrow(ids, x + 2.62, y + 0.65, x + 2.62, y + 3.25, AMBER, lw=1.75),
                label(ids, x + 2.72, y + 2.95, 0.8, 0.3, "b out", sz=11, color=AMBER),
                arrow(ids, x + 2.62, y + 1.6, x + 1.95, y + 1.6, AMBER, lw=1.25),
                shape(ids, x + 0.3, y + 2.1, 0.8, 0.42, fill=TINT, line=VIOLET, lw=1.5,
                      paras=[para("acc c_{ij}", sz=10, align="ctr", b=True)]),
                arrow(ids, x + 1.45, y + 2.22, x + 1.1, y + 2.22, VIOLET, lw=1.25),
                arrow(ids, x + 1.1, y + 2.42, x + 1.47, y + 2.42, VIOLET, lw=1.25)]
    else:
        out += [arrow(ids, x + 1.0, y - 0.4, x + 1.0, y + 0.25, VIOLET, lw=1.75, head=False),
                label(ids, x + 0.05, y - 0.42, 0.9, 0.3, "sum in", sz=11, color=VIOLET),
                shape(ids, x + 2.3, y + 1.35, 0.95, 0.45, fill=AMBERTINT, line=AMBER, lw=1.5,
                      paras=[para("w = b_{kj}", sz=10, align="ctr", b=True)]),
                arrow(ids, x + 2.3, y + 1.6, x + 1.95, y + 1.6, AMBER, lw=1.25),
                arrow(ids, x + 1.0, y + 0.25, x + 1.0, y + 2.3, VIOLET, lw=1.5, head=False),
                arrow(ids, x + 1.0, y + 2.3, x + 1.45, y + 2.3, VIOLET, lw=1.5),
                shape(ids, x + 2.3, y + 2.1, 0.95, 0.42, fill=TINT, line=VIOLET,
                      paras=[para("sum reg", sz=10, align="ctr")]),
                arrow(ids, x + 1.95, y + 2.3, x + 2.3, y + 2.3, VIOLET, lw=1.25),
                arrow(ids, x + 2.77, y + 2.52, x + 2.77, y + 3.25, VIOLET, lw=1.75),
                label(ids, x + 2.87, y + 2.95, 0.9, 0.3, "sum out", sz=11, color=VIOLET)]
    return out


def s_pe(ids):
    return [title_ph(ids, "One Processing Element"),
            *_pe(ids, 1.5, 2.35, "os"),
            *_pe(ids, 7.3, 2.35, "ws"),
            label(ids, L, 1.55, W, 0.35, "A MAC and a few registers.  The two dataflows differ "
                  "in which value **stays** in the PE.", sz=15, color=TEXT),
            band(ids, "Output-stationary: c stays, a and b move.   Weight-stationary: b stays, "
                      "a and the sum move.", y=5.85, h=0.5, sz=15),
            sldnum_ph(ids)]


def s_skew(ids):
    """PE (i, j) works on operand k at step k + i + j: the feed schedule."""
    rows = [["step t"] + [str(t) for t in range(7)]]
    for i in range(3):
        rows.append([f"row {i} gets a_{{{i},t−{i}}}"] +
                    [f"a_{{{i}{t - i}}}" if 0 <= t - i < 3 else "–" for t in range(7)])
    for j in range(3):
        rows.append([f"col {j} gets b_{{t−{j},{j}}}"] +
                    [f"b_{{{t - j}{j}}}" if 0 <= t - j < 3 else "–" for t in range(7)])
    return [title_ph(ids, "The Skew"),
            label(ids, L, 1.6, W, 0.6, "Each hop costs a cycle, so row i of A enters **i "
                  "steps late** and column j of B **j steps late**.  Then they meet in the right "
                  "PE:", sz=15, color=TEXT),
            table(ids, L, 2.3, [2.6] + [1.3] * 7, lo.ctr(rows), rowh=0.4, sz=13),
            card(ids, L, 5.2, 6.3, 0.85, [
                para("PE (i, j) sees a_{i,k} and b_{k,j} at step **k + i + j**", sz=17,
                     color=TEXT, align="ctr")], anchor="ctr"),
            textbox(ids, 7.25, 5.15, 5.3, 1.0, [
                kit.bullet("A 3 × 3 × 3 product: k = 0, 1, 2 reach PE (2, 2) at steps 4, 5, 6",
                           sz=14, spcBef=0),
                kit.bullet("The last MAC at step (k−1) + (R−1) + (C−1) = 6", sz=14)]),
            sldnum_ph(ids)]


EX = f"A = {ss.A.tolist()},  B = {ss.B.tolist()},  C = A·B = {(ss.A @ ss.B).tolist()}"


def _frames(title, names, caption, gif):
    def build(ids):
        fw, fh = (W - 0.4) / 3, 3.85
        out = [title_ph(ids, title)]
        for k, name in enumerate(names):
            out.append(lo.pic(ids, name, L + k * (fw + 0.2), 1.6, fw, fh))
        out += [label(ids, L, 5.6, W, 0.5, caption, sz=14, color=TEXT, align="ctr"),
                foot(ids, f"{EX}.  Frames and animation: units/unit11_arrays/figs/{gif} "
                          "(systolic_steps.py).", y=6.2),
                sldnum_ph(ids)]
        return out
    return build


s_os_a = _frames("Output-Stationary, Step by Step (1)",
                 ["sys_os_start", "sys_os_0", "sys_os_1"],
                 "Teal PEs do a MAC this step.  Row 0 and column 0 start first; row i and "
                 "column j wait i and j steps.", "sys_os.gif")
s_os_b = _frames("Output-Stationary, Step by Step (2)",
                 ["sys_os_2", "sys_os_3", "sys_os_4"],
                 "The wavefront moves down the diagonal: PE (i, j) works on k = t − i − j.",
                 "sys_os.gif")
s_os_c = _frames("Output-Stationary, Step by Step (3)",
                 ["sys_os_5", "sys_os_6", "sys_os_done"],
                 "Step 6: PE (2, 2) adds its last product.  All of C is in the array, to be read "
                 "out.", "sys_os.gif")
s_ws_a = _frames("Weight-Stationary, Step by Step (1)",
                 ["sys_ws_start", "sys_ws_0", "sys_ws_1"],
                 "B is loaded first, b_{kj} into PE (k, j).  Column k of A enters row k, k steps "
                 "late.", "sys_ws.gif")
s_ws_b = _frames("Weight-Stationary, Step by Step (2)",
                 ["sys_ws_2", "sys_ws_3", "sys_ws_4"],
                 "Partial sums move down; c_{00} leaves at step 2, c_{10} and c_{01} at step 3.",
                 "sys_ws.gif")
s_ws_c = _frames("Weight-Stationary, Step by Step (3)",
                 ["sys_ws_5", "sys_ws_6"],
                 "Each finished c_{ij} leaves the bottom of column j at step i + 2 + j.  B stays "
                 "for the next rows of A.", "sys_ws.gif")


def s_tile_feed(ids):
    """One tile: an R x k panel of A (fat), a k x C panel of B (tall), the cells read at step t."""
    R, K, C, t, cw = 3, 5, 3, 2, 0.4
    xa, ya = L, 2.75
    xb = xa + K * cw + 0.45
    yb = ya - (K - R) * cw / 2
    xc = xb + C * cw + 0.45
    out = [title_ph(ids, "Feeding One Tile"),
           label(ids, L, 1.6, 6.0, 0.35, f"R = C = {R}, k = {K}.  Shaded: what step t = {t} reads.",
                 sz=13, color=TEXT)]
    out += grid(ids, xa, ya, R, K, cw, cw, line=SLATE, sz=9,
                text=lambda r, c: f"a_{{{r}{c}}}",
                hi={(i, t - i): "B9D0EC" for i in range(R) if 0 <= t - i < K})
    out += grid(ids, xb, yb, K, C, cw, cw, line=AMBER, sz=9,
                text=lambda r, c: f"b_{{{r}{c}}}",
                hi={(t - j, j): "F5CBA7" for j in range(C) if 0 <= t - j < K})
    out += grid(ids, xc, ya, R, C, cw, cw, line=VIOLET, fill=TINT)
    out += [label(ids, xa + K * cw, ya + 0.3, 0.45, 0.4, "·", sz=24, color=TEXT, align="ctr"),
            label(ids, xb + C * cw, ya + 0.3, 0.45, 0.4, "=", sz=24, color=TEXT, align="ctr"),
            label(ids, xa, ya + R * cw + 0.05, K * cw, 0.5, "A panel, R × k: row i → array row i",
                  sz=11, align="ctr"),
            label(ids, xb - 0.25, yb + K * cw + 0.05, C * cw + 0.5, 0.5, "B panel, k × C: column "
                  "j → array column j", sz=11, align="ctr"),
            label(ids, xc - 0.1, ya + R * cw + 0.05, C * cw + 0.2, 0.5, "C tile, R × C", sz=11,
                  align="ctr")]
    out += [col(ids, 6.75, 5.8, [
                "The array holds an R × C **tile** of C: it needs R rows of A and C columns of B, "
                "all of k",
                "With the skew, at step t array row i reads **a[i][t − i]**",
                ("-", "a different address in every row: **one bank per row of A**"),
                ("-", "column j reads b[t − j][j]: **one bank per column of B**"),
                "In HLS:"], y=1.6, h=2.6, sz=16, sub=14),
            lo.code(ids, 6.75, 4.0, 5.8, """
#pragma HLS ARRAY_PARTITION variable=A dim=1 complete
#pragma HLS ARRAY_PARTITION variable=B dim=2 complete
""", sz=11),
            band(ids, "A fat panel of A and a tall panel of B make one tile: A by rows, B by "
                      "columns.", y=5.55, sz=16),
            sldnum_ph(ids)]
    return out


def s_tile_time(ids):
    R = C = K = 3
    rows = [["PE", "its k MACs, at steps"]]
    for d in range(3):
        rows.append([f"({d}, {d})", f"{2 * d} … {2 * d + K - 1}"])
    assert (K - 1) + (R - 1) + (C - 1) == 6
    return [title_ph(ids, "How Long One Tile Takes"),
            col(ids, L, 6.4, [
                "One tile, its operands already on chip",
                ("-", "PE (i, j) does its k MACs at steps i + j  …  i + j + k − 1"),
                ("-", "PE (R−1, C−1) starts **R + C − 2** steps after PE (0, 0)"),
                "Last MAC at step (k − 1) + (R − 1) + (C − 1):",
                ("-", "a tile takes **k + R + C − 2 steps**"),
                ("-", "then C is read out of the PEs"),
                "Useful: **k / (k + R + C − 2)** of the steps",
                ("-", "a long k hides the skew")], h=4.0, sz=17, sub=15),
            table(ids, 7.3, 1.75, [1.6, 3.6], lo.ctr(rows), rowh=0.4, sz=14),
            card(ids, 7.3, 3.5, 5.25, 1.05, [
                para("3 × 3, k = 3: 3 + 3 + 3 − 2 = **7 steps** (0 to 6), as in the frames",
                     sz=14, color=TEXT, spcAft=6),
                para("Useful: k = 3: 3/7 = 43%;   k = 64: 64/68 = **94%**", sz=14, color=TEXT)]),
            band(ids, "Back to back, the next tile need not wait out the skew: the next section "
                      "pipelines the tiles.", y=5.55, sz=15),
            sldnum_ph(ids)]


def s_tradeoff(ids):
    rows = [["", "Weight-stationary (TPU)", "Output-stationary (Waveflow)"],
            ["Stays in the PE", "a weight b_{kj}, preloaded", "a sum c_{ij}"],
            ["Moves", "a right; partial sums **down**", "a right; b down"],
            ["Wide wires", "sums at accumulator width, PE to PE", "only the narrow operands"],
            ["Reuse", "one B for many rows of A (a batch)", "none built in: A and B both stream"],
            ["Setup", "load B: k steps (hidden by double-buffering)", "none; read C out after"],
            ["Long k", "k ≤ rows of the array, or sum outside",
             "sum **stays**: stop, resume, round once"]]
    return [title_ph(ids, "Which Value Should Stay?"),
            table(ids, L, 1.7, [2.2, 4.8, 4.8], rows, rowh=0.5, sz=14),
            textbox(ids, L, 5.3, W, 0.6, [
                para("A network's weights serve a whole batch: keep them.  Waveflow's A and B "
                     "change every job, and its exact wide sums can be **held and resumed**, "
                     "which is what tiling over k needs (next section).", sz=14, color=TEXT)]),
            sldnum_ph(ids)]


# the practice array: 2 x 3, A is 2 x 2, B is 2 x 3 (both dataflows fit)
PA = [[2, 1], [1, 3]]
PB = [[1, 0, 2], [1, 1, 0]]


def _practice_numbers():
    import numpy as np
    A, B = np.array(PA), np.array(PB)
    fo, C = ss.simulate_os(A, B)
    fw, C2 = ss.simulate_ws(A, B)
    assert (C == C2).all()
    return fo, fw, C


def s_sys_practice(ids):
    return [title_ph(ids, "A 2 × 3 Array, Both Ways"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.7, W, 0.9, [
                para("C = A·B on a 2 × 3 array of PEs, with  A = [[2, 1], [1, 3]]  and  "
                     "B = [[1, 0, 2], [1, 1, 0]].  Steps are numbered from 0; a PE's MAC uses the "
                     "operands that arrive in its step.", sz=15, color=TEXT)]),
            textbox(ids, L, 2.7, 6.0, 2.8, [
                part("(a)", "**Output-stationary**: PE (i, j) keeps c_{ij}.  Which products "
                            "does PE (1, 2) add, at which steps?  When is c_{12} finished, and "
                            "what is it?", 15, spcBef=0),
                part("(b)", "**Weight-stationary**: PE (k, j) keeps b_{kj}.  What does PE (0, 2) "
                            "send down at step 3, and for which row of A?", 15, spcBef=8)]),
            textbox(ids, 6.95, 2.7, 5.6, 2.8, [
                part("(c)", "When does c_{12} leave the bottom of column 2?", 15, spcBef=0),
                part("(d)", "Both finish c_{12} at the same step.  What does each array still "
                            "have to do, before and after?", 15, spcBef=8)]),
            homework(ids, "2x3 Systolic Array"),
            sldnum_ph(ids)]


def s_sys_solution(ids):
    fo, fw, C = _practice_numbers()
    # (a): PE (1, 2) works on k at step k + 3
    steps = [(f.t, f.k[1][2]) for f in fo if f.k[1][2] is not None]
    assert steps == [(3, 0), (4, 1)]
    c12 = int(C[1, 2])
    # (b): PE (0, 2) at step 3
    f3 = fw[3]
    sent, vec = f3.acc[0][2], f3.i[0][2]
    # (c): c12 leaves at step i + (K-1) + j
    leave = next(f.t for f in fw if (1, 2) in f.out)
    assert (c12, sent, vec, leave) == (2, 2, 1, 4)
    return [title_ph(ids, "A 2 × 3 Array, Both Ways"), pill(ids, "SOLUTION"),
            label(ids, L, 1.65, W, 0.35, f"C = A·B = {C.tolist()}.  PE (row, col) sees operand k "
                  "at step k + row + col.", sz=15, color=TEXT),
            textbox(ids, L, 2.2, 7.4, 3.4, [
                part("(a)", "k = 0 at step 3:  a_{10}·b_{02} = 1·2;   k = 1 at step 4:  "
                            f"a_{{11}}·b_{{12}} = 3·0.   **c_{{12}} = {c12}, done at step 4**", 15,
                     spcBef=0),
                part("(b)", f"Vector i = t − k − j = 3 − 0 − 2 = {vec}:  a_{{10}}·b_{{02}} = "
                            f"**{sent}**, row 1's partial sum", 15, spcBef=8),
                part("(c)", f"Step i + (k−1) + j = 1 + 1 + 2 = **{leave}**: the same step, the "
                            "same skew", 15, spcBef=8),
                part("(d)", "Weight-stationary loaded B first (2 steps, or hidden behind the "
                            "last job).  Output-stationary must still **drain** C out of the "
                            "PEs", 15, spcBef=8)]),
            errcard(ids, 8.4, 2.2, 4.15, 2.1, "Common error", [
                "Skewing A by its column only.  Row k of the weight-stationary array must also "
                "wait k steps, or a partial sum meets the next row's operand."], sz=13),
            sldnum_ph(ids)]


# ============================================================ section 4 ======
T1 = mf.TPU_V1


def s_tpu_glance(ids):
    rows = [["TPU v1 (deployed 2015)", ""],
            ["Matrix unit", f"256 × 256 = {T1['macs']:,} 8-bit MACs, weight-stationary"],
            ["Clock, peak", f"{T1['mhz']} MHz → 65,536 × 0.7 G × 2 = **{T1['peak_tops']} TOPS**"],
            ["On chip", f"{T1['ub_mib']} MiB Unified Buffer (activations) + {T1['acc_mib']} MiB "
                        "accumulators (4096 × 256 × 32-bit)"],
            ["Weights", f"{T1['weight_mem_gib']} GiB DDR3 Weight Memory, **{T1['mem_gbs']} GB/s**"],
            ["Power, process", f"{T1['busy_w']} W busy ({T1['tdp_w']} W TDP), {T1['nm']} nm, "
                               "PCIe Gen3 x16 card"]]
    return [title_ph(ids, "Google's TPU v1"),
            table(ids, L, 1.7, [3.0, 8.8], rows, rowh=0.5, sz=14),
            card(ids, L, 4.9, W, 0.8, [
                para("\"As reading a large SRAM uses much more power than arithmetic, the matrix "
                     "unit uses systolic execution to save energy by reducing reads and writes of "
                     "the Unified Buffer.\"", sz=14, color=TEXT, i=True)], anchor="ctr"),
            foot(ids, TPU_SRC + ": Sec. 2, Table 2.  Inference only: 95% of Google's 2016 NN "
                      "inference load ran on six apps (MLPs, LSTMs, CNNs)."),
            sldnum_ph(ids)]


def s_tpu_mxu(ids):
    return [title_ph(ids, "Inside the Matrix Unit"),
            col(ids, L, 6.4, [
                "\"Data flows in from the left, and the weights are loaded from the top\"",
                ("-", "a 256-element MAC \"moves through the matrix as a diagonal wavefront\": "
                      "our skew"),
                "Weights are **preloaded** (weight-stationary)",
                ("-", f"a 64 KiB tile in use, one shifting in: {T1['shift_cycles']} cycles to "
                      "shift, hidden by double-buffering"),
                ("-", f"a Weight FIFO {T1['fifo_tiles']} tiles deep, fed from DDR3"),
                "Sums leave at the bottom into the **accumulators**",
                ("-", "4096 sums of 256: \"~1350, so we rounded that up to 2048 and then "
                      "duplicated it\" for double-buffering")], h=4.0, sz=16, sub=14),
            card(ids, 7.45, 1.8, 5.1, 3.5, [
                para("**See it move**", sz=16, spcAft=6),
                para("K. Sato and C. Young, \"An in-depth look at Google's first Tensor "
                     "Processing Unit (TPU),\" Google Cloud blog, May 2017: two animations of "
                     "data flowing through the array (a vector, then a matrix).", sz=13,
                     color=TEXT, spcAft=6),
                para("cloud.google.com/blog/products/ai-machine-learning/"
                     "an-in-depth-look-at-googles-first-tensor-processing-unit-tpu", sz=10,
                     color=SLATE, spcAft=8),
                para("Also: \"How To Scale Your Model,\" ch. \"How to Think About TPUs\", "
                     "appendix B (jax-ml.github.io/scaling-book/tpus); A. Paquin, \"What's "
                     "inside a TPU?\" (Medium, 2018).", sz=12, color=MUTED)], fill=SLATETINT),
            band(ids, "The 3 × 3 weight-stationary example, at 256 × 256.", y=5.55, sz=16),
            foot(ids, TPU_SRC + ": Sec. 2 and Fig. 4."),
            sldnum_ph(ids)]


def s_tpu_roofline(ids):
    tp = T1["tpu_prime"]
    return [title_ph(ids, "TPU v1's Roofline"),
            lo.pic(ids, "tpu_roofline", L, 1.55, 6.3, 3.9),
            textbox(ids, 7.25, 1.6, 5.3, 3.0, [
                kit.bullet("x: MACs per byte of **weights** read: for an MLP or LSTM, the "
                           "batch size, the TPU's tile height Tm (§4)", sz=14, spcBef=0),
                kit.bullet(f"Ridge: 46 T MAC/s ÷ {T1['mem_gbs']} GB/s ≈ **{T1['ridge']:,}**",
                           sz=14),
                kit.bullet("**Four of six apps are memory-bound**: the MLPs and LSTMs, 61% + 29% "
                           "of the load", sz=14),
                kit.bullet("Mean over the six: 43% of cycles stalled on weights, 12% shifting "
                           "them in (Table 3)", sz=14)]),
            card(ids, 7.25, 4.55, 5.3, 0.9, [
                para(f"**TPU′**: GDDR5 for the weights, >5× the bandwidth, ridge {T1['ridge']:,} "
                     f"→ {tp['ridge']}: {tp['gm']}× faster (geometric mean), {tp['wm']}× "
                     "(weighted).  A 50% faster clock alone: almost nothing.", sz=13,
                     color=TEXT)], fill=AMBERTINT),
            band(ids, "65,536 MACs, mostly waiting for memory.", y=5.6, h=0.55, sz=16),
            foot(ids, TPU_SRC + ": Fig. 5, Tables 1 and 3 (the points), Sec. 7 (TPU′).  "
                      "TOPS counts 2 operations a MAC."),
            sldnum_ph(ids)]


def s_tpu_gens(ids):
    rows = [["Chip", "MXU", "MXUs a chip", "Peak (TFLOP/s)", "Memory (GB/s)", "Ridge (ops/B)"],
            ["v1", "256 × 256", "1", "92 (int8)", "34 (DDR3)",
             f"{2 * T1['macs'] * T1['mhz'] * 1e6 / (T1['mem_gbs'] * 1e9):,.0f}"]]
    for g in mf.TPU_GENS:
        rows.append([g[0], f"{g[1]} × {g[1]}", str(g[2]), f"{g[3]:,}", f"{g[4]:,}",
                     f"{mf.tpu_ridge(g):,.0f}"])
    return [title_ph(ids, "Later TPUs: Arrays vs Memory"),
            table(ids, L, 1.65, [1.0, 1.35, 1.25, 1.55, 1.55, 1.4], lo.ctr(rows), rowh=0.4,
                  sz=13),
            textbox(ids, 9.1, 1.65, 3.45, 3.4, [
                kit.bullet("128 × 128 MXUs for four generations; more of them, not bigger",
                           sz=14, spcBef=0),
                kit.bullet("HBM replaced DDR3: 34 → 7,380 GB/s", sz=14),
                kit.bullet("The ridge stays **~140 to 560** ops a byte: compute grew with the "
                           "memory", sz=14),
                kit.bullet("v6e quadrupled the MXU: its ridge jumped to 560", sz=14),
                kit.bullet("v1's 2,699 counts 2 ops a MAC: the paper's 1,350 MACs a byte", sz=12,
                           color=MUTED)]),
            band(ids, "Every generation sizes its arrays to what its memory can feed.", y=5.55,
                 sz=16),
            foot(ids, "Google Cloud TPU documentation, per-version pages (docs.cloud.google.com/"
                      "tpu/docs), per chip, bf16; TPU7x's MXU count: How To Scale Your Model.  "
                      "Ridge = peak ÷ bandwidth."),
            sldnum_ph(ids)]


def s_tpu_practice(ids):
    return [title_ph(ids, "On the Roofline"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.7, W, 1.0, [
                para(f"TPU v1: {T1['macs']:,} 8-bit MACs at {T1['mhz']} MHz, weights read from "
                     f"DDR3 at {T1['mem_gbs']} GB/s.  A fully connected layer runs a batch of B "
                     "inputs; each 8-bit weight is read once and used once per input.", sz=15,
                     color=TEXT)]),
            textbox(ids, L, 2.8, 7.4, 2.7, [
                part("(a)", "How many MACs per weight byte?  Above which B is the layer "
                            "compute-bound?", 15, spcBef=0),
                part("(b)", "MLP0 runs at B = 200.  What is its roofline bound, in TOPS (2 "
                            "operations a MAC)?  The paper measured 12.3", 15, spcBef=6),
                part("(c)", "With GDDR5 the ridge moves to 250.  What bound does MLP0 get "
                            "now?", 15, spcBef=6)]),
            homework(ids, "TPU roofline"),
            sldnum_ph(ids)]


def s_tpu_solution(ids):
    macs_s = T1["macs"] * T1["mhz"] * 1e6
    ridge = macs_s / (T1["mem_gbs"] * 1e9)
    b0 = 2 * 200 * T1["mem_gbs"] / 1000
    bw2 = macs_s / 250 / 1e9
    b1 = min(T1["peak_tops"], 2 * 200 * bw2 / 1000)
    assert round(ridge) == 1349 and round(b0, 1) == 13.6 and round(b1) == 73
    return [title_ph(ids, "On the Roofline"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, 7.4, 3.8, [
                part("(a)", "**B MACs a byte.**  Compute-bound when B ≥ peak ÷ bandwidth = "
                            f"{macs_s / 1e12:.1f} T MAC/s ÷ {T1['mem_gbs']} GB/s ≈ **{ridge:,.0f}**",
                     15, spcBef=0),
                part("(b)", f"2 × 200 × {T1['mem_gbs']} G = **{b0:.1f} TOPS**, 15% of the 92 peak; "
                            "the measured 12.3 is close under it", 15, spcBef=8),
                part("(c)", f"Bandwidth {macs_s / 1e12:.1f} T ÷ 250 ≈ {bw2:.0f} GB/s: 2 × 200 × "
                            f"{bw2:.0f} G ≈ **{b1:.0f} TOPS**, still under the ridge, 5.4× better",
                     15, spcBef=8)]),
            errcard(ids, 8.4, 1.75, 4.15, 1.9, "Common error", [
                "Mixing operations and MACs.  The paper's ridge (1350) is MACs per byte; its "
                "TOPS count two operations a MAC."], sz=13),
            sldnum_ph(ids)]


#: NVIDIA's GPUs, for contrast.  The H100 Tensor Core GPU Architecture whitepaper (2022): 132 SMs
#: (SXM5), 4 Tensor Cores an SM, "2x the MMA ... rates of the A100 SM on equivalent data types",
#: shared memory "configurable up to 228 KB", 50 MB L2; A100 (Table 3): 108 SMs, 1410 MHz,
#: 312 dense FP16 Tensor TFLOPS.  Shipping H100 SXM: 989 dense FP16 TFLOPS, 3.35 TB/s HBM3
#: (NVIDIA's H100 product page).  wgmma tiles: the PTX ISA (m64nNk16 for FP16, N <= 256).
GPU = {"a100_sms": 108, "a100_ghz": 1.41, "a100_tflops": 312,
       "h100_sms": 132, "tc_per_sm": 4, "h100_tflops": 989.4, "h100_tbs": 3.35,
       "smem_kb": 228, "l2_mb": 50}
GPU_SRC = ("NVIDIA H100 Tensor Core GPU Architecture whitepaper (2022) and H100 product page; "
           "PTX ISA (wgmma); Raihan et al., ISPASS 2019 (Volta's Tensor Cores).")


def _gpu_numbers():
    g = GPU
    a100_sm = g["a100_tflops"] * 1e12 / 2 / (g["a100_sms"] * g["a100_ghz"] * 1e9)
    sm = 2 * round(a100_sm)                        # "2x the MMA rate of the A100 SM"
    tc = sm // g["tc_per_sm"]
    chip = sm * g["h100_sms"]
    ghz = g["h100_tflops"] * 1e12 / 2 / chip / 1e9
    ridge = g["h100_tflops"] * 1e12 / 2 / (g["h100_tbs"] * 1e12)    # MACs a byte, as TPU v1's
    assert round(a100_sm) == 1024 and (sm, tc, chip) == (2048, 512, 270336)
    assert round(ghz, 2) == 1.83 and round(ridge) == 148
    return sm, tc, chip, ghz, ridge


def s_gpu_units(ids):
    sm, tc, chip, ghz, _ = _gpu_numbers()
    rows = [["", "TPU v1", "NVIDIA H100 (SXM)"],
            ["Matrix units", "**one** 256 × 256 systolic array",
             f"**{GPU['h100_sms'] * GPU['tc_per_sm']}** Tensor Cores: {GPU['tc_per_sm']} per SM "
             f"× {GPU['h100_sms']} SMs"],
            ["MACs a clock, each", f"{T1['macs']:,} (8-bit)", f"**{tc}** (FP16), {sm:,} an SM"],
            ["MACs a clock, chip", f"{T1['macs']:,}", f"{chip:,}  (~{ghz:.2f} GHz: 989 TFLOPS)"],
            ["Inside a unit", "PEs passing to neighbours", "not published"]]
    return [title_ph(ids, "And the GPU?"),
            table(ids, L, 1.65, [2.5, 3.9, 5.4], rows, rowh=0.44, sz=14),
            col(ids, L, 6.2, [
                "A Tensor Core does an 8 × 8 × 8 block's worth of MACs a clock",
                ("-", "1/128 of TPU v1's array: many small engines, not one large one"),
                "One instruction (wgmma) multiplies a **64 × N × 16** tile, N ≤ 256",
                ("-", "a warpgroup: 4 warps, one per Tensor Core; B from shared memory")],
                y=4.05, h=1.5, sz=14, sub=12),
            card(ids, 6.95, 4.05, 5.6, 1.45, [
                para("**Systolic?**  NVIDIA does not say.  Studies of Volta model its Tensor "
                     "Cores as **dot-product units with adder trees**: §2's broadcast and reduce, "
                     "not §3's neighbour-to-neighbour array.", sz=13, color=TEXT)],
                fill=AMBERTINT),
            foot(ids, GPU_SRC),
            sldnum_ph(ids)]


def s_gpu_tiling(ids):
    _, _, _, _, ridge = _gpu_numbers()
    rows = [["Level", "§4's name", "On the H100"],
            ["Compute", "the array, R × C", "4 Tensor Cores an SM, on registers and shared memory"],
            ["On-chip tile", "Tm × Tn in BRAM", f"a thread block's tile in shared memory (≤ "
                                                 f"{GPU['smem_kb']} KB an SM), e.g. 128 × 256, "
                                                 "loaded by the TMA"],
            ["Off chip", "DRAM", f"{GPU['l2_mb']} MB of L2, then HBM3 at {GPU['h100_tbs']} TB/s"]]
    return [title_ph(ids, "The GPU Tiles in Software"),
            table(ids, L, 1.65, [1.9, 2.4, 7.5], rows, rowh=0.44, sz=14),
            col(ids, L, 6.2, [
                f"Ridge: 989 TFLOPS ÷ {GPU['h100_tbs']} TB/s ≈ **{ridge:.0f} MACs a byte**",
                ("-", f"TPU v1's: {T1['ridge']:,}.  Both need big tiles to stay busy"),
                "Matrix libraries (cuBLAS, CUTLASS) are mostly tiling",
                ("-", "choose Tm × Tn for intensity: §4"),
                ("-", "overlap TMA loads with Tensor Core math: §7's load, compute, store")],
                y=3.6, h=1.9, sz=15, sub=13),
            card(ids, 6.95, 3.6, 5.6, 1.85, [
                para("**Where the reuse comes from**", sz=15, spcAft=4),
                para("TPU: one big array; keep the weights and stream a batch past them.", sz=13,
                     color=TEXT, spcAft=3),
                para("GPU: hundreds of small engines; keep a tile in shared memory and use it "
                     "again and again.", sz=13, color=TEXT)]),
            band(ids, "Same rule, either way: an array is only as fast as its tiles keep it fed.",
                 y=5.6, h=0.5, sz=15),
            foot(ids, GPU_SRC),
            sldnum_ph(ids)]


# ============================================================ section 5 ======
def s_engine(ids):
    c = N["centre"]
    out = [title_ph(ids, "Waveflow's SystolicEngine")]
    y0 = 1.75
    out += [box(ids, L, y0 + 1.0, 1.4, 0.7, "EngineRx", sub="command, A, B", fill=SLATETINT,
                line=SLATE, sz=13),
            box(ids, 2.75, y0 + 0.2, 1.7, 0.7, "EngineLoadA", sub="a bank per row", sz=13),
            box(ids, 2.75, y0 + 1.8, 1.7, 0.7, "EngineLoadB", sub="a bank per column", sz=13),
            box(ids, 5.0, y0 + 0.95, 1.7, 0.8, "EngineCore", sub=f"{c['R']} × {c['C']} array",
                fill="DCC8EA", sz=14),
            box(ids, 7.2, y0 + 1.0, 1.6, 0.7, "Collect", sub="C, lane groups", sz=13),
            box(ids, 9.3, y0 + 1.0, 1.5, 0.7, "Store", sub="Resp, C", fill=SLATETINT, line=SLATE,
                sz=13)]
    out += [arrow(ids, 2.15, y0 + 1.2, 2.75, y0 + 0.55, TEAL, lw=1.5),
            arrow(ids, 2.15, y0 + 1.5, 2.75, y0 + 2.15, TEAL, lw=1.5),
            arrow(ids, 4.45, y0 + 0.55, 5.0, y0 + 1.15, TEAL, lw=1.5),
            arrow(ids, 4.45, y0 + 2.15, 5.0, y0 + 1.55, TEAL, lw=1.5),
            arrow(ids, 6.7, y0 + 1.35, 7.2, y0 + 1.35, TEAL, lw=1.5),
            arrow(ids, 8.8, y0 + 1.35, 9.3, y0 + 1.35, TEAL, lw=1.5),
            arrow(ids, 10.8, y0 + 1.35, 11.6, y0 + 1.35, TEAL, lw=1.5),
            label(ids, 11.0, y0 + 1.45, 1.5, 0.3, "s_out", sz=11),
            label(ids, L, y0 + 0.6, 1.5, 0.3, "s_in", sz=11)]
    out += [textbox(ids, L, 4.55, W, 1.0, [
                kit.bullet("C = q(A·B) on complex fixed point: every product and sum **exact**, "
                           "one rounding at the end; bit-exact with waveflow.linalg.matmul", sz=14,
                           spcBef=0),
                kit.bullet(f"Output-stationary; the centre configuration: R × C = {c['R']} × "
                           f"{c['C']}, L = {c['L']} lanes, products up to {c['Mmax']} × {c['Kmax']}"
                           f" × {c['Nmax']}", sz=14)]),
            band(ids, "Six hls::tasks: two loaders, the array, a collector and the store, on "
                      "banked buffers.", y=5.6, h=0.55, sz=15),
            foot(ids, "docs/guide/dsp/systolic/systolic_engine.md in Waveflow; the "
                      "architecture figure redrawn."),
            sldnum_ph(ids)]
    return out


def s_tile_overlap(ids):
    c = N["centre"]
    alone = c["k"] + c["R"] + c["C"] - 2 + c["R"] * c["C"] // c["L"]
    period = max(c["k"], c["R"] * c["C"] // c["L"], c["L"])
    assert (alone, period) == (26, 8)
    return [title_ph(ids, "Waveflow's Tile Period"),
            col(ids, L, 6.3, [
                "§4's array pipeline, built: shadow registers, the drain **L** results a step",
                ("-", "one tile alone: k + R + C − 2 steps, then R·C / L to drain"),
                "One term more: **L**, so a shadow is not overwritten before it drains",
                "Tiles follow every **P = max(k, R·C/L, L)** steps",
                "§4's two levels: the engine holds an m × n product on chip",
                ("-", "(m/R)·(n/C) array tiles, fed from its banks")], h=4.0, sz=17, sub=15),
            card(ids, 7.3, 1.8, 5.25, 1.45, [
                para(f"Waveflow's centre: R × C = {c['R']} × {c['C']}, L = {c['L']}, k = {c['k']}",
                     sz=15, color=VIOLET, b=True, spcAft=6),
                para(f"alone: {c['k']} + {c['R'] + c['C'] - 2} + {c['R'] * c['C'] // c['L']} = "
                     f"{alone} steps", sz=15, color=TEXT, spcAft=4),
                para(f"back to back: P = max({c['k']}, {c['R'] * c['C'] // c['L']}, {c['L']}) = "
                     f"**{period}** steps a tile", sz=15, color=TEXT)]),
            band(ids, "When k ≥ R·C/L the skew and the drain are hidden: every PE does a MAC "
                      "every step.", y=5.55, sz=16),
            foot(ids, "docs/guide/dsp/systolic/systolic_theory.md in Waveflow: \"How long a tile "
                      "takes\"."),
            sldnum_ph(ids)]


def s_bounds(ids):
    c = N["centre"]
    e = N["engine"]
    return [title_ph(ids, "Three Bounds on a Product"),
            table(ids, L, 1.65, [1.5, 2.6], lo.ctr([["Bound", "Cycles"],
                                                  ["compute", "T · P"],
                                                  ["input", "k(m + n) / LW"],
                                                  ["output", "m·n / LW"]]), rowh=0.42, sz=14),
            textbox(ids, L, 3.45, 4.2, 1.9, [
                para("T = (m/R)(n/C) tiles, P = max(k, RC/L, L); LW values a word, a word a "
                     "cycle in and out", sz=13, color=MUTED, spcAft=6),
                para("Compute-bound when (§4's two-level rule, the product one tile)", sz=14,
                     color=TEXT),
                para("**m·n / (m + n)  ≥  R·C / LW**", sz=16, align="ctr", spcAft=4),
                para("Centre: 6.4, against 16 (64-bit) and 8 (128-bit)", sz=13, color=TEXT)]),
            lo.pic(ids, "bounds_bar", 5.2, 1.55, 7.35, 2.95),
            textbox(ids, 5.2, 4.55, 7.35, 0.95, [
                kit.bullet(f"64-bit: **{e['64']['interval']}** = the input's 160 + the command, "
                           "and ~9 cycles of the receiver's", sz=13, spcBef=0),
                kit.bullet(f"128-bit: **{e['128']['interval']}**: the core's 64 steps + ~30 a "
                           "command tie with the input's 81 words", sz=13)]),
            band(ids, f"An 8×{c['k']}×{c['n']} product cannot keep 32 PEs busy: the array waits "
                      "on its input.", y=5.6, h=0.55, sz=15),
            foot(ids, MEASURED + "  Products back to back, the interval between outputs."),
            sldnum_ph(ids)]


def s_bounds_practice(ids):
    return [title_ph(ids, "Which Bound?"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.7, W, 0.9, [
                para("The centre engine (R × C = 4 × 8, L = 4) runs products of **m = 16, "
                     "k = 16, n = 32**.  Assume one word a cycle in and one out.", sz=15,
                     color=TEXT)]),
            textbox(ids, L, 2.65, 7.5, 2.9, [
                part("(a)", "With 128-bit words (LW = 4): the compute, input and output bounds.  "
                            "Which binds?", 15, spcBef=0),
                part("(b)", "With 64-bit words (LW = 2)?", 15, spcBef=6),
                part("(c)", "With 64-bit words and m = 16, how large must n be to become "
                            "compute-bound?", 15, spcBef=6)]),
            homework(ids, "Three bounds"),
            sldnum_ph(ids)]


def s_bounds_solution(ids):
    b4 = mf.bounds(16, 16, 32, 4, 8, 4, 4)
    b2 = mf.bounds(16, 16, 32, 4, 8, 4, 2)
    assert b4 == {"compute": 256, "input": 192, "output": 128}
    assert b2 == {"compute": 256, "input": 384, "output": 256}
    return [title_ph(ids, "Which Bound?"), pill(ids, "SOLUTION"),
            label(ids, L, 1.65, W, 0.35, "T = (16/4)(32/8) = 16 tiles; P = max(16, 32/4, 4) = 16 "
                  "steps a tile.", sz=15, color=TEXT),
            textbox(ids, L, 2.15, 7.4, 3.4, [
                part("(a)", f"compute 16·16 = **{b4['compute']}**; input 16·48/4 = {b4['input']}; "
                            f"output 512/4 = {b4['output']}: **compute-bound**.  "
                            "mn/(m+n) = 10.7 ≥ 32/4 = 8", 15, spcBef=0),
                part("(b)", f"compute {b2['compute']}; input **{b2['input']}**; output "
                            f"{b2['output']}: **input-bound**.  10.7 < 32/2 = 16", 15, spcBef=8),
                part("(c)", "16n / (16 + n) ≥ 16 means 16n ≥ 256 + 16n: **never**.  "
                            "mn/(m+n) < m, so m must exceed 16 too: a square product needs "
                            "m = n ≥ 32", 15, spcBef=8)]),
            errcard(ids, 8.4, 2.15, 4.15, 1.9, "Common error", [
                "Making only one side large.  mn/(m + n) is held below the smaller of m and n: "
                "both dimensions must grow."], sz=13),
            sldnum_ph(ids)]


def s_resources(ids):
    sw = {p["name"]: p for p in N["sweep"]}
    return [title_ph(ids, "What an Array Costs"),
            lo.pic(ids, "resources_scale", L, 1.55, 6.4, 3.75),
            textbox(ids, 7.35, 1.6, 5.2, 3.7, [
                kit.bullet("**Four DSPs a PE**: a complex MAC is four real multiplies", sz=14,
                           spcBef=0),
                kit.bullet(f"{sw['small']['pes']} PEs: {sw['small']['dsp']} DSP;  "
                           f"{sw['big']['pes']} PEs: **{sw['big']['dsp']} DSP**;  16 × 16: "
                           f"{N['r16_fed']['csynth']['dsp']:,}", sz=14),
                kit.bullet("About 0.5 to 0.6k LUT and 0.6 to 0.8k FF a PE", sz=14),
                kit.bullet(f"Half the array (16 PEs, {sw['r2']['dsp']} DSP) runs 8×8×32 at "
                           f"**{N['half64']}** cycles, the same as 32 PEs: the input binds both",
                           sz=14)]),
            band(ids, "PEs are easy to add.  They only help if the data arrive fast enough.",
                 y=5.55, sz=16),
            foot(ids, "csynth estimates (Vitis HLS 2025.1, xczu48dr), Waveflow examples/systolic "
                      "resources.json; 16 × 16 is the fed configuration (512-bit words)."),
            sldnum_ph(ids)]


def s_timing16(ids):
    r16 = N["r16_fed"]
    imp = r16["impl"]
    mhz = 1000 / (4 - imp["wns_ns"])
    rows = [["16 × 16 engine, 512-bit words", "csynth estimate", "Vivado, implemented"],
            ["Clock (4 ns target)", f"{r16['csynth']['est_clock_ns']} ns: meets",
             f"^^WNS {imp['wns_ns']} ns^^: about {mhz:.0f} MHz"],
            ["DSP", f"{r16['csynth']['dsp']:,}", f"{imp['dsp']:,}"],
            ["with no_store (no partial-sum store)", "",
             f"!!WNS +{N['r16_no_store']['wns_ns']:.2f} ns: closes!!"]]
    return [title_ph(ids, "Systolic Means Local Wires: Control Too"),
            table(ids, L, 1.65, [4.6, 3.3, 3.9], rows, rowh=0.45, sz=14),
            textbox(ids, L, 3.6, 7.0, 1.9, [
                kit.bullet("The data move neighbour to neighbour.  But the step loop's "
                           "**control** reached all 256 PEs at once", sz=14, spcBef=0),
                kit.bullet("Worst path: that control fanning out to each PE's partial-sum store "
                           "(unused here: one panel)", sz=14),
                kit.bullet("csynth estimates each operation, not the wires: it said 2.92 ns", sz=14),
                kit.bullet(f"8 × 8 closes (+0.21 ns).  With every option, 16 × 16 still misses "
                           f"({N['r16_all_wns']} ns): the loop's enable is global", sz=14)]),
            card(ids, 8.05, 3.6, 4.5, 1.85, [
                para("**Back to fanout**", sz=15, spcAft=4),
                para("A signal to every PE is the broadcast of section 2, grown to 256 loads.  "
                     "It shows up only after place and route.", sz=13, color=TEXT)],
                fill=AMBERTINT),
            band(ids, "A systolic array scales only if every wire is local: data, enables and "
                      "stores.", y=5.6, h=0.55, sz=15),
            foot(ids, "Waveflow examples/systolic fed_impl.json, engine_scale.json: Vivado 2025.1 "
                      "out of context, xczu48dr at 4 ns."),
            sldnum_ph(ids)]


# ============================================================ section 6 ======
# Tiling, in two stages: first the tile is the array (R x C), counted and pipelined; then the
# tile is larger than the array (Tm x Tn), held on chip, which cuts only the reads.
#: the running example: Waveflow's centre engine, a 4 x 8 array, one 8 x 8 x 32 product
EXR, EXC, EXL, EXLW = N["centre"]["R"], N["centre"]["C"], N["centre"]["L"], 4
EXM, EXK, EXN = N["centre"]["m"], N["centre"]["k"], N["centre"]["n"]
assert (EXR, EXC, EXL, EXM, EXK, EXN) == (4, 8, 4, 8, 8, 32)
TILE_TINTS = (TINT, AMBERTINT, TEALTINT)


def one_level(M, K, Nn, R, C):
    """Tiles of R x C: (A reads, B reads, C writes, MACs, array steps)."""
    tiles = (M // R) * (Nn // C)
    return tiles * R * K, tiles * K * C, M * Nn, M * K * Nn, M * K * Nn // (R * C)


def two_level(M, K, Nn, Tm, Tn, R, C):
    """Memory tiles of Tm x Tn, run as (Tm/R)(Tn/C) array tiles from BRAM."""
    tiles = (M // Tm) * (Nn // Tn)
    return tiles * Tm * K, tiles * K * Tn, M * Nn, M * K * Nn, M * K * Nn // (R * C)


def tile_pipe(n, R, C, K, L, LW, overlap):
    """The four phases of n tiles of R x C, streamed: one level stores no strip of A or B.
    Returns {phase: [(start, end), ...]} and, for the compute row, the skew tail.

    read    (R + C)·K / LW  cycles: the tile's A and B, a column of A and a row of B a step,
                            through small FIFOs
    compute K               steps, each as soon as its operands arrive: under the read, at the
                            read's pace when the read is slower; the last PE finishes R + C - 2
                            steps after the first (the skew)
    drain   R·C / L         steps: the sums leave the PEs (through shadows), L a step
    write   R·C / LW        cycles: the tile to memory

    One at a time, the next tile's read waits for the last write.  Overlapped, the read streams
    tile after tile.  Drawn here only for a read-bound array (the read never waits on the
    FIFOs: (R + C)·K / LW >= K)."""
    rd, sk, dr, wr = (R + C) * K / LW, R + C - 2, R * C / L, R * C / LW
    assert rd >= K
    ph = {"read": [], "compute": [], "drain": [], "write": []}
    tail = []
    for t in range(n):
        if overlap:
            s = ph["read"][-1][1] if t else 0
        else:
            s = ph["write"][-1][1] if t else 0
        ph["read"].append((s, s + rd))
        s = max(s, ph["compute"][-1][1] if t else 0)
        e = max(s + K, ph["read"][-1][1])
        ph["compute"].append((s, e))
        tail.append((e, e + sk))
        s = max(e + sk, ph["drain"][-1][1] if t else 0)
        ph["drain"].append((s, s + dr))
        s = max(s + dr, ph["write"][-1][1] if t else 0)
        ph["write"].append((s, s + wr))
    return ph, tail


def _pipe_rows(ph, tail):
    """tile_pipe's result as sm.gantt rows: tile numbers on the bars; the compute pale where it
    runs at the read's pace, the skew paler."""
    colors = {"read": PH_LOAD, "compute": "F7A072", "drain": "8E6CC0", "write": PH_STORE}
    rows = []
    for name in ("read", "compute", "drain", "write"):
        tcol = TEXT if name == "compute" else WHITE
        spans = [(a, b, str(t), colors[name], tcol) for t, (a, b) in enumerate(ph[name])]
        if name == "compute":
            # back to back, the next tile's operands follow at once: a tail shows only where
            # nothing follows it (no skew between tiles)
            starts = [a for a, _ in ph["compute"]]
            spans += [(a, b, "", "FCE3D3", TEXT) for t, (a, b) in enumerate(tail)
                      if t + 1 == len(tail) or starts[t + 1] >= b]
        rows.append((name, spans))
    return rows


EX_T = (EXM // EXR) * (EXN // EXC)
EX_SEQ, EX_SEQ_TAIL = tile_pipe(3, EXR, EXC, EXK, EXL, EXLW, overlap=False)
EX_OVL, EX_OVL_TAIL = tile_pipe(EX_T, EXR, EXC, EXK, EXL, EXLW, overlap=True)
EX_P = (EXR + EXC) * EXK // EXLW
EX_TOTAL = EX_T * EX_P + (EXR + EXC - 2) + EXR * EXC // EXL + EXR * EXC // EXLW
assert EX_T == 8 and EX_P == 24 and EX_TOTAL == 218
assert EX_SEQ["write"][0][1] == 50 and EX_SEQ["write"][-1][1] == 150
assert [a for a, _ in EX_OVL["read"]] == [24 * t for t in range(8)]
assert EX_OVL["write"][-1][1] == EX_TOTAL


LOOP_ONE = """
for i in 0 .. M/R-1:            # tile rows
  for j in 0 .. N/C-1:          # tile columns
    load A rows of tile i       # R × K
    load B columns of tile j    # K × C
    run the array               # K + R + C − 2 steps
    drain C(i, j), write it     # R × C
"""


def s_one_level(ids):
    cw = 0.36
    out = [title_ph(ids, "Tiles the Size of the Array")]
    xa, ya = L + 0.15, 2.4
    out += grid(ids, xa, ya, 4, 1, 4 * cw, cw, hi={(1, 0): SLATETINT}, line=SLATE,
                text=lambda r, c: "R × K" if r == 1 else "", sz=9)
    out += [label(ids, xa - 0.2, ya - 0.33, 4 * cw + 0.4, 0.3, "A: M × K", sz=11, align="ctr")]
    xb, yb = xa + 4 * cw + 0.4, 1.95
    out += grid(ids, xb, yb, 1, 4, cw, 4 * cw, hi={(0, 2): AMBERTINT}, line=AMBER,
                text=lambda r, c: "K×C" if c == 2 else "", sz=8)
    xc = xb + 4 * cw + 0.4
    out += grid(ids, xc, ya, 4, 4, cw, cw, hi={(1, 2): "DCC8EA"}, line=VIOLET,
                text=lambda r, c: "R×C" if (r, c) == (1, 2) else "", sz=7)
    out += [label(ids, xb - 0.2, yb + 4 * cw + 0.03, 4 * cw + 0.4, 0.3, "B: K × N", sz=11,
                  align="ctr"),
            label(ids, xc - 0.2, ya - 0.33, 4 * cw + 0.4, 0.3, "C: M × N", sz=11,
                  align="ctr"),
            label(ids, L, 4.05, 6.0, 0.6, "Tile (i, j) of C needs row strip i of A and column "
                  "strip j of B, all of K", sz=13, color=TEXT, align="ctr"),
            card(ids, L, 4.55, 5.9, 0.9, [
                para("**Storage**: R·C sums (+ R·C shadows), the skew registers and small "
                     "FIFOs.  **No BRAM**: no value of A or B is used twice on chip.", sz=13,
                     color=TEXT)], anchor="ctr"),
            col(ids, 6.75, 5.8, [
                "The simplest tiling: **a tile is what the array holds**, R × C",
                ("-", "C is cut into (M/R)·(N/C) tiles"),
                ("-", "each is §3's one tile: K + R + C − 2 steps"),
                "Row strip i of A serves a whole row of tiles",
                ("-", "but the array holds only one tile: it is **read again** for each")],
                y=1.6, h=2.4, sz=15, sub=13),
            lo.code(ids, 6.75, 4.0, 5.8, LOOP_ONE, sz=11),
            band(ids, "The loop nest is the whole design: one tile at a time, its operands from "
                      "memory.", y=5.6, h=0.55, sz=15),
            sldnum_ph(ids)]
    return out


def s_one_level_count(ids):
    a, b, c, macs, steps = one_level(EXM, EXK, EXN, EXR, EXC)
    assert (a, b, c, macs, steps) == (256, 512, 256, 2048, 64)
    rows = [["", "One tile", "The whole product", "Each element"],
            ["A read", "R·K", "(M/R)(N/C)·R·K = **MKN / C**", "read N/C times"],
            ["B read", "K·C", "(M/R)(N/C)·K·C = **MKN / R**", "read M/R times"],
            ["C written", "R·C", "**MN**", "once"],
            ["MACs", "R·C·K", "**MKN**", ""],
            ["Array steps", "K, back to back", "MKN / (R·C) + R + C − 2", "skew paid once"]]
    return [title_ph(ids, "One Level: Reads, Writes and Compute"),
            table(ids, L, 1.65, [1.5, 1.7, 3.3, 1.9], lo.ctr(rows), rowh=0.42, sz=14),
            card(ids, 9.35, 1.65, 3.2, 2.5, [
                para(f"{EXR} × {EXC} array,  {EXM} × {EXK} × {EXN}", sz=13, color=VIOLET, b=True,
                     spcAft=4),
                para(f"A read {EXN // EXC}×: **{a}** values", sz=13, color=TEXT),
                para(f"B read {EXM // EXR}×: **{b}** values", sz=13, color=TEXT),
                para(f"C written: {c}", sz=13, color=TEXT),
                para(f"{macs:,} MACs:  **{steps}** steps", sz=13, color=TEXT)]),
            textbox(ids, L, 4.3, W, 1.1, [
                para("Intensity of the reads:  R·C·K / ((R + C)·K)  =  **R·C / (R + C)**", sz=17,
                     color=TEXT, align="ctr", spcAft=4),
                para(f"set by the array alone, not by M, K or N:  {EXR}·{EXC} / {EXR + EXC} ≈ "
                     f"{EXR * EXC / (EXR + EXC):.1f} MACs a value", sz=14, color=MUTED,
                     align="ctr")]),
            band(ids, "Every value of A is read once for each tile in its row: N/C times.", y=5.6,
                 h=0.55, sz=15),
            sldnum_ph(ids)]


def _pipe_card(ids, x, y, w, h):
    step = (EXR + EXC) // EXLW
    return card(ids, x, y, w, h, [
        para(f"{EXR} × {EXC} array, K = {EXK}, L = {EXL}, LW = {EXLW}", sz=13, color=VIOLET,
             b=True, spcAft=4),
        para(f"read (R + C)·K / LW = {EX_P}: a step every {step} cycles", sz=13, color=TEXT),
        para(f"compute K = {EXK} steps, under the read;  skew {EXR + EXC - 2}", sz=13,
             color=TEXT),
        para(f"drain R·C / L = {EXR * EXC // EXL};  write R·C / LW = {EXR * EXC // EXLW}",
             sz=13, color=TEXT)])


def s_pipe_seq(ids):
    one = int(EX_SEQ["write"][0][1])
    assert one == EX_P + (EXR + EXC - 2) + EXR * EXC // EXL + EXR * EXC // EXLW
    return [title_ph(ids, "One Tile at a Time"),
            col(ids, L, 6.6, [
                "Four phases a tile; the next tile waits for the write:",
                ("-", "**read**: stream A and B in, a column of A and a row of B a step"),
                ("-", "**compute**: each step as its operands arrive, then the skew"),
                ("-", "**drain** the R·C sums out of the PEs, L a step;  **write** the tile"),
                "Operands carry a **valid bit**: a PE adds only when both are valid",
                ("-", "the array waits on the read with no global stall signal (§2's vdly)")],
                y=1.6, h=2.5, sz=15, sub=13),
            _pipe_card(ids, 7.35, 1.65, 5.2, 1.4),
            label(ids, 7.35, 3.15, 5.2, 0.6, f"A tile every **{one}** cycles: "
                  "max((R+C)K/LW, K) + R + C − 2 + RC/L + RC/LW", sz=13, color=TEXT),
            label(ids, L, 3.95, W, 0.3, "Bars: tiles 0, 1, 2.  Pale compute: the array at the "
                  "read's pace; paler: the skew.", sz=11),
            *sm.gantt(ids, _pipe_rows(EX_SEQ, EX_SEQ_TAIL), 152, [0, 24, 50, 100, 150],
                      x=L, y=4.25, w=W, lab_w=1.1, row_h=0.26, gap=0.05),
            band(ids, f"The array does {EXK} steps of work in {one} cycles: busy "
                      f"{100 * EXK // one}% of the time.", y=5.8, h=0.45, sz=15),
            sldnum_ph(ids)]


def s_pipe_array(ids):
    """PE (i, j) works on tile u's operand k at step u·K + k + i + j: three tiles back to back
    on a 2 x 2 array with K = 3."""
    R = C = 2
    K, ntiles, nsteps = 3, 3, 11
    pes = [(0, 0), (0, 1), (1, 0), (1, 1)]
    x0, y0, lw_, cw, rh = L, 1.65, 1.5, 0.6, 0.4
    out = [title_ph(ids, "Back to Back in the Array")]
    out += [shape(ids, x0, y0, lw_, rh, fill=VIOLET, line=WHITE,
                  paras=[para("step", sz=12, color=WHITE, b=True, align="ctr")])]
    for s in range(nsteps):
        out.append(shape(ids, x0 + lw_ + s * cw, y0, cw, rh, fill=VIOLET, line=WHITE,
                         paras=[para(str(s), sz=12, color=WHITE, b=True, align="ctr")]))
    handoffs = []
    for r, (i, j) in enumerate(pes):
        y = y0 + (r + 1) * rh
        out.append(shape(ids, x0, y, lw_, rh, fill=WHITE, line=GRAYLINE, lw=0.75,
                         paras=[para(f"PE ({i}, {j})", sz=12, align="ctr")]))
        for s in range(nsteps):
            u, k = divmod(s - i - j, K)
            on = s >= i + j and u < ntiles
            out.append(shape(ids, x0 + lw_ + s * cw, y, cw, rh,
                             fill=TILE_TINTS[u] if on else WHITE, line=GRAYLINE, lw=0.75,
                             paras=[para(f"k{k}" if on else "", sz=11, align="ctr")]))
            if on and k == 0 and u > 0:
                handoffs.append((x0 + lw_ + s * cw, y))
    out += [shape(ids, hx, hy, cw, rh, line=VIOLET, lw=2.25) for hx, hy in handoffs]
    lx = x0 + lw_ + nsteps * cw + 0.35
    for u in range(ntiles):
        out += [shape(ids, lx, y0 + 0.05 + u * 0.42, 0.35, 0.3, fill=TILE_TINTS[u], line=GRAYLINE),
                label(ids, lx + 0.45, y0 + 0.03 + u * 0.42, 2.5, 0.3, f"tile {u}", sz=12,
                      color=TEXT)]
    out += [shape(ids, lx, y0 + 0.05 + 3 * 0.42, 0.35, 0.3, line=VIOLET, lw=2.25),
            label(ids, lx + 0.45, y0 + 0.03 + 3 * 0.42, 2.6, 0.3, "hand-off to the shadow",
                  sz=12, color=TEXT)]
    assert len(handoffs) == 8 and (R + C - 2) + ntiles * K - 1 == nsteps - 1
    out += [label(ids, L, 3.75, W, 0.3, f"{R} × {C} array, K = {K}: PE (i, j) does tile u's "
                  "operand k at step **u·K + k + i + j**", sz=13, color=TEXT),
            col(ids, L, 6.0, [
                "Row 0 takes tile 1's first value at step K, right after tile 0's last",
                ("-", "every PE goes straight from k = K−1 of one tile to k = 0 of the next"),
                ("-", "the skew is paid **once**, not once a tile")], y=4.15, h=1.4, sz=14,
                sub=13),
            col(ids, 6.75, 5.8, [
                "But PE (i, j) still holds tile 0's c_{ij}",
                ("-", "a **shadow register** takes it; the accumulator restarts at 0"),
                ("-", "the shadows drain R·C / L steps, done before the next hand-off: "
                      "**K ≥ R·C / L**")], y=4.15, h=1.4, sz=14, sub=13),
            band(ids, "Back to back, a tile holds the array K steps, not K + R + C − 2.", y=5.6,
                 h=0.55, sz=15),
            sldnum_ph(ids)]
    return out


def s_pipe_overlap(ids):
    one = int(EX_SEQ["write"][0][1])
    return [title_ph(ids, "The Tile Pipeline"),
            col(ids, L, 6.6, [
                "The read streams tile after tile, with no gap",
                ("-", "the array computes tile t as it arrives (back to back: no skew between tiles)"),
                ("-", "meanwhile the shadows drain, and the writer writes, the tiles before"),
                "A tile leaves every **P** cycles, the slowest phase:"],
                y=1.6, h=1.8, sz=15, sub=13),
            card(ids, 7.35, 1.6, 5.2, 1.0, [
                para("P = max( (R+C)·K / LW,  K,  R·C / L,  R·C / LW )", sz=15, color=VIOLET,
                     b=True, align="ctr", spcAft=2),
                para("read,  compute,  drain,  write", sz=12, color=MUTED, align="ctr")],
                anchor="ctr"),
            label(ids, L, 3.4, W, 0.3, f"{EXR} × {EXC} array, K = {EXK}, L = {EXL}, LW = {EXLW};  "
                  f"a product of M = {EXM}, N = {EXN}: (M/R)(N/C) = **{EX_T} tiles**, numbered "
                  f"0 to {EX_T - 1}.  Pale compute: one step every {(EXR + EXC) // EXLW} cycles.",
                  sz=12, color=TEXT),
            *sm.gantt(ids, _pipe_rows(EX_OVL, EX_OVL_TAIL), 220,
                      [0, 24, 48, 72, 96, 120, 144, 168, 192, EX_TOTAL],
                      x=L, y=3.8, w=W, lab_w=1.1, row_h=0.28, gap=0.06),
            band(ids, f"A tile every {EX_P} cycles, not {one}.  The read port paces it; the array "
                      f"works one step in {(EXR + EXC) // EXLW}.", y=5.75, h=0.5, sz=15),
            sldnum_ph(ids)]


def s_pipe_total(ids):
    T, sk, dr, wr = EX_T, EXR + EXC - 2, EXR * EXC // EXL, EXR * EXC // EXLW
    lw2 = EXR + EXC
    wr2 = EXR * EXC / lw2
    fast = T * EXK + sk + dr + wr2
    assert round(fast, 1) == 84.7
    return [title_ph(ids, "Time for the Whole Product"),
            card(ids, L, 1.65, W, 0.95, [
                para("T = (M/R)·(N/C) tiles:   time ≈ **T·P  +  (R + C − 2)  +  R·C / L  +  "
                     "R·C / LW**", sz=19, color=VIOLET, align="ctr")], anchor="ctr"),
            col(ids, L, 6.3, [
                "**T·P**: the steady state, a tile every P",
                "**R + C − 2**: the skew, paid **once**",
                ("-", "fill: the far PE starts R + C − 2 steps after PE (0, 0)"),
                ("-", "flush: PE (0, 0) finishes R + C − 2 steps before it"),
                "**R·C / L + R·C / LW**: the last tile's drain and write"],
                y=2.85, h=2.6, sz=15, sub=13),
            card(ids, 7.15, 2.85, 5.4, 2.55, [
                para(f"{EXR} × {EXC} array, {EXM} × {EXK} × {EXN}: T = {T}", sz=14, color=VIOLET,
                     b=True, spcAft=6),
                para(f"LW = {EXLW}: P = {EX_P} (the read)", sz=14, color=TEXT),
                para(f"{T}·{EX_P} + {sk} + {dr} + {wr} = **{EX_TOTAL}** cycles", sz=14,
                     color=TEXT, spcAft=8),
                para(f"LW = {lw2}: P = K = {EXK} (compute-bound)", sz=14, color=TEXT),
                para(f"{T}·{EXK} + {sk} + {dr} + {wr2:.1f} ≈ **{fast:.0f}** cycles", sz=14,
                     color=TEXT),
                para(f"= MKN/(R·C) + R + C − 2 + …:  {T * EXK} steps of work", sz=12,
                     color=MUTED)]),
            band(ids, "For a large product T·P is everything: the fill and flush are paid once.",
                 y=5.6, h=0.55, sz=15),
            sldnum_ph(ids)]


def s_pipe_pace(ids):
    def terms(lw):
        return [(EXR + EXC) * EXK / lw, EXK, EXR * EXC / EXL, EXR * EXC / lw]

    lw2 = EXR + EXC
    t4, t12 = terms(EXLW), terms(lw2)
    assert max(t4) == 24 and max(t12) == EXK

    def f(v):
        return f"{v:g}" if v == int(v) else f"{v:.1f}"
    names = [("read", "(R + C)·K / LW"), ("compute", "K"), ("drain", "R·C / L"),
             ("write", "R·C / LW")]
    rows = [["Phase", "Cycles a tile", f"LW = {EXLW}", f"LW = {lw2}"]]
    for (n_, form), a, b in zip(names, t4, t12):
        rows.append([n_, form, f"**{f(a)}**" if a == max(t4) else f(a),
                     f"**{f(b)}**" if b == max(t12) else f(b)])
    rows.append(["P", "the max", f"**{f(max(t4))}**", f"**{f(max(t12))}**"])
    return [title_ph(ids, "What Sets the Pace"),
            table(ids, L, 1.65, [1.4, 2.4, 1.3, 1.3], lo.ctr(rows), rowh=0.4, sz=14),
            col(ids, 7.35, 5.2, [
                "Compute-bound when the read keeps up:",
                ("-", "(R + C)·K / LW ≤ K"),
                ("-", "each step the array eats a column of A and a row of B: R + C values"),
                "Short K: the drain binds (K < R·C / L)"], y=1.6, h=2.6, sz=15, sub=13),
            card(ids, L, 4.25, W, 1.15, [
                para("compute-bound  ⇔  **LW ≥ R + C**", sz=20, color=VIOLET, align="ctr",
                     spcAft=4),
                para("the same as  R·C/(R + C) ≥ R·C/LW:  the tile's intensity at the ridge",
                     sz=13, color=MUTED, align="ctr")], anchor="ctr"),
            band(ids, f"A {EXR} × {EXC} array needs {lw2} values a cycle; {EXLW} arrive.  With "
                      "tiles the size of the array, only a wider port helps.", y=5.6, h=0.55,
                 sz=15),
            sldnum_ph(ids)]


LOOP_TWO = """
for i in 0 .. M/Tm-1:                # memory tiles
  for j in 0 .. N/Tn-1:
    load A(i): Tm × K, B(j): K × Tn  # DRAM → BRAM, once
    for ii in 0 .. Tm/R-1:           # array tiles,
      for jj in 0 .. Tn/C-1:         #   from BRAM
        run the array on (ii, jj)    # K steps each
    write C(i, j): Tm × Tn
"""


def s_two_level(ids):
    cw = 0.32
    out = [title_ph(ids, "Two-Level Tiling")]
    xa = L + 0.15
    xb, yb = xa + 4 * cw + 0.35, 1.9
    yc = ya = yb + 4 * cw + 0.4
    out += grid(ids, xa, ya, 4, 1, 4 * cw, cw, hi={(0, 0): SLATETINT, (1, 0): SLATETINT},
                line=SLATE)
    out += [shape(ids, xa, ya, 4 * cw, 2 * cw, line=SLATE, lw=2.5),
            label(ids, xa - 0.2, ya + 4 * cw + 0.03, 4 * cw + 0.4, 0.3, "A: Tm × K strip",
                  sz=11, align="ctr")]
    out += grid(ids, xb, yb, 1, 8, cw, 4 * cw, hi={(0, c): AMBERTINT for c in range(4, 8)},
                line=AMBER)
    out += [shape(ids, xb + 4 * cw, yb, 4 * cw, 4 * cw, line=AMBER, lw=2.5),
            label(ids, xb + 8 * cw + 0.05, yb + 0.45, 1.4, 0.3, "B: K × Tn strip", sz=11)]
    xc = xb
    hiC = {(r, c): "EDE4F5" for r in range(2) for c in range(4, 8)}
    hiC[(1, 5)] = "B9A0D8"
    out += grid(ids, xc, yc, 4, 8, cw, cw, hi=hiC, line=VIOLET,
                text=lambda r, c: "R×C" if (r, c) == (1, 5) else "", sz=6)
    out += [shape(ids, xc + 4 * cw, yc, 4 * cw, 2 * cw, line=VIOLET, lw=2.5),
            label(ids, xc - 0.3, yc + 4 * cw + 0.03, 8 * cw + 0.6, 0.3,
                  "C: a Tm × Tn tile (outlined) of R × C array tiles", sz=11, align="ctr")]
    out += [col(ids, 6.75, 5.8, [
                "**Level 1, the array**: R × C, sized by DSPs and timing",
                "**Level 2, the memory tile**: Tm × Tn in BRAM, sized by the DRAM port",
                ("-", "A's Tm × K strip and B's K × Tn strip: read from DRAM **once**"),
                ("-", "then (Tm/R)·(Tn/C) array tiles, fed from BRAM"),
                ("-", "BRAM gives the R + C values a step: A by rows, B by columns (§3)")],
                y=1.6, h=2.6, sz=15, sub=13),
            lo.code(ids, 6.75, 4.1, 5.8, LOOP_TWO, sz=10),
            band(ids, "Size the array for compute, the tile for memory.", y=5.75, h=0.5,
                 sz=15),
            sldnum_ph(ids)]
    return out


def s_two_level_count(ids):
    Tm, Tn = EXM, EXN
    a1, b1, c1, macs, st = one_level(EXM, EXK, EXN, EXR, EXC)
    a2, b2, c2, _, st2 = two_level(EXM, EXK, EXN, Tm, Tn, EXR, EXC)
    assert (a2, b2, a1 + b1, a2 + b2, st2) == (64, 256, 768, 320, 64)
    rows = [["", "One level: R × C", "Two levels: Tm × Tn", "Saving"],
            ["A read", "MKN / **C**", "MKN / **Tn**", "÷ Tn / C"],
            ["B read", "MKN / **R**", "MKN / **Tm**", "÷ Tm / R"],
            ["C written", "MN", "MN", "none"],
            ["Array steps", "MKN / (R·C)", "MKN / (R·C)", "none"],
            ["Intensity of the reads", "R·C / (R + C)", "**Tm·Tn / (Tm + Tn)**", ""]]
    return [title_ph(ids, "What Two Levels Save"),
            table(ids, L, 1.65, [2.3, 2.0, 2.3, 1.3], lo.ctr(rows), rowh=0.42, sz=14),
            card(ids, 8.75, 1.65, 3.8, 2.55, [
                para(f"{EXR} × {EXC} array,  {EXM} × {EXK} × {EXN}", sz=13, color=VIOLET, b=True,
                     spcAft=4),
                para(f"one level: {a1} + {b1} = **{a1 + b1}** values: {(a1 + b1) // EXLW} "
                     f"words", sz=13, color=TEXT, spcAft=3),
                para(f"two levels, one {Tm} × {Tn} tile: {a2} + {b2} = **{a2 + b2}**: "
                     f"{(a2 + b2) // EXLW} words", sz=13, color=TEXT, spcAft=3),
                para(f"compute: {st} steps either way", sz=13, color=TEXT)]),
            col(ids, L, W, [
                "R and C become Tm and Tn in the denominators: **only the reads drop**",
                ("-", "the same MACs, the same array steps, the same writes of C"),
                "The price: K·(Tm + Tn) values of BRAM, twice that double-buffered",
                ("-", "one level needs none: registers and FIFOs only")],
                y=4.3, h=1.25, sz=15, sub=13),
            band(ids, "Grow the tile, not the array.", y=5.75, h=0.5, sz=16),
            sldnum_ph(ids)]


def s_tiles(ids):
    cw = 0.36
    out = [title_ph(ids, "Tiles and Panels")]
    xa, ya = L + 0.2, 2.35
    hiA = {(1, p): SLATETINT for p in range(4)}
    out += grid(ids, xa, ya, 3, 4, cw * 1.2, cw * 1.2, hi=hiA,
                text=lambda r, c: f"A{r}{c}" if r == 1 else "", sz=9, line=SLATE)
    out += [label(ids, xa, ya - 0.33, 4 * cw * 1.2, 0.3, "A: row tiles × panels", sz=11,
                  align="ctr")]
    xb, yb = xa + 4 * cw * 1.2 + 0.4, 1.65
    hiB = {(p, 2): AMBERTINT for p in range(4)}
    out += grid(ids, xb, yb, 4, 3, cw * 1.2, cw * 1.2, hi=hiB,
                text=lambda r, c: f"B{r}{c}" if c == 2 else "", sz=9, line=AMBER)
    xc = xb + 3 * cw * 1.2 + 0.4
    out += grid(ids, xc, ya, 3, 3, cw * 1.2, cw * 1.2, hi={(1, 2): "DCC8EA"},
                text=lambda r, c: "C12" if (r, c) == (1, 2) else "", sz=9, line=VIOLET)
    out += [label(ids, xc, ya - 0.33, 3 * cw * 1.2, 0.3, "C: tiles", sz=11, align="ctr"),
            label(ids, xb - 0.1, yb + 4 * cw * 1.2 + 0.02, 3 * cw * 1.2 + 0.2, 0.3,
                  "B: panels × column tiles", sz=11, align="ctr"),
            label(ids, L, 4.05, 6.2, 0.4, "C(i, j) = Σ_{p} A(i, p) · B(p, j)", sz=17,
                  color=VIOLET, b=True, align="ctr")]
    out += [col(ids, 6.9, 5.65, [
                "K too long for BRAM?  Cut it into **panels** of Tk: K/Tk of them",
                "Memory tile C(i, j) = one row of A's blocks × one column of B's",
                ("-", "a block matrix product: the same rule as numbers"),
                "The tile's Tm × Tn partial sums stay on chip, beside the array",
                ("-", "sum the panels, round once, write the tile")], y=1.7, h=3.8, sz=16,
                sub=14),
            band(ids, "A product of any size becomes a sequence of products the chip can hold.",
                 y=5.55, sz=16),
            foot(ids, "Waveflow's SystolicEngineMem: tiles of Mmax × Nmax, panels of Kmax "
                      "(docs/guide/dsp/systolic/systolic_engine_mem.md); figure redrawn."),
            sldnum_ph(ids)]
    return out


def s_traffic(ids):
    return [title_ph(ids, "How Big a Tile?"),
            col(ids, L, 6.2, [
                "One Tm × Tn tile over all of K:",
                ("-", "reads **K·(Tm + Tn)** values, does **Tm·Tn·K** MACs"),
                ("-", "intensity  **Tm·Tn / (Tm + Tn)**:  T/2 for a square tile"),
                "Compute-bound at the array's ridge (§1): R·C MACs a cycle, LW values a "
                "cycle, so Tm·Tn/(Tm + Tn) ≥ R·C/LW",
                ("-", "a square tile: **T ≥ 2·R·C / LW**"),
                ("-", "one level (T = R = C) needs LW ≥ 2R: the port, not the tile"),
                "Bigger tiles: fewer re-reads, more BRAM"], h=4.1, sz=16, sub=14),
            lo.pic(ids, "tile_intensity", 7.05, 1.55, 5.5, 3.0),
            label(ids, 7.05, 4.6, 5.5, 0.6, "A tile is compute-bound above its array's line: "
                  "a 16 × 16 array at 4 values a word needs T ≥ 128.", sz=12, color=TEXT),
            band(ids, "Bigger arrays need bigger tiles, or wider memory, to stay busy.", y=5.55,
                 sz=16),
            sldnum_ph(ids)]


LOOP_OS = """
for i in 0 .. M/Tm-1:              # output-stationary
  for j in 0 .. N/Tn-1:
    acc = 0                        # on chip, exact
    for p in 0 .. K/Tk-1:
      acc += A(i,p) · B(p,j)
    C(i,j) = round(acc)            # written once
"""

LOOP_K = """
for p in 0 .. K/Tk-1:              # K outermost
  for i in 0 .. M/Tm-1:
    for j in 0 .. N/Tn-1:
      S(i,j) = S(i,j) + A(i,p)·B(p,j)  # S in memory
C = round(S)
"""


def s_loop_order(ids):
    return [title_ph(ids, "Loop Order"),
            label(ids, L, 1.6, 5.8, 0.3, "Output-stationary (Waveflow)", sz=14, color=TEXT,
                  b=True),
            lo.code(ids, L, 1.95, 5.8, LOOP_OS, sz=12),
            label(ids, 6.75, 1.6, 5.8, 0.3, "K outermost", sz=14, color=TEXT, b=True),
            lo.code(ids, 6.75, 1.95, 5.8, LOOP_K, sz=12),
            textbox(ids, L, 3.6, 5.8, 1.9, [
                kit.bullet("A tile's sums never leave the chip", sz=14, spcBef=0),
                kit.bullet("Any K: the tile's sums stay on chip while the panels stream past",
                           sz=14),
                kit.bullet("A and B re-read per tile", sz=14)]),
            textbox(ids, 6.75, 3.6, 5.8, 1.9, [
                kit.bullet("A panel of B can stay for all of C (weight-stationary over tiles)",
                           sz=14, spcBef=0),
                kit.bullet("But every partial sum S goes to memory and back: **2·M·N** wide "
                           "values a panel", sz=14),
                kit.bullet("Waveflow has no accumulation through memory yet", sz=14)]),
            band(ids, "Discuss: when would K-outer win?  What would the hardware need?", y=5.55,
                 sz=16),
            sldnum_ph(ids)]


def panel_cost(M, K, Nn, R, C, L, LW, Tm, Tn, Tk=None):
    """Two-level tiling, without panels (Tk=None) or with panels of Tk: cycles and storage.
    Storage is in values; the sums with panels are wide."""
    kk = K if Tk is None else Tk
    return {"compute": M * K * Nn // (R * C),
            "read": M * K * Nn * (Tm + Tn) // (Tm * Tn * LW),
            "write": M * Nn // LW,
            "drain": M * Nn * (K // kk) // L,
            "ab": kk * (Tm + Tn),
            "sums": R * C if Tk is None else Tm * Tn}


#: slide 42's 16 x 16 array at 4 values a word, at its tile T = 2RC/LW = 128
PNR, PNL, PNLW, PNK, PNT, PNTK = 16, 4, 4, 1024, 128, 128


def s_panel_count(ids):
    R = C = PNR
    nop = panel_cost(PNK, PNK, PNK, R, C, PNL, PNLW, PNT, PNT)
    pan = panel_cost(PNK, PNK, PNK, R, C, PNL, PNLW, PNT, PNT, PNTK)
    assert PNT == 2 * R * C // PNLW and PNTK >= R * C // PNL
    assert (pan["compute"], pan["read"], pan["write"]) == (4_194_304, 4_194_304, 262_144)
    assert (nop["drain"], pan["drain"]) == (262_144, 2_097_152)
    assert pan["drain"] <= pan["compute"]
    assert (nop["ab"], pan["ab"], pan["sums"]) == (262_144, 32_768, 16_384)
    assert all(nop[k] == pan[k] for k in ("compute", "read", "write"))
    rows = [["", "Two levels", "+ panels of Tk"],
            ["Compute (steps)", "MKN / (R·C)", "MKN / (R·C)"],
            ["Read A, B (cycles)", "MKN·(1/Tm + 1/Tn) / LW", "MKN·(1/Tm + 1/Tn) / LW"],
            ["Write C (cycles)", "MN / LW", "MN / LW"],
            ["Drain (cycles)", "MN / L", "MN·**(K/Tk)** / L"],
            ["Store A, B", "K·(Tm + Tn)", "**Tk**·(Tm + Tn)"],
            ["Store sums", "R·C, in the array", "**Tm·Tn**, wide, in BRAM"]]
    f = "{:,}".format
    return [title_ph(ids, "What Panels Cost"),
            table(ids, L, 1.65, [2.2, 2.7, 2.8], lo.ctr(rows), rowh=0.38, sz=14),
            card(ids, 8.75, 1.65, 3.8, 2.66, [
                para(f"{R} × {C} array,  L = LW = {PNL}", sz=13, color=VIOLET, b=True,
                     spcAft=2),
                para(f"M = N = K = {PNK},  T = {PNT},  Tk = {PNTK}", sz=13, color=VIOLET,
                     b=True, spcAft=4),
                para(f"compute {f(pan['compute'])},  read {f(pan['read'])}: at the ridge",
                     sz=12, color=TEXT, spcAft=3),
                para(f"drain {f(nop['drain'])} → {f(pan['drain'])}: still hidden",
                     sz=12, color=TEXT, spcAft=3),
                para(f"A, B: {f(nop['ab'])} → **{f(pan['ab'])}** values", sz=12, color=TEXT,
                     spcAft=3),
                para(f"sums: {f(nop['sums'])} → **{f(pan['sums'])}** wide values", sz=12,
                     color=TEXT, spcAft=3),
                para("double-buffer the panels to prefetch: ×2", sz=12, color=TEXT)]),
            col(ids, L, W, [
                "Panels leave compute, reads and writes alone: **Tm, Tn set the traffic**",
                ("-", "the array drains K/Tk times as often: hidden while **Tk ≥ R·C / L**"),
                "Storage moves from A and B to C: the Tm × Tn sums are the part you can't "
                "shrink"],
                y=4.45, h=1.2, sz=15, sub=13),
            band(ids, "Tm × Tn buys the reuse; Tk only has to fit.", y=5.75, h=0.5, sz=16),
            sldnum_ph(ids)]


def flow_counts(M, K, Nn, R, C):
    """One level, an R x C array.  Output-stationary: PE (i, j) keeps c_ij over all of K.
    Weight-stationary: PE (k, j) keeps b_kj (B is the weights); each R x C block of B serves all
    M rows of A, and its partial sums leave the array into M x C accumulators."""
    os_ = {"a": M * K * Nn // C, "b": M * K * Nn // R, "sums": M * Nn, "c": M * Nn}
    blocks = (K // R) * (Nn // C)
    ws = {"a": blocks * M * R, "b": blocks * R * C, "sums": blocks * M * C, "c": M * Nn}
    return os_, ws


#: a layer through slide 45's 16 x 16 array: a batch of 256, 1024 in, 1024 out
FLR, FLM, FLK, FLN = 16, 256, 1024, 1024


def s_flow_count(ids):
    o, w = flow_counts(FLM, FLK, FLN, FLR, FLR)
    assert o["a"] == w["a"] == 16_777_216
    assert (o["b"], w["b"]) == (16_777_216, FLK * FLN)
    assert (o["sums"], w["sums"]) == (FLM * FLN, FLM * FLN * FLK // FLR) == (262_144, 16_777_216)
    assert o["b"] == w["sums"]      # B's re-reads become C's partial sums, one for one
    rows = [["", "Output-stationary", "Weight-stationary"],
            ["Stays in a PE", "a sum c_{ij}", "a weight b_{kj}"],
            ["Read A", "MKN / C", "MKN / C"],
            ["Read B", "MKN / R", "**KN**: once"],
            ["Sums out of the array", "MN, finished", "**MN·K/R**, partial, wide"],
            ["Write C", "MN", "MN"],
            ["Beside the array", "R·C shadows", "R·C next weights, **M × C** wide sums"],
            ["Hidden while", "K ≥ R·C / L (drain)", "M ≳ R (weight load)"]]
    f = "{:,}".format
    return [title_ph(ids, "Output- or Weight-Stationary?"),
            table(ids, L, 1.65, [2.2, 2.4, 3.1], lo.ctr(rows), rowh=0.38, sz=14),
            card(ids, 8.75, 1.65, 3.8, 3.04, [
                para(f"{FLR} × {FLR} array, one level", sz=13, color=VIOLET, b=True,
                     spcAft=2),
                para(f"a batch M = {FLM},  K = N = {FLK}", sz=13, color=VIOLET, b=True,
                     spcAft=4),
                para(f"A: {f(o['a'])} either way", sz=12, color=TEXT, spcAft=3),
                para(f"B: {f(o['b'])} → **{f(w['b'])}**", sz=12, color=TEXT, spcAft=3),
                para(f"sums out: {f(o['sums'])} → **{f(w['sums'])}**", sz=12, color=TEXT,
                     spcAft=3),
                para("B's re-reads become C's partial sums: the same count, moved from "
                     "memory to the accumulators", sz=12, color=TEXT)]),
            col(ids, L, W, [
                "Weight-stationary: each weight read **once** and used M times: the batch is "
                "the intensity",
                "Output-stationary: the sum stays, exact and wide, over any K; nothing need be "
                "reused"], y=4.8, h=0.75, sz=14),
            band(ids, "Keep what is reused or costly to move: weights over a batch (TPU), long "
                      "wide sums (Waveflow).", y=5.55, sz=15),
            foot(ids, "Same compute either way: MKN / (R·C) steps.  Not universal in ML: Eyeriss "
                      "is row-stationary, ShiDianNao output-stationary."),
            sldnum_ph(ids)]


def s_tile_practice(ids):
    return [title_ph(ids, "Tile Traffic"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.7, W, 0.9, [
                para("C = A·B with M = N = 256, K = 512, output-stationary in square tiles "
                     "T × T over all of K, on a 16 × 16 array (256 MACs a cycle).  Memory moves "
                     "8 values a cycle.", sz=15, color=TEXT)]),
            textbox(ids, L, 2.65, 7.6, 2.9, [
                part("(a)", "One level, T = 16: how many times is A read?  B?  How many values "
                            "move in all, and what is the intensity?", 15, spcBef=0),
                part("(b)", "Two levels, T = 64 in BRAM: the same", 15, spcBef=6),
                part("(c)", "Which T are compute-bound?  Estimate the time for T = 16 and "
                            "T = 64", 15, spcBef=6)]),
            homework(ids, "Tile traffic"),
            sldnum_ph(ids)]


def _traffic(T, M=256, N=256, K=512):
    a = M * K * (N // T)
    b = K * N * (M // T)
    c = M * N
    macs = M * N * K
    return a, b, c, macs, macs / (a + b + c)


def s_tile_solution(ids):
    a16, b16, c16, macs, i16 = _traffic(16)
    a64, b64, c64, _, i64 = _traffic(64)
    t16 = max(macs / 256, (a16 + b16 + c16) / 8)
    t64 = max(macs / 256, (a64 + b64 + c64) / 8)
    assert (a16, a64, macs) == (2097152, 524288, 33554432) and round(i64, 1) == 30.1
    assert round(i16, 1) == 7.9 and (t16, t64) == (532480, 139264)
    return [title_ph(ids, "Tile Traffic"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, 7.6, 3.9, [
                part("(a)", f"N/T = 16 times each: A {a16:,} values, B {b16:,}, C {c16:,}.  "
                            f"{macs:,} MACs ÷ {a16 + b16 + c16:,} ≈ **{i16:.1f}** a value: "
                            "R·C/(R + C) = 8, less C's writes", 15, spcBef=0),
                part("(b)", f"4 times each: {a64:,} + {b64:,} + {c64:,} = {a64 + b64 + c64:,}: "
                            f"**{i64:.1f}** a value", 15, spcBef=8),
                part("(c)", "The ridge is 256 / 8 = **32**.  T = 16 is 4× short; T = 64 only just "
                            "misses (C's writes); T = 128 is compute-bound.  "
                            f"T = 16: max({macs // 256:,}, {t16:,.0f}) = **{t16:,.0f}** cycles; "
                            f"T = 64: **{t64:,.0f}**", 15, spcBef=8)]),
            errcard(ids, 8.55, 1.75, 4.0, 1.9, "Common error", [
                "Counting A and B once.  Every column of tiles re-reads A, every row re-reads "
                "B: the tile size sets the traffic."], sz=13),
            sldnum_ph(ids)]


# ============================================================ section 7 ======
def s_engine_mem(ids):
    y = 1.85
    out = [title_ph(ids, "The Engine behind Memory")]
    out += [box(ids, L, y, 1.5, 0.7, "Sequencer", sub="the tile loop", fill=SLATETINT,
                line=SLATE, sz=13),
            box(ids, 2.9, y, 1.7, 0.7, "Feeder", sub="owns the read port", fill="DCEBFB",
                line=PH_LOAD, sz=13),
            box(ids, 5.3, y, 2.0, 0.7, "SystolicEngine", sub="sums a tile's panels",
                fill="FDE6D8", line=PH_COMP, sz=13),
            box(ids, 8.0, y, 1.6, 0.7, "Writer", sub="C(i, j), one burst", fill="D6F3EC",
                line=PH_STORE, sz=13),
            box(ids, 10.3, y, 1.9, 0.7, "MemWStream", sub="then EngineDone", fill=SLATETINT,
                line=SLATE, sz=13),
            shape(ids, 2.9, y + 1.3, 9.3, 0.5, fill="F3EEE4", line="8B7355",
                  paras=[para("memory: A, B, C block-major; every panel and tile one burst",
                              sz=12, align="ctr")])]
    for x1, x2 in ((2.25, 2.9), (4.6, 5.3), (7.3, 8.0), (9.6, 10.3)):
        out.append(arrow(ids, x1, y + 0.35, x2, y + 0.35, TEAL, lw=1.5))
    out += [arrow(ids, 3.75, y + 1.3, 3.75, y + 0.7, PH_LOAD, lw=1.5),
            arrow(ids, 11.25, y + 0.7, 11.25, y + 1.3, PH_STORE, lw=1.5),
            col(ids, L, 6.0, [
                "Unit 10's scatter, again: three tasks with memory behind them",
                ("-", "the feeder **loads** a tile's panels: A(i,0) B(0,j) A(i,1) B(1,j) …"),
                ("-", "the engine **computes**, double-buffered blocks"),
                ("-", "the writer **stores** C(i, j)")], y=3.85, h=1.7, sz=15, sub=13),
            col(ids, 6.9, 5.65, [
                "The feeder requests every panel **ahead**",
                ("-", "hls::burst_maxi: the requests queue in the adapter"),
                ("-", "one read loop, a word a cycle, no wait between panels")], y=3.85, h=1.7,
                sz=15, sub=13),
            band(ids, "While the engine sweeps tile t, the feeder reads tile t + 1 and the "
                      "writer writes tile t − 1.", y=5.6, h=0.55, sz=15),
            foot(ids, "docs/guide/dsp/systolic/systolic_engine_mem.md in Waveflow; the "
                      "architecture figure redrawn."),
            sldnum_ph(ids)]
    return out


def s_lcs_timeline(ids):
    return [title_ph(ids, "One Tile at a Time, or Overlapped"),
            lo.pic(ids, "lcs_timeline", L, 1.5, W, 3.95),
            band(ids, "Overlapped, the time is the busiest task's: the read port, ~380 cycles a "
                      "tile.", y=5.55, h=0.55, sz=16),
            foot(ids, "32×32×64, 8 tiles of 4 panels, 128-bit words.  Per-tile times from the "
                      "measured run (read 321 words, engine ~290); the overlapped chart is "
                      "schematic, its end the RTL's."),
            sldnum_ph(ids)]


def s_lcs_measured(ids):
    m = N["mem"]
    rows = [["32×32×64, 8 tiles", "Done at", "Input floor", "Share"],
            ["64-bit words", f"**{m['64']['done']:,}**", "~5,136", "88%"],
            ["128-bit words", f"**{m['128']['done']:,}**", "~2,570", "85%"]]
    readers = [["How the feeder reads (64-bit)", "Done at", "Port busy"],
               ["in-band MemRStream, a firing per command", "6,655", "80%"],
               ["one flat loop, computed address", "10,639", "49%: no burst"],
               ["A's panels, then B's", "7,984", "67%"],
               ["a burst loop per panel", "6,470", "82%"],
               ["**every panel requested ahead**", "**5,813**", "**88%**"]]
    return [title_ph(ids, "Measured: the Read Port Binds"),
            table(ids, L, 1.65, [2.6, 1.3, 1.5, 1.0], lo.ctr(rows), rowh=0.42, sz=14),
            textbox(ids, L, 3.15, 6.4, 2.3, [
                kit.bullet("A tile's 321 words (128-bit) take ~380 cycles; the engine's ~290 "
                           "fit inside", sz=14, spcBef=0),
                kit.bullet("The gaps: the adapter between bursts, the feeder's command a tile",
                           sz=14),
                kit.bullet("No reuse across tiles: each tile reads its own panels", sz=14)]),
            table(ids, 7.35, 1.65, [3.2, 0.95, 1.05], readers, rowh=0.42, sz=12),
            band(ids, "The engine is fast enough.  How the reads are issued decides the time.",
                 y=5.6, h=0.55, sz=15),
            foot(ids, MEASURED + "  C exact in memory on every run."),
            sldnum_ph(ids)]


def s_lcs_practice(ids):
    return [title_ph(ids, "A Tile Pipeline"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.7, W, 0.9, [
                para("A tiled product runs 10 tiles.  Each tile: **read 300** cycles (one read "
                     "port), **compute 200**, **write 50** (one write port).  The compute "
                     "needs a tile's operands complete; blocks are double-buffered.", sz=15,
                     color=TEXT)]),
            textbox(ids, L, 2.7, 7.6, 2.8, [
                part("(a)", "One task, one phase at a time: the total?", 15, spcBef=0),
                part("(b)", "Three tasks, overlapped: draw the timeline for the first three "
                            "tiles; the total?", 15, spcBef=6),
                part("(c)", "How busy is the read port in (b)?", 15, spcBef=6),
                part("(d)", "A faster array halves the compute.  What changes?", 15, spcBef=6)]),
            homework(ids, "Load-compute-store timeline"),
            sldnum_ph(ids)]


def s_lcs_solution(ids):
    rd, cp, wr, n = 300, 200, 50, 10
    seq = n * (rd + cp + wr)
    ovl = rd + cp + wr + (n - 1) * max(rd, cp, wr)
    assert (seq, ovl) == (5500, 3250)
    rows = []
    for name, a, d, col_ in (("read", 0, rd, PH_LOAD), ("compute", rd, cp, PH_COMP),
                             ("write", rd + cp, wr, PH_STORE)):
        rows.append((name, [(a + k * rd, a + k * rd + d, f"{k}", col_, WHITE) for k in range(3)]))
    return [title_ph(ids, "A Tile Pipeline"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, 6.0, 3.9, [
                part("(a)", f"10 × (300 + 200 + 50) = **{seq:,}**", 15, spcBef=0),
                part("(b)", f"The read paces it: 550 for the first tile, then 300 a tile: "
                            f"550 + 9 × 300 = **{ovl:,}**", 15, spcBef=8),
                part("(c)", f"3,000 / {ovl:,} ≈ **92%**", 15, spcBef=8),
                part("(d)", "Only the latency: 450 + 9 × 300 = 3,150.  The II is still the "
                            "read's 300", 15, spcBef=8)]),
            *sm.gantt(ids, rows, 1200, [0, 300, 600, 900, 1200], x=6.95, y=1.8, w=5.6,
                      lab_w=1.0, row_h=0.42, gap=0.12),
            errcard(ids, 6.95, 3.9, 5.6, 1.3, "Common error", [
                "Adding the stages for the II.  Overlapped, a tile leaves every max(read, "
                "compute, write): unit 10's rule, with tiles for jobs."], sz=13),
            sldnum_ph(ids)]


def s_feed_large(ids):
    s = N["search"]
    return [title_ph(ids, "Feeding a Large Array"),
            col(ids, L, 6.2, [
                "A 16 × 16 output-stationary array takes **R + C = 32** values a step",
                ("-", "at 128-bit words (4 values) it waits ~8 cycles a step"),
                "Three ways to feed it (Waveflow's emitter search)",
                ("-", "**wider words**: 512 bits, 16 values a word"),
                ("-", "**read once**: a Gram matrix AᴴA streams A to both sides"),
                ("-", "**long panels**: k = 256 in one panel, no restarts"),
                "And on-chip memory to hold them: 84 → 329 BRAM18K"], h=3.9, sz=16, sub=14),
            card(ids, 7.25, 1.8, 5.3, 2.2, [
                para("A 16 × 16 Gram matrix, then a scan", sz=14, color=TEXT, align="ctr",
                     spcAft=6),
                para(f"{s['built_128']} cycles → **{s['fed_512']}** cycles", sz=26, color=VIOLET,
                     b=True, align="ctr", spcAft=6),
                para("as built, 128-bit words  →  fed, 512-bit words", sz=12, color=MUTED,
                     align="ctr", spcAft=4),
                para("Now the array's own 576 tile steps set the pace", sz=13, color=TEXT,
                     align="ctr")]),
            card(ids, 7.25, 4.15, 5.3, 1.2, [
                para("Same array, same DSPs: 8× faster from how the data arrive.", sz=14,
                     color=TEXT, align="ctr")], fill=TEALTINT, anchor="ctr"),
            band(ids, "Bigger arrays need bigger tiles and wider memory, or they sit idle.",
                 y=5.55, sz=17),
            foot(ids, "Waveflow docs/guide/dsp/systolic/systolic_engine.md, \"Feeding a large "
                      "array\"; RTL, Vitis HLS / xsim 2025.1."),
            sldnum_ph(ids)]


def s_demo(ids):
    return [title_ph(ids, "Demo: The Engine against Its Bounds"),
            col(ids, L, 6.4, [
                "**docs › Demos › Systolic**, on Waveflow's examples/systolic",
                ("-", "run the engine's harness in pysim, a few seconds a workload"),
                ("-", "compute the three bounds for each product"),
                ("-", "compare: pysim, the bounds, and the RTL measured on the lab machine"),
                "Try it",
                ("-", "change m, k, n: when does the compute bound take over?"),
                ("-", "64- vs 128-bit words")], h=3.9, sz=17, sub=15),
            lo.code(ids, 7.35, 1.8, 5.2, """
pip install -e ".[dev]"        # in waveflow
cd hwdesign/demos/systolic
python systolic_bounds.py
""", sz=12),
            band(ids, "Predict the bound first; then run it.", y=5.55, sz=16),
            sldnum_ph(ids)]


def s_summary(ids):
    rows = [["Section", "The idea"],
            ["1. Cost", "mnk MACs on k(m+n) + mn values: intensity decides compute vs memory"],
            ["2. Broadcast", "an unrolled multiplier has fanout n; a delay line trades a cycle "
                             "for a fanout of 2"],
            ["3. Systolic arrays", "neighbour wires, skewed inputs: PE (i, j) sees k at step "
                                   "k + i + j; a tile in k + R + C − 2 steps"],
            ["4. Tiling", "tiles of R × C: a tile every max(read, K, drain, write), compute-bound "
                          "iff LW ≥ R + C; tiles of Tm × Tn in BRAM: intensity Tm·Tn/(Tm+Tn)"],
            ["5. TPU", "65,536 MACs, ridge 1,350: most workloads memory-bound; an H100 instead "
                       "has 528 small Tensor Cores, tiled in software"],
            ["6. Engine, measured", "tiles every max(k, RC/L, L) steps; compute, input, output "
                                    "bounds; local wires for control too"],
            ["7. Load, compute, store", "overlap them over tiles: the read port sets the pace"]]
    return [title_ph(ids, "Summary"),
            table(ids, L, 1.65, [2.9, 8.9], rows, rowh=0.45, sz=14),
            band(ids, "An array is only as fast as the data that reach it.", y=5.55, sz=17),
            sldnum_ph(ids)]


# --------------------------------------------------------------------- plan ---
PLAN = [
    ("old", 1, None), ("old", 2, s_objectives), ("new", s_outline(0)),
    ("new", s_matmul), ("new", s_storage), ("new", s_cost), ("new", s_intensity),
    ("new", s_cost_practice), ("new", s_cost_solution),
    ("new", s_outline(1)),
    ("new", s_row_mult), ("new", s_broadcast), ("new", s_fanout), ("new", s_delay_line),
    ("new", s_scale_practice), ("new", s_scale_solution),
    ("new", s_neighbors),
    ("new", s_outline(2)),
    ("new", s_pe), ("new", s_skew), ("new", s_os_a), ("new", s_os_b), ("new", s_os_c),
    ("new", s_tile_feed), ("new", s_tile_time),
    ("new", s_ws_a), ("new", s_ws_b), ("new", s_ws_c), ("new", s_tradeoff),
    ("new", s_sys_practice), ("new", s_sys_solution),
    ("new", s_outline(3)),
    ("new", s_one_level), ("new", s_one_level_count), ("new", s_pipe_seq),
    ("new", s_pipe_array), ("new", s_pipe_overlap), ("new", s_pipe_total), ("new", s_pipe_pace),
    ("new", s_two_level), ("new", s_two_level_count), ("new", s_traffic),
    ("new", s_tiles), ("new", s_loop_order), ("new", s_panel_count), ("new", s_flow_count),
    ("new", s_tile_practice), ("new", s_tile_solution),
    ("new", s_outline(4)),
    ("new", s_tpu_glance), ("new", s_tpu_mxu), ("new", s_tpu_roofline), ("new", s_tpu_gens),
    ("new", s_tpu_practice), ("new", s_tpu_solution), ("new", s_gpu_units),
    ("new", s_gpu_tiling),
    ("new", s_outline(5)),
    ("new", s_engine), ("new", s_tile_overlap), ("new", s_bounds), ("new", s_bounds_practice),
    ("new", s_bounds_solution), ("new", s_resources), ("new", s_timing16),
    ("new", s_outline(6)),
    ("new", s_engine_mem), ("new", s_lcs_timeline), ("new", s_lcs_measured),
    ("new", s_lcs_practice), ("new", s_lcs_solution), ("new", s_feed_large),
    ("new", s_demo), ("new", s_summary),
]
EXPECTED = {1: "Unit 10", 2: "Learning Objectives"}


def main():
    args = _parse_args()
    build = (args.work / "unpacked").resolve()
    slides = build / "ppt" / "slides"
    kit.BUILD, kit.SLIDES = build, slides
    lo.BUILD, lo.SLIDES, lo.FIGS = build, slides, FIGS.resolve()
    scripts = args.skill_scripts

    if build.exists():
        shutil.rmtree(build)
    if args.src is None:
        args.work.mkdir(parents=True, exist_ok=True)
        args.src = args.work / "template.pptx"
        args.src.write_bytes(subprocess.run(
            ["git", "show", f"{TEMPLATE_COMMIT}:{TEMPLATE_PATH}"], cwd=ROOT, check=True,
            capture_output=True).stdout)
    zipfile.ZipFile(args.src).extractall(build)

    order = kit.slide_order()
    titles = [kit.slide_title(n) for n in order]
    for pos, want in EXPECTED.items():
        if titles[pos - 1].strip() != want:
            raise SystemExit(f"template: expected {want!r} at position {pos}, "
                             f"found {titles[pos - 1]!r}")
    old = {k + 1: n for k, n in enumerate(order)}

    donor = old[2]
    assert (slides / "_rels" / f"{donor}.rels").read_text(encoding="utf-8").count(
        "<Relationship ") == 1
    final, jobs = [], []
    for item in PLAN:
        if item[0] == "old":
            _, pos, fn = item
            final.append(old[pos])
            if fn:
                jobs.append((old[pos], fn))
        else:
            made = kit.sh([sys.executable, "add_slide.py", str(build), donor], cwd=scripts)
            name = re.search(r"Created ppt/slides/(slide\d+\.xml)", made).group(1)
            final.append(name)
            jobs.append((name, item[1]))
    kit.set_order(final)
    print(f"{len(final)} slides: {len(jobs)} built, {len(order) - 2} template slides dropped")

    for name, fn in jobs:
        lo.write(name, fn(Ids()))
    kit.fix(old[1], "<a:t>Unit 10 </a:t>", f"<a:t>{UNIT} </a:t>")
    kit.fix(old[1], "<a:t>Task-Level Pipelining</a:t>", f"<a:t>{TITLE}</a:t>")

    print(kit.sh([sys.executable, "clean.py", str(build)], cwd=scripts).strip())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    kit.pack(args.out)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
