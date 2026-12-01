"""Generate unit 11's charts, and the numbers the slides quote.

    python make_figs.py                       # every chart; numbers.json from ../waveflow
    python make_figs.py --only bounds_bar
    python make_figs.py --waveflow PATH       # the Waveflow checkout to read the measurements from

Two kinds of output, next to this file:

  * numbers.json -- every Waveflow measurement the deck quotes, read from the Waveflow
    checkout's examples/systolic/*.json (Vitis HLS / Vivado 2025.1, xczu48dr, 4 ns) with the
    commit it was read at.  Without a checkout the committed numbers.json is used as it is.
  * the charts, drawn with matplotlib in the deck's palette (unit 8's make_figs.py):
      bounds_bar         the three bounds and the RTL, 8x8x32 at 64- and 128-bit words
      resources_scale    DSPs and LUTs against the array's size
      lcs_timeline       load, compute and store one tile at a time, then overlapped
      tpu_roofline       TPU v1's roofline with its six applications (Jouppi et al. 2017)
      tpu_generations    MXU array size and memory bandwidth across TPU generations
      tile_intensity     a tile's arithmetic intensity against its size, with ridge points

self_check() recomputes every derived number on the slides (the bounds, the input floor,
the TPU roofline) from these sources and stops if one disagrees.

The 3x3 step-by-step frames are systolic_steps.py's.  Needs matplotlib and numpy.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from matplotlib.patches import FancyBboxPatch         # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
NUMBERS = HERE / "numbers.json"

INK, MUTED, GRID = "#262626", "#6E6E6E", "#D9D9DE"
VIOLET, TINT = "#57068C", "#EEE6F3"
TEAL, TEAL_FILL = "#00857C", "#CFE9E5"
SLATE, SLATE_FILL = "#2F6FA8", "#EAF0F7"
AMBER, AMBER_FILL = "#B4530F", "#FCEEE3"
# unit 10's load / compute / store colours (tools/build_taskpipelining_slides.py PH_*)
PH_LOAD, PH_COMP, PH_STORE = "#257DE0", "#F47230", "#00B894"

STYLE = {
    "font.family": "sans-serif",
    "font.sans-serif": ["Calibri", "Carlito", "DejaVu Sans"],
    "font.size": 12,
    "axes.edgecolor": "#B9B9C4",
    "axes.linewidth": 0.8,
    "text.color": INK,
    "axes.labelcolor": INK,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.labelsize": 11,
    "ytick.labelsize": 11,
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
}
plt.rcParams.update(STYLE)
DPI = 250


# ======================================================== the TPU's numbers ===
#: TPU v1, Jouppi et al., "In-Datacenter Performance Analysis of a Tensor Processing Unit",
#: ISCA 2017, arXiv:1704.04760.  Every value is quoted in the paper; the page is the arXiv PDF's.
TPU_V1 = {
    "macs": 256 * 256,                # "It contains 256x256 MACs" (Sec. 2)
    "mhz": 700,                       # Table 2; "The TPU has a 700 MHz clock" (Sec. 9)
    "peak_tops": 92,                  # abstract; Table 2
    "ub_mib": 24,                     # "the 24 MiB on-chip Unified Buffer" (Sec. 2)
    "acc_mib": 4,                     # "4 MiB of 32-bit Accumulators ... 4096, 256-element" (Sec. 2)
    "weight_mem_gib": 8,              # "an off-chip 8 GiB DRAM called Weight Memory" (Sec. 2)
    "mem_gbs": 34,                    # Table 2, measured GB/s (DDR3)
    "ridge": 1350,                    # Fig. 5: "ridge point ... at 1350 operations per byte"
    "tdp_w": 75, "busy_w": 40,        # Table 2
    "nm": 28,                         # Table 2
    "shift_cycles": 256,              # "to hide the 256 cycles it takes to shift a tile in"
    "fifo_tiles": 4,                  # "The weight FIFO is four tiles deep"
    # Table 1 "TPU Ops / Weight Byte" and Table 3 row 9 "TeraOps/sec (92 Peak)"
    "apps": {"MLP0": (200, 12.3), "MLP1": (168, 9.7), "LSTM0": (64, 3.7),
             "LSTM1": (96, 2.8), "CNN0": (2888, 86.0), "CNN1": (1750, 14.1)},
    # Sec. 7: GDDR5 "would improve Weight Memory bandwidth by more than a factor of five,
    # shifting its roofline ridge point from 1350 to 250"; GM 2.6, WM 3.9 at 700 MHz.
    "tpu_prime": {"ridge": 250, "gm": 2.6, "wm": 3.9},
}

#: Later generations, per chip, from Google Cloud's TPU pages (docs.cloud.google.com/tpu/docs/
#: v3, v4, v5e, v5p, v6e, tpu7x, system-architecture-tpu-vm; read 2026-12-01).  TPU7x's MXUs per
#: TensorCore are from "How To Scale Your Model", ch. "How to Think About TPUs" (jax-ml.github.io).
#: (name, MXU side, MXUs a chip, peak bf16 TFLOP/s, HBM GB/s)
TPU_GENS = [
    ("v3", 128, 2 * 2, 123, 900),        # 2 TensorCores x 2 MXUs; "123 teraflops (bf16)", "900 GBps"
    ("v4", 128, 2 * 4, 275, 1200),       # 2 TC x 4 MXUs; 275 TFLOPS; 1200 GBps
    ("v5e", 128, 1 * 4, 197, 819),       # 1 TC x 4 MXUs; 197 TFLOPs; 819 GBps
    ("v5p", 128, 2 * 4, 459, 2765),      # 2 TC x 4 MXUs; 459 TFLOPs; 2765 GBps
    ("v6e", 256, 1 * 2, 918, 1638),      # 1 TC x 2 256x256 MXUs; 918 TFLOPs; 1638 GBps
    ("TPU7x", 256, 2 * 2, 2307, 7380),   # 2 TC x 2 MXUs; 2307 TFLOPs; 7380 GBps
]


def tpu_ridge(gen):
    """FLOPs per byte of HBM at which the chip turns compute-bound: peak / bandwidth."""
    _, _, _, tf, gbs = gen
    return tf * 1e12 / (gbs * 1e9)


# ===================================================== Waveflow's numbers ===
def _git_head(repo: Path) -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo, check=True,
                              capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def read_waveflow(wf: Path) -> dict:
    """The measurements the deck quotes, from examples/systolic in a Waveflow checkout."""
    ex = wf / "examples" / "systolic"
    load = lambda f: json.loads((ex / f).read_text(encoding="utf-8"))   # noqa: E731
    meas, res = load("measured.json"), load("resources.json")
    fed, scale, aoa = load("fed_impl.json"), load("engine_scale.json"), load("aoa_points.json")
    runs = meas["runs"]
    pts = res["points"]
    sweep = []
    for name in ("small", "r2", "c4", "centre", "r8", "c16", "big"):
        p = pts[name]
        sweep.append({"name": name, "R": p["params"]["R"], "C": p["params"]["C"],
                      "pes": p["params"]["R"] * p["params"]["C"], **p["resources"]})
    r16 = fed["r16c16_512"]
    ns = scale["engine"]["r16c16_ns"]
    return {
        "source": {"repo": "sdrangan/waveflow", "commit": _git_head(wf),
                   "files": "examples/systolic/{measured,resources,fed_impl,engine_scale,"
                            "aoa_points}.json",
                   "tool": "Vitis HLS / Vivado / xsim 2025.1, xczu48dr-ffvg1517-2-e, 4 ns"},
        "centre": {"Mmax": 8, "Kmax": 8, "Nmax": 32, "R": 4, "C": 8, "L": 4,
                   "m": 8, "k": 8, "n": 32},
        "engine": {w: {"interval": runs[f"eng{w}_steady"]["interval"][0],
                       "short": runs[f"eng{w}_short"]["interval"][0],
                       "res": runs[f"eng{w}_steady"]["resources"]} for w in ("64", "128")},
        "half64": runs["half64_steady"]["interval"][0],
        "mem": {w: {"done": runs[f"mem{w}_big"]["done"][0], "res": runs[f"mem{w}_big"]["resources"]}
                for w in ("64", "128")},
        "sweep": sweep,
        "r16_fed": {"csynth": r16["csynth"], "impl": {k: r16["impl"][k] for k in
                                                      ("lut", "ff", "dsp", "bram", "wns_ns")}},
        "r16_no_store": {"wns_ns": ns["impl"]["wns_ns"], "lut": ns["impl"]["lut"],
                         "ff": ns["impl"]["ff"]},
        "r16_all_wns": scale["engine"]["r16c16_all"]["impl"]["wns_ns"],
        # the emitter search: a 16x16 Gram matrix and a scan, back to back (docs: 5,160 as
        # built at 128-bit words, 612 fed with 512-bit words, GRAM read once, long panels)
        "search": {"built_128": "5,160", "fed_512": 612,
                   "fed_pysim": aoa["r16c16l16_fed"]["runs"]["aoa_pair"]["pysim_cycles"]},
    }


def numbers(wf: Path | None) -> dict:
    if wf and (wf / "examples" / "systolic" / "measured.json").exists():
        n = read_waveflow(wf)
        NUMBERS.write_text(json.dumps(n, indent=1) + "\n", encoding="utf-8")
        return n
    return json.loads(NUMBERS.read_text(encoding="utf-8"))


# ============================================================ the theory ===
def bounds(m, k, n, R, C, L, LW):
    """The three bounds on one product (docs/guide/dsp/systolic/systolic_theory.md), cycles."""
    T = (m // R) * (n // C)
    P = max(k, R * C // L, L)
    return {"compute": T * P, "input": k * (m + n) // LW, "output": m * n // LW}


def tile_input_words(Mmax, Kmax, Nmax, panels, LW):
    """One tile of SystolicEngineMem: its panels of A and B, plus the engine command."""
    return panels * Kmax * (Mmax + Nmax) // LW + 1


def self_check(N):
    c = N["centre"]
    b64 = bounds(c["m"], c["k"], c["n"], c["R"], c["C"], c["L"], 2)
    b128 = bounds(c["m"], c["k"], c["n"], c["R"], c["C"], c["L"], 4)
    assert b64 == {"compute": 64, "input": 160, "output": 128}, b64
    assert b128 == {"compute": 64, "input": 80, "output": 64}, b128
    assert N["engine"]["64"]["interval"] == 171 and N["engine"]["128"]["interval"] == 94
    # compute-bound when mn/(m+n) >= RC/LW: 6.4 at the centre, against 16 and 8
    assert abs(c["m"] * c["n"] / (c["m"] + c["n"]) - 6.4) < 1e-9
    # the wrapper: 32x32x64 = 8 tiles of 4 panels; its input floor and the share measured
    w64, w128 = tile_input_words(8, 8, 32, 4, 2), tile_input_words(8, 8, 32, 4, 4)
    assert (w64, w128) == (641, 321)
    assert (N["mem"]["64"]["done"], N["mem"]["128"]["done"]) == (5813, 3033)
    floor64, floor128 = 8 * (w64 + 1), 8 * w128   # docs: ~5,136 and ~2,570
    assert abs(floor64 - 5136) < 10 and abs(floor128 - 2570) < 10
    assert round(100 * 5136 / 5813) == 88 and round(100 * 2570 / 3033) == 85
    dsp = [p["dsp"] for p in N["sweep"]]
    assert dsp == [59, 91, 91, 154, 281, 281, 537], dsp
    r16 = N["r16_fed"]
    assert r16["csynth"]["dsp"] == 1044 and r16["csynth"]["est_clock_ns"] == 2.92
    assert r16["impl"]["wns_ns"] == -0.847 and round(1000 / (4 - r16["impl"]["wns_ns"])) == 206
    assert round(N["r16_no_store"]["wns_ns"], 2) == 0.10
    # TPU v1: 65,536 MACs x 700 MHz x 2 ops = 92 TOPS; ridge = MACs/s / bytes/s = 1350
    t = TPU_V1
    assert round(t["macs"] * t["mhz"] * 1e6 * 2 / 1e12) == 92
    assert abs(t["macs"] * t["mhz"] * 1e6 / (t["mem_gbs"] * 1e9) - t["ridge"]) < 5
    for app, (ops_b, tops) in t["apps"].items():       # every app under its roofline
        assert tops <= min(t["peak_tops"], 2 * ops_b * t["mem_gbs"] / 1000) + 1e-9, app
    assert abs(tpu_ridge(TPU_GENS[2]) - 240) < 2       # v5e: the Scaling Book's 240


# ================================================================ charts ===
def _clean(ax, keep=("left", "bottom")):
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(side in keep)


def bounds_bar(N):
    """The three bounds against the measured interval, at 64- and 128-bit words."""
    c = N["centre"]
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.6), sharey=True)
    for ax, (w, LW) in zip(axes, (("64", 2), ("128", 4))):
        b = bounds(c["m"], c["k"], c["n"], c["R"], c["C"], c["L"], LW)
        names = ["compute\nT·P", "input\nk(m+n)/LW", "output\nmn/LW", "measured\nRTL"]
        vals = [b["compute"], b["input"], b["output"], N["engine"][w]["interval"]]
        top = max(b.values())
        cols = [(TEAL if v == top else GRID) for v in vals[:3]] + [VIOLET]
        if w == "128":       # the core's own floor ties with the input here
            cols[0] = TEAL_FILL
        bars = ax.bar(range(4), vals, color=cols, width=0.62, zorder=3)
        for x, v in enumerate(vals):
            ax.text(x, v + 3, f"{v}", ha="center", va="bottom", fontsize=13, fontweight="bold",
                    color=VIOLET if x == 3 else INK)
        ax.set_xticks(range(4))
        ax.set_xticklabels(names, fontsize=11)
        ax.set_title(f"{w}-bit words: {LW} elements a word", loc="left", fontsize=12.5,
                     color=VIOLET, fontweight="bold")
        ax.yaxis.grid(True, color=GRID, lw=0.8, zorder=0)
        ax.tick_params(axis="both", length=0)
        _clean(ax, keep=("bottom",))
        del bars
    axes[0].set_ylabel("cycles per 8×8×32 product")
    axes[0].set_ylim(0, 200)
    fig.tight_layout()
    return fig


def resources_scale(N):
    """DSPs (and LUTs) against the number of processing elements."""
    sw = N["sweep"]
    seen = {}
    for p in sw:                    # one point per size: r2 and c4, r8 and c16 share a count
        seen.setdefault(p["pes"], p)
    pts = sorted(seen.values(), key=lambda p: p["pes"])
    r16 = N["r16_fed"]["csynth"]
    xs = [p["pes"] for p in pts] + [256]
    dsp = [p["dsp"] for p in pts] + [r16["dsp"]]
    lut = [p["lut"] / 1000 for p in pts] + [r16["lut"] / 1000]
    fig, ax = plt.subplots(figsize=(7.4, 4.0))
    ax.plot(xs, [4 * x for x in xs], color=GRID, lw=1.5, ls="--", zorder=1)
    ax.text(40, 4 * 40 * 0.62, "4 DSPs a PE", color=MUTED, fontsize=11)
    ax.plot(xs, dsp, "o-", color=VIOLET, lw=2, ms=7, zorder=3, label="DSP")
    ax.plot(xs, lut, "s-", color=TEAL, lw=2, ms=6, zorder=3, label="LUT (thousands)")
    labels = {8: "2×4", 16: "4×4", 32: "4×8", 64: "8×8", 128: "8×16", 256: "16×16 (fed)"}
    for x, d in zip(xs, dsp):
        ax.annotate(f"{labels[x]}: {d:,}", (x, d), textcoords="offset points", xytext=(-6, 9),
                    ha="right", fontsize=11, color=VIOLET)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xticks(xs)
    ax.set_xticklabels([str(x) for x in xs])
    ax.set_xlabel("processing elements R·C")
    ax.set_ylabel("csynth estimate")
    ax.legend(frameon=False, loc="lower right")
    ax.grid(True, which="major", color=GRID, lw=0.8)
    ax.tick_params(axis="both", length=0)
    _clean(ax)
    fig.tight_layout()
    return fig


def _bar(ax, x0, x1, y, text, fc, fg="white", h=0.62):
    ax.add_patch(FancyBboxPatch((x0, y - h / 2), x1 - x0, h,
                                boxstyle="round,pad=0,rounding_size=12", fc=fc, ec="white",
                                lw=1.0, zorder=3))
    if text and x1 - x0 > 200:
        ax.text((x0 + x1) / 2, y, text, ha="center", va="center", color=fg, fontsize=10,
                fontweight="bold", zorder=4)


def lcs_timeline(N):
    """SystolicEngineMem at 128-bit words, 32x32x64: 8 tiles, one at a time vs overlapped.

    Per tile (the example's timing page): the feeder reads 321 words; the engine sweeps the
    tile in ~290 cycles; the writer writes C, 64 words and the command.  Schematic: the
    overlapped run is drawn at the measured period, 3,033 / 8 ~ 380 cycles a tile."""
    rd, eng, wr = tile_input_words(8, 8, 32, 4, 4), 290, 65
    ntile = 8
    done = N["mem"]["128"]["done"]
    period = done / ntile
    fig, axes = plt.subplots(2, 1, figsize=(10.5, 4.6), sharex=True,
                             gridspec_kw={"height_ratios": [1, 3]})
    ax = axes[0]
    t = 0
    for k in range(ntile):
        _bar(ax, t, t + rd, 0, "read", PH_LOAD)
        _bar(ax, t + rd, t + rd + eng, 0, "comp.", PH_COMP)
        _bar(ax, t + rd + eng, t + rd + eng + wr, 0, "", PH_STORE)
        t += rd + eng + wr
    seq = t
    ax.set_yticks([0])
    ax.set_yticklabels(["one task"])
    ax.set_title(f"One tile at a time: 8 × ({rd} + {eng} + {wr}) = {seq:,} cycles",
                 loc="left", fontsize=12, color=VIOLET, fontweight="bold")
    ax = axes[1]
    lanes = {"feeder (read)": 2, "engine": 1, "writer": 0}
    first = 80               # the engine starts on a tile's first panel
    for k in range(ntile):
        s = k * period
        _bar(ax, s, s + rd, 2, f"tile {k}", PH_LOAD)
        _bar(ax, s + first, s + first + eng, 1, f"tile {k}", PH_COMP)
        _bar(ax, s + first + eng, s + first + eng + wr, 0, "", PH_STORE)
    ax.axvline(done, color=VIOLET, lw=1.6, ls="--", zorder=5)
    ax.text(done + 40, 2.05, f"done at {done:,}\n(measured, RTL)", color=VIOLET, fontsize=11,
            fontweight="bold", va="center")
    ax.set_yticks(list(lanes.values()))
    ax.set_yticklabels(list(lanes.keys()))
    ax.set_title(f"Three tasks, double-buffered: ~{round(period)} cycles a tile, set by the "
                 f"read port", loc="left", fontsize=12, color=VIOLET, fontweight="bold")
    for a in axes:
        a.set_xlim(0, seq + 60)
        a.tick_params(axis="both", length=0)
        a.xaxis.grid(True, color=GRID, lw=0.8, zorder=0)
        _clean(a, keep=())
    axes[0].set_ylim(-0.6, 0.6)
    axes[1].set_ylim(-0.6, 2.6)
    axes[1].set_xlabel("cycles (4 ns)")
    fig.tight_layout()
    return fig


def tpu_roofline(_N):
    t = TPU_V1
    fig, ax = plt.subplots(figsize=(7.6, 4.3))
    xs = [10, 10000]
    bw = t["mem_gbs"] / 1000                # TB/s; 2 ops a MAC, intensity in MACs per byte
    import numpy as np
    x = np.logspace(1, 4, 200)
    ax.plot(x, np.minimum(t["peak_tops"], 2 * x * bw), color=VIOLET, lw=2.4, zorder=3)
    ax.axvline(t["ridge"], color=GRID, lw=1.2, ls="--")
    ax.text(t["ridge"] * 1.07, 3.0, f"ridge\n{t['ridge']:,}", color=MUTED, fontsize=11)
    ax.text(14, 1.25, f"memory: 34 GB/s", color=VIOLET, fontsize=11, rotation=31)
    ax.text(2600, 100, "peak 92 TOPS", color=VIOLET, fontsize=11, ha="center")
    col = {"MLP": SLATE, "LSTM": AMBER, "CNN": TEAL}
    off = {"MLP0": (6, 4), "MLP1": (-34, -14), "LSTM0": (6, -2), "LSTM1": (6, 3),
           "CNN0": (-42, -16), "CNN1": (6, -4)}
    for app, (ib, tops) in t["apps"].items():
        c = col[app.rstrip("01")]
        ax.plot(ib, tops, "o", ms=9, color=c, zorder=4)
        ax.annotate(app, (ib, tops), textcoords="offset points", xytext=off[app], fontsize=11,
                    color=c, fontweight="bold")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(*xs)
    ax.set_ylim(1, 200)
    ax.set_xlabel("operational intensity: MACs per byte of weights read")
    ax.set_ylabel("TeraOps/s")
    ax.grid(True, which="major", color=GRID, lw=0.8)
    ax.tick_params(axis="both", length=0)
    _clean(ax)
    fig.tight_layout()
    return fig


def tpu_generations(_N):
    names = ["v1"] + [g[0] for g in TPU_GENS]
    macs = [TPU_V1["macs"]] + [g[1] ** 2 * g[2] for g in TPU_GENS]
    ridge = [2 * TPU_V1["macs"] * TPU_V1["mhz"] * 1e6 / (TPU_V1["mem_gbs"] * 1e9)] + \
        [tpu_ridge(g) for g in TPU_GENS]
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    x = range(len(names))
    ax.bar(x, ridge, color=[AMBER] + [VIOLET] * len(TPU_GENS), width=0.6, zorder=3)
    for k, r in enumerate(ridge):
        ax.text(k, r * 1.08, f"{r:,.0f}", ha="center", fontsize=11, fontweight="bold")
    ax.set_yscale("log")
    ax.set_ylim(50, 8000)
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{n}\n{m // 1024}K MACs" for n, m in zip(names, macs)], fontsize=10.5)
    ax.text(0, 5200, "int8", ha="center", fontsize=10, color=AMBER)
    ax.text(3.5, 5200, "bf16, per chip (Google Cloud TPU pages)", ha="center", fontsize=10, color=VIOLET)
    ax.set_ylabel("ops per byte to be compute-bound")
    ax.yaxis.grid(True, color=GRID, lw=0.8, zorder=0)
    ax.tick_params(axis="both", length=0)
    _clean(ax, keep=("bottom",))
    fig.tight_layout()
    return fig


def tile_intensity(N):
    """MACs per value read for a Tm x Tn output tile, against square tile size, with lines
    for what an array needs: R·C values... per word."""
    import numpy as np
    t = np.array([4, 8, 16, 32, 64, 128, 256, 512])
    inten = t * t / (2 * t)
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    ax.plot(t, inten, "o-", color=VIOLET, lw=2, ms=6, zorder=3)
    lines = [(16, "4×8 array, 2 values a word: R·C/LW = 16", TEAL),
             (8, "4×8 array, 4 values a word: 8", SLATE),
             (64, "16×16 array, 4 values a word: 64", AMBER)]
    for y, lab, c in lines:
        ax.axhline(y, color=c, lw=1.3, ls="--")
        ax.text(4.2, y * 1.1, lab, color=c, fontsize=10.5)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xticks(t)
    ax.set_xticklabels([str(v) for v in t])
    ax.set_xlabel("square output tile T × T")
    ax.set_ylabel("MACs per value read: T/2")
    ax.grid(True, color=GRID, lw=0.8)
    ax.tick_params(axis="both", length=0)
    _clean(ax)
    fig.tight_layout()
    return fig


FIGURES = {f.__name__: f for f in (bounds_bar, resources_scale, lcs_timeline, tpu_roofline,
                                   tpu_generations, tile_intensity)}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--only", action="append")
    ap.add_argument("--waveflow", type=Path, default=ROOT.parent / "waveflow")
    a = ap.parse_args()
    N = numbers(a.waveflow)
    self_check(N)
    print(f"numbers: waveflow {N['source']['commit']}; self_check passed")
    for name, fn in FIGURES.items():
        if a.only and name not in a.only:
            continue
        fig = fn(N)
        fig.savefig(a.out / f"{name}.png", dpi=DPI)
        plt.close(fig)
        print(f"{name}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
