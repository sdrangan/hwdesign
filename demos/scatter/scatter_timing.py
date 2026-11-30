"""Measure each job's phases from the XSI waveform, report each resource's utilization, and
draw the timeline.

The traced XSI run dumps every signal in the top scope (``vcd_dumper_<top>.v``): the ports and
the strobes of every FIFO between the tasks.  This module samples them once per clock, just
before each rising edge -- when a handshake is decided -- and turns the beats into one row per
job.  For ``scatter_seq``:

    cmd       the ScatterCmd's words accepted on s_cmd
    read      the first AR request, and the R beats: the first n are ind, the next n are x
    load      the kernel task's reads of rd_data: ind_buf, then x_buf
    compute   from the last x read to the write command: the scatter, buffer to buffer.  It
              touches no stream, so it is the gap between the two strobes either side of it
    store     the kernel's write command and its n outputs on wr_data
    write     the first AW request, the last W beat, and the last B response
    done      the MemComplete read by the kernel task
    resp      the ScatterResp on s_done

Cycles are 1-based from the end of reset: the same count the XSI bus models keep.

**Utilization** is measured on each isolated job, from its command's last word to its
response's last word.  A resource is busy:

    read port   first AR to last R beat, both reads and the latency between them
    compute     the scatter, as above
    write port  first AW to last B

and the **overlapped bound** is the busiest of the three: the period a pipeline that overlapped
load, compute and store across jobs could reach, by unit 9's rule (the largest sets the rate).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

#: The XSI clock: XsiSim drives a 10 ns period, rising edges at 5 ns + 10 ns * k.
PERIOD_PS = 10_000
FIRST_EDGE_PS = 5_000
RESET_CYCLES = 16          # XsiSim.reset() default


def _sample(tv: list[tuple[int, str]], times: np.ndarray) -> np.ndarray:
    """A signal's value at each of *times*, as integers (X/Z read as 0)."""
    t = np.array([a for a, _ in tv], dtype=np.int64)
    vals = []
    for _, s in tv:
        try:
            vals.append(int(s, 2))
        except ValueError:
            vals.append(0)
    idx = np.searchsorted(t, times, side="right") - 1
    return np.where(idx >= 0, np.asarray(vals, dtype=np.int64)[np.maximum(idx, 0)], 0)


def load_trace(vcd_path: Path, top: str, signals: list[str]) -> dict[str, np.ndarray]:
    """Each named top-scope signal, sampled once per cycle.  Index 0 is cycle 1."""
    from vcdvcd import VCDVCD

    full = {}
    v = VCDVCD(str(vcd_path), only_sigs=True)
    for s in signals:
        hits = [n for n in v.signals if n == f"{top}.{s}" or n.startswith(f"{top}.{s}[")]
        if not hits:
            near = sorted(n for n in v.signals if s.split("_")[0] in n)[:20]
            raise RuntimeError(f"no signal {top}.{s} in {vcd_path}; similar: {near}")
        full[s] = hits[0]
    v = VCDVCD(str(vcd_path), signals=list(full.values()), store_tvs=True)
    end = max(tv[-1][0] for tv in (v[n].tv for n in full.values()))
    first = FIRST_EDGE_PS + RESET_CYCLES * PERIOD_PS
    times = np.arange(first, end + PERIOD_PS, PERIOD_PS) - 1_000     # 1 ns before each edge
    return {s: _sample(v[n].tv, times) for s, n in full.items()}


#: The beats that are measured: name -> the signals that are all high on a beat: (valid, ready)
#: on a port, (a task's strobe, the FIFO's not-full or not-empty) inside the kernel.
BEATS_SEQ = {
    "cmd":   ("s_cmd_TVALID", "s_cmd_TREADY"),
    "mrcmd": ("scatter_compute_U0_rd_cmd_write", "rd_cmd_full_n"),
    "ar":    ("m_axi_gmem0_ARVALID", "m_axi_gmem0_ARREADY"),
    "r":     ("m_axi_gmem0_RVALID", "m_axi_gmem0_RREADY"),
    "rd":    ("scatter_compute_U0_rd_data_read", "rd_data_empty_n"),
    "mwcmd": ("scatter_compute_U0_wr_cmd_write", "wr_cmd_full_n"),
    "out":   ("scatter_compute_U0_wr_data_write", "wr_data_full_n"),
    "aw":    ("m_axi_gmem1_AWVALID", "m_axi_gmem1_AWREADY"),
    "w":     ("m_axi_gmem1_WVALID", "m_axi_gmem1_WREADY"),
    "b":     ("m_axi_gmem1_BVALID", "m_axi_gmem1_BREADY"),
    "done":  ("scatter_compute_U0_wr_done_read", "wr_done_empty_n"),
    "resp":  ("s_done_TVALID", "s_done_TREADY"),
}
EXTRA = ["m_axi_gmem0_ARLEN", "m_axi_gmem1_AWLEN"]


def beat_cycles(trace: dict[str, np.ndarray], beats: dict) -> dict[str, np.ndarray]:
    """The 1-based cycles on which each kind of beat happened."""
    out = {}
    for name, sigs in beats.items():
        hit = np.ones_like(trace[sigs[0]], dtype=bool)
        for s in sigs:
            hit &= trace[s] != 0
        out[name] = np.flatnonzero(hit) + 1
    return out


def _split(cycles: np.ndarray, sizes: list[int]) -> list[np.ndarray]:
    """Consecutive runs of *sizes* beats: one per job, in order."""
    out, k = [], 0
    for n in sizes:
        out.append(cycles[k:k + n])
        k += n
    return out


def _requests(cycles: np.ndarray, lens: np.ndarray, sizes: list[int]) -> list[np.ndarray]:
    """AR/AW requests per job: a request of ARLEN+1 beats belongs to the job its beats do."""
    out, k = [], 0
    beats = lens + 1
    for n in sizes:
        got, start = 0, k
        while got < n and k < len(cycles):
            got += int(beats[k])
            k += 1
        out.append(cycles[start:k])
    return out


def _first(x):
    return int(x[0]) if len(x) else None


def _last(x):
    return int(x[-1]) if len(x) else None


def job_table_seq(trace: dict[str, np.ndarray], jobs, n_max: int, cmd_words: int,
                  resp_words: int, mrcmd_words: int, mwcmd_words: int,
                  done_words: int) -> list[dict]:
    """One row per job of scatter_seq: the cycle of each event.  A job refused for its size has
    only its command and its response; one with a bad index reads, but writes nothing."""
    b = beat_cycles(trace, BEATS_SEQ)
    loaded = [j.n <= n_max for j in jobs]
    nread = [2 * j.n if ld else 0 for j, ld in zip(jobs, loaded)]
    nwrite = [j.n if j.ok else 0 for j in jobs]

    cmd = _split(b["cmd"], [cmd_words] * len(jobs))
    resp = _split(b["resp"], [resp_words] * len(jobs))
    mrcmd = _split(b["mrcmd"], [2 * mrcmd_words if ld else 0 for ld in loaded])
    mwcmd = _split(b["mwcmd"], [mwcmd_words if j.ok else 0 for j in jobs])
    done = _split(b["done"], [done_words if j.ok else 0 for j in jobs])
    r, rd = _split(b["r"], nread), _split(b["rd"], nread)
    w, out = _split(b["w"], nwrite), _split(b["out"], nwrite)
    ar = _requests(b["ar"], trace["m_axi_gmem0_ARLEN"][b["ar"] - 1], nread)
    aw = _requests(b["aw"], trace["m_axi_gmem1_AWLEN"][b["aw"] - 1], nwrite)
    bresp = _split(b["b"], [len(x) for x in aw])

    rows = []
    for k, j in enumerate(jobs):
        n = j.n if loaded[k] else 0
        ind, x = rd[k][:n], rd[k][n:]
        row = {
            "job_id": j.job_id, "n": j.n, "status": j.status().name,
            "cmd_first": _first(cmd[k]), "cmd_last": _last(cmd[k]),
            "mrcmd_first": _first(mrcmd[k]), "mrcmd_last": _last(mrcmd[k]),
            "rd_req": _first(ar[k]), "rd_bursts": len(ar[k]),
            "r_first": _first(r[k]), "r_last": _last(r[k]),
            "x_r_first": _first(r[k][n:]),
            "ind_first": _first(ind), "ind_last": _last(ind),
            "x_first": _first(x), "x_last": _last(x),
            "mwcmd_first": _first(mwcmd[k]), "mwcmd_last": _last(mwcmd[k]),
            "out_first": _first(out[k]), "out_last": _last(out[k]),
            "wr_req": _first(aw[k]), "wr_bursts": len(aw[k]),
            "w_first": _first(w[k]), "w_last": _last(w[k]), "wr_bresp": _last(bresp[k]),
            "done_first": _first(done[k]), "done_last": _last(done[k]),
            "resp_first": _first(resp[k]), "resp_last": _last(resp[k]),
        }
        c = row["cmd_last"]
        row["latency_L"] = row["r_first"] - row["rd_req"] if row["r_first"] else None
        row["latency_L2"] = (row["x_r_first"] - row["r_first"] - n
                             if row["x_r_first"] else None)   # the second read's extra wait
        row["cmd_to_resp"] = row["resp_last"] - c if row["resp_last"] else None
        rows.append(row)
    return rows


def phases(r: dict) -> dict[str, tuple[int, int] | None]:
    """The kernel task's phases of one job, as inclusive (start, end) cycles."""
    def span(a, b):
        return (a, b) if a is not None and b is not None and b >= a else None

    comp_end = r["mwcmd_first"] - 1 if r["mwcmd_first"] else None
    return {
        "load":    span(r["mrcmd_first"], r["x_last"]),
        "compute": span(r["x_last"] + 1 if r["x_last"] else None, comp_end),
        "store":   span(r["mwcmd_first"], r["done_last"]),
    }


def utilization(rows: list[dict]) -> list[dict]:
    """Per job that was stored: its span, each resource's busy cycles and share, and the
    overlapped bound."""
    out = []
    for r in rows:
        if r["status"] != "OK":
            continue
        span = r["resp_last"] - r["cmd_last"]
        p = phases(r)
        busy = {
            "read":    r["r_last"] - r["rd_req"] + 1,
            "compute": p["compute"][1] - p["compute"][0] + 1 if p["compute"] else 0,
            "write":   r["wr_bresp"] - r["wr_req"] + 1,
        }
        bound = max(busy.values())
        out.append({
            "job_id": r["job_id"], "n": r["n"], "span": span,
            "load": p["load"][1] - p["load"][0] + 1,
            "store": p["store"][1] - p["store"][0] + 1,
            **{f"{k}_busy": v for k, v in busy.items()},
            **{f"{k}_util": round(v / span, 3) for k, v in busy.items()},
            "bound": max(busy, key=busy.get), "bound_cycles": bound,
            "speedup_bound": round(span / bound, 2),
        })
    return out


def format_events(rows: list[dict]) -> str:
    """Each job's events, in cycles after its command's last word was accepted."""
    cols = [("AR", "rd_req"), ("first R (ind)", "r_first"), ("first R (x)", "x_r_first"),
            ("last x read", "x_last"), ("MWCmd", "mwcmd_first"), ("AW", "wr_req"),
            ("last output", "out_last"), ("last W", "w_last"), ("last B", "wr_bresp"),
            ("MemComplete", "done_last"), ("response", "resp_last")]
    lines = ["| job | n | status | cmd | " + " | ".join(h for h, _ in cols) + " |",
             "|" + "---|" * (len(cols) + 4)]
    for r in rows:
        c = r["cmd_last"]
        cells = ["-" if r[k] is None else f"+{r[k] - c}" for _, k in cols]
        lines.append(f"| {r['job_id']} | {r['n']} | {r['status']} | {c} | " + " | ".join(cells)
                     + " |")
    return "\n".join(lines)


def format_utilization(util: list[dict]) -> str:
    lines = ["| job | n | job (cycles) | load | compute | store | read port | compute | "
             "write port | busiest | overlapped bound | could be |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for u in util:
        lines.append(
            f"| {u['job_id']} | {u['n']} | {u['span']} | {u['load']} | {u['compute_busy']} | "
            f"{u['store']} | {u['read_util']:.0%} | {u['compute_util']:.0%} | "
            f"{u['write_util']:.0%} | {u['bound']} | {u['bound_cycles']} | "
            f"{u['speedup_bound']}x |")
    return "\n".join(lines)


def totals(rows: dict[str, list[dict]], out_dir: Path | None = None) -> str:
    """The back-to-back run's span against the isolated jobs' spans added up.  A job's span is
    from its command's last word to its response's last, so a command waiting in the s_cmd
    register slice is not counted as work."""
    def span(r):
        return r["resp_last"] - r["cmd_last"]

    b2b, iso = rows["back_to_back"], rows["isolated"]
    total = b2b[-1]["resp_last"] - b2b[0]["cmd_last"]
    summed = sum(span(r) for r in iso)
    res = {"back_to_back_total": total, "isolated_sum": summed,
           "isolated_spans": {r["job_id"]: span(r) for r in iso},
           "saved_by_overlap": summed - total}
    if out_dir is not None:
        (out_dir / "timing_totals.json").write_text(json.dumps(res, indent=2) + "\n",
                                                    encoding="utf-8")
    saved = summed - total
    verdict = (f"overlap saved {saved} cycles" if saved > 0 else
               "nothing overlapped: back to back is no faster than one job at a time")
    return (f"Back to back: {total} cycles from the first command to the last response.  "
            f"Isolated jobs added up: {summed} "
            f"({', '.join(str(v) for v in res['isolated_spans'].values())}): {verdict}.")


# ------------------------------------------------------------------- figure --
#: One colour per phase, in the fixed categorical order (validated: light mode, white surface;
#: every bar is also labelled, since two of the three fall under 3:1 against white).
PHASE_COLORS = {"load": "#257de0", "compute": "#f47230", "store": "#00b894"}
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
WAIT = "#d9d9d9"


def _bars(r: dict) -> list[tuple[str, int, int, str]]:
    """(row, start, end inclusive, phase or 'wait') for one job."""
    p = phases(r)
    out = []
    if r["r_last"]:
        out.append(("read port", r["rd_req"], r["r_last"], "load"))
    if p["load"]:
        if r["ind_first"] and r["ind_first"] > p["load"][0]:
            out.append(("kernel task", p["load"][0], r["ind_first"] - 1, "wait"))
        out.append(("kernel task", r["ind_first"], p["load"][1], "load"))
    if p["compute"]:
        out.append(("kernel task", *p["compute"], "compute"))
    if p["store"]:
        out.append(("kernel task", r["mwcmd_first"], r["out_last"], "store"))
        out.append(("kernel task", r["out_last"] + 1, r["done_last"], "wait"))
    if r["wr_bresp"]:
        out.append(("write port", r["wr_req"], r["wr_bresp"], "store"))
    return out


ROWS = ["read port", "kernel task", "write port"]


def _draw(ax, rows: list[dict], xlim: tuple[int, int], label_jobs: bool,
          label_phases: bool) -> None:
    y = {name: len(ROWS) - 1 - i for i, name in enumerate(ROWS)}
    for r in rows:
        for row, a, b, ph in _bars(r):
            if b < a:
                continue
            kw = ({"color": PHASE_COLORS[ph]} if ph != "wait" else
                  {"facecolor": "white", "edgecolor": WAIT, "hatch": "////"})
            ax.barh(y[row], b - a + 1, left=a, height=0.56, linewidth=0, **kw)
        if label_jobs:
            ax.text((r["cmd_last"] + r["resp_last"]) / 2, len(ROWS) - 0.35,
                    f"job {r['job_id']}, n = {r['n']}", ha="center", va="bottom",
                    fontsize=10, color=TEXT)
            ax.axvline(r["resp_last"], color=TEXT_2, linewidth=0.8, linestyle=(0, (2, 2)))
        if label_phases:
            p = phases(r)
            for ph, row in (("load", "read port"), ("compute", "kernel task"),
                            ("store", "write port")):
                a, b = (p[ph] if ph == "compute" else
                        ((r["rd_req"], r["r_last"]) if ph == "load" else
                         (r["wr_req"], r["wr_bresp"])))
                ax.text((a + b) / 2, y[row] - 0.4, f"{ph}: {b - a + 1}", ha="center",
                        va="top", fontsize=9.5, color=TEXT)
    ax.set_yticks(range(len(ROWS)))
    ax.set_yticklabels(ROWS[::-1], fontsize=10.5, color=TEXT)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(TEXT_2)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", colors=TEXT_2)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlim(*xlim)
    ax.set_ylim(-0.9, len(ROWS) - 0.1)
    ax.set_facecolor("white")


def draw_timeline(rows: list[dict], util: list[dict], png: Path, title: str,
                  njobs: int = 3) -> Path:
    """Top: the first *njobs* jobs, back to back.  Bottom: job 1 alone, each phase labelled
    with its cycles, and each resource's utilization."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 7.6), height_ratios=[1, 1])
    fig.patch.set_facecolor("white")
    shown = rows[:njobs]
    _draw(ax1, shown, (shown[0]["cmd_last"] - 20, shown[-1]["resp_last"] + 40),
          label_jobs=True, label_phases=False)
    ax1.set_title(title, loc="left", fontsize=13, color=TEXT)

    j1 = rows[0]
    u1 = next(u for u in util if u["job_id"] == j1["job_id"])
    _draw(ax2, [j1], (j1["cmd_last"] - 10, j1["resp_last"] + 20), label_jobs=False,
          label_phases=True)
    ax2.set_title(f"job {j1['job_id']} alone (n = {j1['n']}): {u1['span']} cycles.  "
                  f"Busy: read port {u1['read_util']:.0%}, compute {u1['compute_util']:.0%}, "
                  f"write port {u1['write_util']:.0%}", loc="left", fontsize=11.5, color=TEXT)
    ax2.set_xlabel("clock cycle (100 MHz), from the end of reset", fontsize=10, color=TEXT_2)
    handles = [Patch(color=PHASE_COLORS["load"], label="load: ind, then x"),
               Patch(color=PHASE_COLORS["compute"], label="compute: the scatter"),
               Patch(color=PHASE_COLORS["store"], label="store: y"),
               Patch(facecolor="white", edgecolor=WAIT, hatch="////",
                     label="kernel waiting on a mover")]
    fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=10, frameon=False,
               bbox_to_anchor=(0.5, 0.0))
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png, dpi=200, metadata={"Software": None, "Date": None})
    plt.close(fig)
    return png


def _nwords(cls, **kw) -> int:
    from scatter_schema import MEM_DW
    return len(cls(**kw).serialize(word_bw=MEM_DW))


def measure_seq(vcd_path: Path, top: str, jobs, n_max: int, cmd_words: int, resp_words: int,
                out_dir: Path, name: str, figure: bool) -> dict:
    """timing_<name>.json and .md into *out_dir*; with *figure*, timeline.png too."""
    from waveflow.hw.mem_stream import MemComplete, MRCmd, MWCmd

    trace = load_trace(vcd_path, top,
                       sorted({s for v in BEATS_SEQ.values() for s in v} | set(EXTRA)))
    rows = job_table_seq(trace, jobs, n_max, cmd_words, resp_words,
                         _nwords(MRCmd, addr=0, len=0), _nwords(MWCmd, addr=0, len=0),
                         _nwords(MemComplete, len=0))
    util = utilization(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"timing_{name}.json").write_text(
        json.dumps({"rows": rows, "utilization": util}, indent=2) + "\n", encoding="utf-8")
    table = (f"Events, cycles after each job's command ({name}):\n\n{format_events(rows)}\n\n"
             f"Phases and utilization ({name}):\n\n{format_utilization(util)}")
    (out_dir / f"timing_{name}.md").write_text(table + "\n", encoding="utf-8")
    png = None
    if figure:
        png = draw_timeline(rows, util, out_dir / "timeline.png",
                            f"{top}: one job at a time, one phase at a time (XSI)")
    return {"rows": rows, "util": util, "table": table, "png": png}


# ------------------------------------------------------------- scatter_pipe --
#: scatter_pipe's beats: the tasks' own stream strobes, and the two memory ports.  The compute
#: task touches no stream while it scatters, so it is timed by its descriptor: in from the load
#: task (sent once ind and x are full) and out to the store task (sent once y is).
BEATS_PIPE = {
    "cmd":   ("s_cmd_TVALID", "s_cmd_TREADY"),
    "ar":    ("m_axi_gmem0_ARVALID", "m_axi_gmem0_ARREADY"),
    "r":     ("m_axi_gmem0_RVALID", "m_axi_gmem0_RREADY"),
    "ld":    ("scatter_load_U0_rd_data_read", "rd_data_empty_n"),
    "c_in":  ("scatter_compute_U0_desc_lc_read", "desc_lc_empty_n"),
    "c_out": ("scatter_compute_U0_desc_cs_write", "desc_cs_full_n"),
    "st":    ("scatter_store_U0_wr_data_write", "wr_data_full_n"),
    "aw":    ("m_axi_gmem1_AWVALID", "m_axi_gmem1_AWREADY"),
    "w":     ("m_axi_gmem1_WVALID", "m_axi_gmem1_WREADY"),
    "b":     ("m_axi_gmem1_BVALID", "m_axi_gmem1_BREADY"),
    "resp":  ("s_done_TVALID", "s_done_TREADY"),
}


def job_table_pipe(trace: dict[str, np.ndarray], jobs, n_max: int, cmd_words: int,
                   resp_words: int, desc_words: int, mwcmd_words: int) -> list[dict]:
    """One row per job of scatter_pipe.  Every job, refused or not, passes every task: a job
    refused for its size carries n = 0 (its descriptor, no data); one with a bad index is
    loaded and scattered but stores no words."""
    b = beat_cycles(trace, BEATS_PIPE)
    nld = [j.n if j.n <= n_max else 0 for j in jobs]
    nst = [j.n if j.ok else 0 for j in jobs]

    cmd = _split(b["cmd"], [cmd_words] * len(jobs))
    resp = _split(b["resp"], [resp_words] * len(jobs))
    r = _split(b["r"], [2 * n for n in nld])
    ld = _split(b["ld"], [desc_words + 2 * n for n in nld])
    c_in = _split(b["c_in"], [desc_words] * len(jobs))
    c_out = _split(b["c_out"], [desc_words] * len(jobs))
    st = _split(b["st"], [mwcmd_words + desc_words + n for n in nst])
    ar = _requests(b["ar"], trace["m_axi_gmem0_ARLEN"][b["ar"] - 1], [2 * n for n in nld])
    aw = _requests(b["aw"], trace["m_axi_gmem1_AWLEN"][b["aw"] - 1], nst)
    bresp = _split(b["b"], [len(x) for x in aw])

    rows = []
    for k, j in enumerate(jobs):
        data = ld[k][desc_words:]
        row = {
            "job_id": j.job_id, "n": j.n, "status": j.status().name,
            "cmd_first": _first(cmd[k]), "cmd_last": _last(cmd[k]),
            "rd_req": _first(ar[k]), "r_first": _first(r[k]), "r_last": _last(r[k]),
            "ld_first": _first(data), "ld_last": _last(data),
            "cmp_first": _last(c_in[k]), "cmp_last": _first(c_out[k]),
            "st_first": _first(st[k]), "st_last": _last(st[k]),
            "wr_req": _first(aw[k]), "wr_bresp": _last(bresp[k]),
            "resp_first": _first(resp[k]), "resp_last": _last(resp[k]),
        }
        row["cmd_to_resp"] = row["resp_last"] - row["cmd_last"]
        rows.append(row)
    return rows


#: The pipeline's resources: label, start key, end key.
PIPE_STAGES = [
    ("read port", "rd_req", "r_last"),
    ("load", "ld_first", "ld_last"),
    ("compute", "cmp_first", "cmp_last"),
    ("store", "st_first", "st_last"),
    ("write port", "wr_req", "wr_bresp"),
]


def _span(r: dict, a: str, b: str) -> int | None:
    return r[b] - r[a] + 1 if r.get(a) is not None and r.get(b) is not None else None


def steady_state(rows: list[dict], n: int = 512) -> dict | None:
    """The period of the last run of equal, stored jobs of size *n*: the gaps between their
    responses, and each resource's busy time per job against it."""
    run: list[dict] = []
    for r in rows:
        run = run + [r] if (r["n"] == n and r["status"] == "OK") else []
    if len(run) < 3:
        return None
    gaps = [b["resp_last"] - a["resp_last"] for a, b in zip(run, run[1:])]
    busy = {lbl: int(np.median([_span(r, a, b) for r in run[1:]])) for lbl, a, b in PIPE_STAGES}
    return {"n": n, "jobs": [r["job_id"] for r in run], "periods": gaps,
            "period": int(np.median(gaps)), "busy": busy, "busiest": max(busy, key=busy.get)}


def format_pipe(rows: list[dict], ss: dict | None) -> str:
    cols = ["job", "n", "status", "cmd", "cmd->resp"] + [lbl for lbl, _, _ in PIPE_STAGES]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        spans = [_span(r, a, b) for _, a, b in PIPE_STAGES]
        lines.append(f"| {r['job_id']} | {r['n']} | {r['status']} | {r['cmd_last']} | "
                     f"{r['cmd_to_resp']} | " +
                     " | ".join("-" if s is None else str(s) for s in spans) + " |")
    text = ("Each job: cycles from its command to its response, and each resource's busy "
            "span.\n\n" + "\n".join(lines))
    if ss:
        text += (f"\n\nSteady state, jobs {ss['jobs']} (n = {ss['n']}): responses "
                 f"{ss['periods']} cycles apart, period {ss['period']}.  Busy per job: " +
                 ", ".join(f"{k} {v}" for k, v in ss["busy"].items()) +
                 f".  Busiest: {ss['busiest']}.")
    return text


#: One colour per job, in the fixed categorical order (validated: light mode, white surface;
#: every bar also carries its job number, since three of the four fall under 3:1 against white).
JOB_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600"]

#: The figure draws the read port from its first R beat, not its AR: the pipeline's control task
#: queues a job's reads early, and the request then waits behind the jobs ahead of it.
SEQ_LANES = [("read port", [("r_first", "r_last")]),
             ("kernel task", [("mrcmd_first", "done_last")]),
             ("write port", [("wr_req", "wr_bresp")])]
PIPE_LANES = [("read port", [("r_first", "r_last")])] + \
             [(lbl, [(a, b)]) for lbl, a, b in PIPE_STAGES[1:]]


def _draw_lanes(ax, rows: list[dict], lanes, t0: int, xmax: int) -> None:
    """A lane per resource, a colour per job, every bar labelled with its job, on cycles
    relative to *t0*."""
    nlane = len(lanes)
    for k, r in enumerate(rows):
        color = JOB_COLORS[k % len(JOB_COLORS)]
        for i, (_, spans) in enumerate(lanes):
            y = nlane - 1 - i
            for a, b in spans:
                if r.get(a) is None or r.get(b) is None:
                    continue
                left, width = r[a] - t0, r[b] - r[a] + 1
                ax.barh(y, width, left=left, height=0.6, color=color, linewidth=0)
                if width > xmax * 0.025:
                    ax.text(left + width / 2, y, f"job {r['job_id']}", ha="center",
                            va="center", fontsize=9, color="white", fontweight="bold")
    ax.set_yticks(range(nlane))
    ax.set_yticklabels([lbl for lbl, _ in lanes][::-1], fontsize=10.5, color=TEXT)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(TEXT_2)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", colors=TEXT_2)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlim(0, xmax)
    ax.set_facecolor("white")


def draw_compare(seq_rows: list[dict] | None, pipe_rows: list[dict], job_ids: list[int],
                 png: Path, ss: dict) -> Path:
    """The same jobs, back to back, through scatter_seq (top, if it has been measured) and
    scatter_pipe (bottom), on one time axis: each from the first job's first read beat to the
    last job's response.  Not from the first command: the pipeline takes commands early, so
    its first job's command is taken while earlier jobs still fill the pipeline."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def pick(rows):
        return [r for r in rows if r["job_id"] in job_ids]

    def window(rows):
        return rows[0]["r_first"], rows[-1]["resp_last"]

    pipe = pick(pipe_rows)
    seq = pick(seq_rows) if seq_rows else []
    spans = [window(x)[1] - window(x)[0] for x in (seq, pipe) if x]
    xmax = int(max(spans) * 1.03)
    panels = ([("scatter_seq", seq, SEQ_LANES)] if seq else []) + \
             [("scatter_pipe", pipe, PIPE_LANES)]
    heights = [len(lanes) for _, _, lanes in panels]
    fig, axes = plt.subplots(len(panels), 1, figsize=(13, 1.6 + 0.62 * sum(heights)),
                             height_ratios=heights, squeeze=False)
    fig.patch.set_facecolor("white")
    for ax, (name, rows, lanes) in zip(axes[:, 0], panels):
        t0, t1 = window(rows)
        _draw_lanes(ax, rows, lanes, t0, xmax)
        ax.axvline(t1 - t0, color=TEXT_2, linewidth=0.8, linestyle=(0, (2, 2)))
        ax.set_title(f"{name}: {len(rows)} jobs of n = {rows[0]['n']}, {t1 - t0:,} cycles from "
                     f"the first read to the last response", loc="left", fontsize=12, color=TEXT)
    axes[-1, 0].set_xlabel(
        f"clock cycle (100 MHz), from job {job_ids[0]}'s first read beat.   Pipelined: a job every "
        f"{ss['period']} cycles, set by the {ss['busiest']} ({ss['busy'][ss['busiest']]} busy "
        f"per job)", fontsize=10, color=TEXT_2)
    fig.tight_layout()
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png, dpi=200, metadata={"Software": None, "Date": None})
    plt.close(fig)
    return png


# ------------------------------------------------------------ ping-pong waveforms ---
#: One ping-pong pair as Vitis builds it (`<blk>_RAM_AUTO_1R1W`): the writer task's port and
#: release strobe, the reader's, and the pair's two flags.  `i_write` / `t_read` are the release
#: strobes (a push or pop when the flag allows it); `i_full_n` goes low once a block waits for the
#: reader, `t_empty_n` is high while one does.
PINGPONG = {
    "ind": ("scatter_load", "scatter_compute", "load", "compute"),
    "x":   ("scatter_load", "scatter_compute", "load", "compute"),
    "y":   ("scatter_compute", "scatter_store", "compute", "store"),
}


def _pp_signals(blk: str) -> dict[str, str]:
    w, r, _, _ = PINGPONG[blk]
    return {"w_rel": f"{w}_U0_{blk}_blk_write", "r_rel": f"{r}_U0_{blk}_blk_read",
            "full_n": f"{blk}_blk_i_full_n", "empty_n": f"{blk}_blk_t_empty_n"}


def _task_ports(task: str) -> list[str]:
    """Every block port a task drives: it is busy on a job while any of them is active.  A
    task's busy span covers all its blocks, not one: Vitis releases a task's blocks together, at
    the end of its job, not where each lock goes out of scope (the load releases ind_blk one
    cycle before x_blk, after filling both)."""
    out = []
    for b, (w, r, _, _) in PINGPONG.items():
        if w == task:
            out.append(f"{w}_U0_{b}_blk_we0")
        if r == task:
            out.append(f"{r}_U0_{b}_blk_ce0")
    return out


def _pp_all_signals() -> list[str]:
    tasks = {t for w, r, _, _ in PINGPONG.values() for t in (w, r)}
    return sorted({v for b in PINGPONG for v in _pp_signals(b).values()} |
                  {p for t in tasks for p in _task_ports(t)})


def pingpong_events(trace: dict[str, np.ndarray], blk: str, job_ids: list[int]) -> dict:
    """Per job: the writer task's and reader task's busy span, and this pair's push and pop
    cycles.  A push is a release strobe while the flag allows it; every job pushes and pops once,
    an empty one (n = 0) included, so the k-th push is the k-th job's."""
    s = _pp_signals(blk)
    w_task, r_task, _, _ = PINGPONG[blk]

    def busy(task):
        on = np.zeros_like(trace[s["full_n"]], dtype=bool)
        for p in _task_ports(task):
            on |= trace[p] != 0
        return np.flatnonzero(on) + 1

    push = np.flatnonzero((trace[s["w_rel"]] != 0) & (trace[s["full_n"]] != 0)) + 1
    pop = np.flatnonzero((trace[s["r_rel"]] != 0) & (trace[s["empty_n"]] != 0)) + 1
    wb, rb = busy(w_task), busy(r_task)
    jobs = []
    for k, jid in enumerate(job_ids[:min(len(push), len(pop))]):
        lo_w, lo_r = (push[k - 1] if k else 0), (pop[k - 1] if k else 0)
        w = wb[(wb > lo_w) & (wb <= push[k])]
        r = rb[(rb > max(lo_r, push[k])) & (rb <= pop[k])]
        jobs.append({"job_id": jid, "push": int(push[k]), "pop": int(pop[k]),
                     "w": (int(w[0]), int(w[-1])) if len(w) else None,
                     "r": (int(r[0]), int(r[-1])) if len(r) else None})
    return {"jobs": jobs}


def _step(ax, y, vals, t0, t1, h=0.55, color=TEXT):
    """A one-bit waveform on row *y*, between cycles *t0* and *t1*."""
    v = vals[t0 - 1:t1] != 0
    x = np.arange(t0, t1 + 1)[: len(v)]
    ax.step(x - t0, y - h / 2 + h * v, where="post", color=color, linewidth=1.3)


def _bus(ax, y, segs, t0, t1, h=0.55, fill="#f4f4f4", fs=9):
    """A bus row: [(start, end, text)], drawn as labelled boxes."""
    from matplotlib.patches import Rectangle
    for a, b, txt in segs:
        a, b = max(a, t0), min(b, t1)
        if b <= a:
            continue
        ax.add_patch(Rectangle((a - t0, y - h / 2), b - a, h, facecolor=fill,
                               edgecolor="#9a9a9a", linewidth=0.7))
        if (b - a) > (t1 - t0) * 0.012:
            ax.text((a + b) / 2 - t0, y, txt, ha="center", va="center", fontsize=fs, color=TEXT)


#: A side that has finished with its block but has not yet released it, for longer than this
#: many cycles, is drawn as stalled.
STALL_MIN = 20
STALL = "#b4530f"


def draw_pingpong(trace: dict[str, np.ndarray], panels: list[str], job_ids: list[int],
                  window: tuple[int, int], png: Path, title: str = "",
                  detail: bool = True) -> Path:
    """The handshake of each ping-pong pair in *panels*, measured, over *window* (cycles).  Per
    pair, top to bottom: the writer's busy span per job, its release strobe, i_full_n, the
    block each side holds (iptr, tptr: the push and pop counts mod 2), the count of full blocks,
    t_empty_n, the reader's release strobe and its busy span.  Without *detail*, only the busy
    spans and the two flags.  A side that is done with its block but cannot release it yet is
    hatched: the writer waiting on i_full_n, or a reader held up by a later pair."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t0, t1 = window
    per = 9 if detail else 4
    fig, ax = plt.subplots(figsize=(13, 0.42 * per * len(panels) + 1.2))
    fig.patch.set_facecolor("white")
    labels, y = [], per * len(panels)
    for blk in panels:
        s = _pp_signals(blk)
        wname, rname, wph, rph = PINGPONG[blk]
        ev = pingpong_events(trace, blk, job_ids)["jobs"]
        pushes = [j["push"] for j in ev]
        pops = [j["pop"] for j in ev]

        def bars(row, key, phase):
            rel = "push" if key == "w" else "pop"
            for j in ev:
                if j[key] is None:
                    continue
                a, b = j[key]
                if b >= t0 and a <= t1:
                    a2, b2 = max(a, t0), min(b, t1)
                    ax.barh(row, b2 - a2 + 1, left=a2 - t0, height=0.62,
                            color=PHASE_COLORS[phase], linewidth=0)
                    if (b2 - a2) > (t1 - t0) * 0.03:
                        ax.text((a2 + b2) / 2 - t0, row, f"job {j['job_id']}", ha="center",
                                va="center", fontsize=9, color="white", fontweight="bold")
                held = (b + 1, j[rel])
                if key == "w":
                    # the writer stalls only while i_full_n holds its release back
                    low = np.flatnonzero(trace[s["full_n"]][held[0] - 1:held[1] - 1] == 0)
                    held = (held[0] + int(low[0]), held[1]) if len(low) else (0, 0)
                if held[1] - held[0] > STALL_MIN and held[1] >= t0 and held[0] <= t1:
                    a2, b2 = max(held[0], t0), min(held[1], t1)
                    ax.barh(row, b2 - a2, left=a2 - t0, height=0.62, facecolor="white",
                            edgecolor=STALL, hatch="////", linewidth=0.8)
                    if (b2 - a2) > (t1 - t0) * 0.06:
                        ax.text((a2 + b2) / 2 - t0, row, "stalled", ha="center", va="center",
                                fontsize=9, color=STALL, fontweight="bold",
                                bbox=dict(facecolor="white", edgecolor="none", pad=1))

        def pulses(row, cycles, color):
            for c in cycles:
                if t0 <= c <= t1:
                    ax.plot([c - t0, c - t0], [row - 0.3, row + 0.3], color=color, linewidth=1.6)
                    ax.plot([c - t0], [row + 0.3], marker="v", color=color, markersize=4)

        def ptr_segs(events):
            edges = [t0] + [e for e in events] + [t1 + 1]
            return [(edges[k], edges[k + 1], str(k % 2)) for k in range(len(edges) - 1)]

        before_push = sum(1 for p in pushes if p < t0)
        before_pop = sum(1 for p in pops if p < t0)
        ip = [(a, b, str((int(t) + before_push) % 2)) for a, b, t in
              ptr_segs([p for p in pushes if t0 <= p <= t1])]
        tp = [(a, b, str((int(t) + before_pop) % 2)) for a, b, t in
              ptr_segs([p for p in pops if t0 <= p <= t1])]
        # count of full blocks: pushes so far minus pops so far, changing on each event
        evs = sorted([(p, +1) for p in pushes] + [(p, -1) for p in pops])
        cnt, cur, segs, last = 0, None, [], t0
        for c, dlt in evs:
            if c < t0:
                cnt += dlt
                continue
            if c > t1:
                break
            segs.append((last, c, str(cnt)))
            cnt += dlt
            last = c
        segs.append((last, t1 + 1, str(cnt)))

        tag = f"{blk}_blk"
        rows = [(f"{wph} task", lambda r: bars(r, "w", wph)),
                (f"{tag} i_write", lambda r: pulses(r, pushes, TEXT)),
                (f"{tag} i_full_n", lambda r: _step(ax, r, trace[s["full_n"]], t0, t1)),
                (f"{tag} iptr", lambda r: _bus(ax, r, ip, t0, t1)),
                (f"{tag} tptr", lambda r: _bus(ax, r, tp, t0, t1)),
                (f"{tag} count", lambda r: _bus(ax, r, segs, t0, t1, fill="#ffffff")),
                (f"{tag} t_empty_n", lambda r: _step(ax, r, trace[s["empty_n"]], t0, t1)),
                (f"{tag} t_read", lambda r: pulses(r, pops, TEXT)),
                (f"{rph} task", lambda r: bars(r, "r", rph))]
        if not detail:
            rows = [rows[0], rows[2], rows[6], rows[8]]
        if blk != panels[0] and PINGPONG[panels[panels.index(blk) - 1]][1] == wname:
            rows = rows[1:]         # the writer is the pair above's reader: drawn already
        for name, fn in rows:
            y -= 1
            fn(y)
            labels.append((y, name, blk))
    fig.set_size_inches(13, 0.45 * len(labels) + 1.1)
    ax.set_yticks([p for p, _, _ in labels])
    ax.set_yticklabels([n for _, n, _ in labels], fontsize=10, color=TEXT)
    ax.set_ylim(min(p for p, _, _ in labels) - 0.7, max(p for p, _, _ in labels) + 0.7)
    ax.set_xlim(0, t1 - t0)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(TEXT_2)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", colors=TEXT_2)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlabel(f"clock cycle (100 MHz), from cycle {t0:,} of the back-to-back run",
                  fontsize=10, color=TEXT_2)
    if title:
        ax.set_title(title, loc="left", fontsize=12, color=TEXT)
    fig.tight_layout()
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png, dpi=200, metadata={"Software": None, "Date": None})
    plt.close(fig)
    return png


def pingpong_figures(vcd_path: Path, top: str, job_ids: list[int], out_dir: Path) -> dict:
    """The two ping-pong figures the unit 10 slides show, from the back-to-back run, and the
    events they are drawn from (pingpong.json):

    pingpong_steady.png   ind_blk over three of the 512-element jobs at the end: the load fills
                          one block while the compute reads the other
    pingpong_stall.png    x_blk and y_blk over jobs 2-4: job 2's long store holds the compute's
                          y release, the compute holds its x block, and the load waits on x's
                          i_full_n -- a stall travelling backwards through two pairs
    """
    trace = load_trace(vcd_path, top, _pp_all_signals())
    ev = {b: pingpong_events(trace, b, job_ids)["jobs"] for b in PINGPONG}
    by = {b: {j["job_id"]: j for j in ev[b]} for b in ev}
    last = job_ids[-3:]
    ind = by["ind"]
    steady = (ind[last[0]]["w"][0] - 60, ind[last[-1]]["pop"] + 60)
    x, yb = by["x"], by["y"]
    stall = (x[2]["push"] - 120, yb[3]["pop"] + 120)
    draw_pingpong(trace, ["ind"], job_ids, steady, out_dir / "pingpong_steady.png")
    draw_pingpong(trace, ["x", "y"], job_ids, stall, out_dir / "pingpong_stall.png",
                  detail=False)
    data = {"events": ev, "steady_window": steady, "stall_window": stall}
    (out_dir / "pingpong.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


# ------------------------------------------------------------ scatter_stream --
#: scatter_stream's beats: its two ports, and the compute task's job FIFOs either side of it.
BEATS_STREAM = {
    "in":    ("s_in_TVALID", "s_in_TREADY"),
    "c_in":  ("scatter_compute_U0_job_lc_read", "job_lc_empty_n"),
    "c_out": ("scatter_compute_U0_job_cs_write", "job_cs_full_n"),
    "out":   ("s_out_TVALID", "s_out_TREADY"),
}

#: Its stages: label, start key, end key.  The load is the job's words on s_in, the store its
#: words on s_out; each is one word a cycle when nothing waits.
STREAM_STAGES = [("load", "in_first", "in_last"), ("compute", "cmp_first", "cmp_last"),
                 ("store", "out_first", "out_last")]


def job_table_stream(trace: dict[str, np.ndarray], jobs, n_max: int, job_words: int) -> list[dict]:
    """One row per job of scatter_stream.  Every job's words cross s_in, a refused one's too
    (the load drops them); every job's header crosses s_out, followed by y for a good job."""
    b = beat_cycles(trace, BEATS_STREAM)
    nst = [j.n if j.ok else 0 for j in jobs]
    inb = _split(b["in"], [job_words + 2 * j.n for j in jobs])
    outb = _split(b["out"], [job_words + n for n in nst])
    c_in = _split(b["c_in"], [job_words] * len(jobs))
    c_out = _split(b["c_out"], [job_words] * len(jobs))
    rows = []
    for k, j in enumerate(jobs):
        row = {"job_id": j.job_id, "n": j.n, "status": j.status().name,
               "in_first": _first(inb[k]), "in_last": _last(inb[k]),
               "cmp_first": _last(c_in[k]), "cmp_last": _first(c_out[k]),
               "out_first": _first(outb[k]), "out_last": _last(outb[k])}
        if row["out_last"] is not None and row["in_first"] is not None:
            row["latency"] = row["out_last"] - row["in_first"] + 1
        # totals() measures a job from cmd_last to resp_last: here, its first word in to its
        # last word out.
        row["cmd_last"], row["resp_last"] = row["in_first"], row["out_last"]
        rows.append(row)
    return rows


def steady_state_stream(rows: list[dict], n: int = 512) -> dict | None:
    """The II and latency of the last run of equal, stored jobs of size *n*: the gaps between
    their first input words, each stage's busy time per job, and their latency."""
    run: list[dict] = []
    for r in rows:
        run = run + [r] if (r["n"] == n and r["status"] == "OK") else []
    if len(run) < 3:
        return None
    gaps = [b["in_first"] - a["in_first"] for a, b in zip(run, run[1:])]
    busy = {lbl: int(np.median([_span(r, a, b) for r in run[1:]])) for lbl, a, b in STREAM_STAGES}
    return {"n": n, "jobs": [r["job_id"] for r in run], "periods": gaps,
            "period": int(np.median(gaps)), "busy": busy, "busiest": max(busy, key=busy.get),
            "latency": int(np.median([r["latency"] for r in run[1:]]))}


def format_stream(rows: list[dict], ss: dict | None) -> str:
    cols = ["job", "n", "status", "first in", "latency"] + [lbl for lbl, _, _ in STREAM_STAGES]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        spans = [_span(r, a, b) for _, a, b in STREAM_STAGES]
        lines.append(f"| {r['job_id']} | {r['n']} | {r['status']} | {r['in_first']} | "
                     f"{r.get('latency', '-')} | " +
                     " | ".join("-" if s is None else str(s) for s in spans) + " |")
    text = ("Each job: its first word in, its latency (first word in to last word out), and each "
            "stage's busy span.\n\n" + "\n".join(lines))
    if ss:
        text += (f"\n\nSteady state, jobs {ss['jobs']} (n = {ss['n']}): first words "
                 f"{ss['periods']} cycles apart, II {ss['period']}, latency {ss['latency']}.  "
                 "Busy per job: " + ", ".join(f"{k} {v}" for k, v in ss["busy"].items()) +
                 f".  Busiest: {ss['busiest']}.")
    return text


def measure_stream(vcd_path: Path, top: str, jobs, n_max: int, cmd_words: int, resp_words: int,
                   out_dir: Path, name: str, figure: bool) -> dict:
    """timing_<name>.json and .md into *out_dir*; with *figure*, the ping-pong figures too.
    (*cmd_words* and *resp_words* are the memory designs'; the stream's header is a ScatterJob.)"""
    from scatter_schema import ScatterJob, ScatterStatus

    job_words = _nwords(ScatterJob, job_id=0, status=ScatterStatus.OK, n=0)
    trace = load_trace(vcd_path, top, sorted({s for v in BEATS_STREAM.values() for s in v}))
    rows = job_table_stream(trace, jobs, n_max, job_words)
    ss = steady_state_stream(rows) if name == "back_to_back" else None
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"timing_{name}.json").write_text(
        json.dumps({"rows": rows, "steady_state": ss}, indent=2) + "\n", encoding="utf-8")
    table = f"scatter_stream ({name}):\n\n" + format_stream(rows, ss)
    (out_dir / f"timing_{name}.md").write_text(table + "\n", encoding="utf-8")
    png = None
    if figure and ss:
        pingpong_figures(vcd_path, top, [r["job_id"] for r in rows], out_dir)
        png = out_dir / "pingpong_steady.png"
    return {"rows": rows, "steady_state": ss, "table": table, "png": png}


def measure_pipe(vcd_path: Path, top: str, jobs, n_max: int, cmd_words: int, resp_words: int,
                 out_dir: Path, name: str, figure: bool) -> dict:
    """timing_<name>.json and .md into *out_dir*; with *figure*, compare.png too: the steady-state
    jobs through scatter_seq (from results/seq, if it has been built) and scatter_pipe."""
    from scatter_schema import ScatterDesc, ScatterStatus
    from waveflow.hw.mem_stream import MemWCmd

    trace = load_trace(vcd_path, top,
                       sorted({s for v in BEATS_PIPE.values() for s in v} | set(EXTRA)))
    rows = job_table_pipe(trace, jobs, n_max, cmd_words, resp_words,
                          _nwords(ScatterDesc, job_id=0, status=ScatterStatus.OK, n=0, y_addr=0),
                          _nwords(MemWCmd, addr=0, len=0, fwd_bursts=0))
    # A period means something only when the jobs follow each other with no gap.
    ss = steady_state(rows) if name == "back_to_back" else None
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"timing_{name}.json").write_text(
        json.dumps({"rows": rows, "steady_state": ss}, indent=2) + "\n", encoding="utf-8")
    table = f"scatter_pipe ({name}):\n\n" + format_pipe(rows, ss)
    (out_dir / f"timing_{name}.md").write_text(table + "\n", encoding="utf-8")
    png = None
    if figure and ss:
        seq_json = out_dir.parent / "seq" / f"timing_{name}.json"
        seq_rows = (json.loads(seq_json.read_text(encoding="utf-8"))["rows"]
                    if seq_json.exists() else None)
        # Skip the run's first job: its read waits behind the larger, different jobs ahead of
        # it.  Each job drawn then follows a job of its own size, as in steady state.
        png = draw_compare(seq_rows, rows, ss["jobs"][1:], out_dir / "compare.png", ss)
        pingpong_figures(vcd_path, top, [r["job_id"] for r in rows], out_dir)
    return {"rows": rows, "steady_state": ss, "table": table, "png": png}
