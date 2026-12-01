"""The systolic engine against its three bounds: pysim, the bounds, and the RTL.

    python systolic_bounds.py                     # every product, 64- and 128-bit words
    python systolic_bounds.py --word-bits 128
    python systolic_bounds.py --only 8x8x32       # one product
    python systolic_bounds.py --waveflow PATH     # a Waveflow checkout other than ../waveflow

For each product shape and word width this runs Waveflow's SystolicEngine at its centre
configuration (R x C = 4 x 8 PEs, L = 4 lanes; Mmax 8, Kmax 8, Nmax 32, Pmax 4) in its own
harness, in pysim only (no Vitis needed), and reads how many cycles a product takes back to
back.  Then it computes the three bounds of unit 11:

    compute  T * P          T = (m/R)(n/C) tiles, P = max(k, R*C/L, L) steps a tile
    input    k (m + n) / LW  A and B, LW values a word, a word a cycle
    output   m n / LW        C

and prints them next to the pysim interval and, where the Waveflow example measured it, the
RTL's (examples/systolic/measured.json: Vitis HLS / xsim 2025.1, xczu48dr, 4 ns).  It writes
results/bounds.json and results/bounds.png.

The interval: pysim's run length with 8 products, minus its run length with 4, over 4.  The
difference cancels the fill and drain of the run, leaving the steady cost of a product.

Needs Waveflow installed (pip install -e ".[dev]" in the Waveflow checkout) and matplotlib.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"

#: name -> (m, kp, n, panels): a product of m x (kp * panels) by (kp * panels) x n
PRODUCTS = {
    "8x8x32": (8, 8, 32, 1),       # the centre: the example's steady workload
    "8x1x32": (8, 1, 32, 1),       # a short inner dimension: the output binds
    "8x16x32": (8, 8, 32, 2),      # two panels: k = 16
    "8x32x32": (8, 8, 32, 4),      # four panels: k = 32
    "4x8x8": (4, 8, 8, 1),         # one tile: the array's own size
}
#: where the RTL was measured (examples/systolic/measured.json): product -> run name
RTL_RUNS = {"8x8x32": "steady", "8x1x32": "short"}
R, C, L = 4, 8, 4


def bounds(m, k, n, lw):
    T = (m // R) * (n // C)
    P = max(k, R * C // L, L)
    return {"compute": T * P, "input": k * (m + n) / lw, "output": m * n / lw}


def _pysim_cycles(wf: Path, m, kp, n, panels, word_bits, count, root: Path) -> float:
    """pysim's run length for *count* products back to back."""
    sys.path.insert(0, str(wf))
    from examples.systolic import engine_harness as EH
    from waveflow.build.build import BuildConfig, BuildDag
    from waveflow.build.system_dag import add_system_steps
    from waveflow.hw.harness import harness
    from waveflow.linalg.matmul import MatmulOp
    from waveflow.linalg.systolic_engine import SystolicEngine

    class DemoEngine(SystolicEngine):
        """The engine, with one more workload: *count* products of one shape."""

        def jobs(self, kind="test"):
            if kind == "demo":
                return [dict(op=MatmulOp.MUL, m=m, kp=kp, n=n, npanels=panels)
                        for _ in range(count)]
            return super().jobs(kind)

    eng = EH.engine(cls=DemoEngine, word_bits=word_bits)
    dag = BuildDag()
    add_system_steps(dag, harness(eng, workload="demo", n_cycles=200_000), work_dir=EH.WORK_DIR,
                     top=EH.TOP)
    res = dag.run(BuildConfig(root_dir=root, params={}), through="golden")
    bad = {k: r.message[:500] for k, r in res.items() if not r.success}
    if bad:
        raise SystemExit(f"pysim failed: {bad}")
    return json.loads((root / EH.WORK_DIR / EH.TOP / "pysim.json").read_text())["cycles"]


def interval(wf, shape, word_bits):
    m, kp, n, p = shape
    with tempfile.TemporaryDirectory() as tmp:
        t4 = _pysim_cycles(wf, m, kp, n, p, word_bits, 4, Path(tmp) / "c4")
        t8 = _pysim_cycles(wf, m, kp, n, p, word_bits, 8, Path(tmp) / "c8")
    return (t8 - t4) / 4


def rtl(wf, name, word_bits):
    run = RTL_RUNS.get(name)
    if not run:
        return None
    meas = json.loads((wf / "examples/systolic/measured.json").read_text())["runs"]
    r = meas.get(f"eng{word_bits}_{run}")
    return r["interval"][0] if r else None


def plot(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, wb in zip(axes, (64, 128)):
        rs = [r for r in rows if r["word_bits"] == wb]
        if not rs:
            continue
        x = range(len(rs))
        w = 0.16
        for k, (key, col) in enumerate((("compute", "#BFBFBF"), ("input", "#00857C"),
                                        ("output", "#2F6FA8"), ("pysim", "#57068C"),
                                        ("rtl", "#B4530F"))):
            vals = [r[key] or 0 for r in rs]
            ax.bar([i + (k - 2) * w for i in x], vals, w, color=col, label=key)
        ax.set_xticks(list(x))
        ax.set_xticklabels([r["product"] for r in rs])
        ax.set_title(f"{wb}-bit words", loc="left")
        ax.set_ylabel("cycles per product")
    axes[0].legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--waveflow", type=Path, default=HERE.parent.parent.parent / "waveflow")
    ap.add_argument("--word-bits", type=int, choices=(64, 128), action="append")
    ap.add_argument("--only", action="append", choices=sorted(PRODUCTS))
    a = ap.parse_args()
    wf = a.waveflow.resolve()
    if not (wf / "examples/systolic/measured.json").exists():
        raise SystemExit(f"no Waveflow checkout at {wf}: pass --waveflow")
    rows = []
    hdr = (f"{'product':>9} {'word':>5} {'compute':>8} {'input':>7} {'output':>7} "
           f"{'binds':>8} {'pysim':>7} {'RTL':>5}")
    print(hdr)
    for wb in a.word_bits or (64, 128):
        lw = wb // 32          # complex values of two 16-bit lanes: 2 a 64-bit word, 4 at 128
        for name in a.only or PRODUCTS:
            m, kp, n, p = PRODUCTS[name]
            b = bounds(m, kp * p, n, lw)
            binds = max(b, key=b.get)
            row = {"product": name, "word_bits": wb, **b, "binds": binds,
                   "pysim": interval(wf, PRODUCTS[name], wb), "rtl": rtl(wf, name, wb)}
            rows.append(row)
            print(f"{name:>9} {wb:>5} {b['compute']:>8.0f} {b['input']:>7.0f} "
                  f"{b['output']:>7.0f} {binds:>8} {row['pysim']:>7.0f} "
                  f"{row['rtl'] if row['rtl'] else '':>5}", flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / "bounds.json").write_text(json.dumps(rows, indent=1) + "\n")
    plot(rows, OUT / "bounds.png")
    print(f"wrote {OUT / 'bounds.json'} and bounds.png")


if __name__ == "__main__":
    main()
