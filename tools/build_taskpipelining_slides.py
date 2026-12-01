"""Build unit 10's slide deck, taskpipelining.pptx, in the style of unit 9 -- sections 1 and 2.

WHAT THIS IS
------------
A builder, like tools/build_sharedmem_slides.py, whose drawing kit it uses
(tools/build_fifo_slides.py, tools/build_loopopt_slides.py).  It starts from unit 9's deck as
committed (TEMPLATE_COMMIT), keeps only its title slide, retitled, and builds the rest.  The
plan is plans/unit10_slides_outline.md: four sections, of which this builds section 1, the
sequential kernel, and section 2, load, compute and store as tasks on streams.

The running example is the scatter, y[ind[i]] = x[i], from demos/scatter.  Every cycle count is
measured there: scatter_seq under XSI (results/seq/timing_isolated.json and
timing_totals.json), scatter_pipe (results/pipe/timing_back_to_back.json) for section 1's close,
and scatter_stream (results/stream/) for all of section 2.  The code on the slides is the demo's,
with long lines wrapped.  The figures are the demo's own, copied into units/unit10_taskpipelining/figs/ when the demo has been built
(--no-refresh-figs keeps the committed copies).

Once the deck is edited in PowerPoint, re-running this script overwrites those edits: move them
into the script first, or stop using it.

USAGE
-----
From the repo root, with the deck closed in PowerPoint:

    python tools/build_taskpipelining_slides.py

Validate and render (PowerPoint draws what the class sees):

    python <skill>/scripts/office/validate.py units/unit10_taskpipelining/taskpipelining.pptx
    tools/render_slides.ps1 -Deck units/unit10_taskpipelining/taskpipelining.pptx -OutDir out
    tools/export_pdf.ps1 -Deck units/unit10_taskpipelining/taskpipelining.pptx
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
from build_fifo_slides import (AMBER, L, MUTED, SLATE, SLATETINT, TEAL, TEALTINT, TEXT, TINT,
                               VIOLET, W, WHITE, Ids, arrow, card, para, part, pill, shape,
                               sldnum_ph, table, textbox, title_ph)

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_COMMIT, TEMPLATE_PATH = "1f3e216", "units/unit09_sharedmem/sharedmem.pptx"
UNIT_DIR = ROOT / "units/unit10_taskpipelining"
DEMO = ROOT / "demos/scatter"
UNIT = "Unit 10"
TITLE = "Task-Level Pipelining"

col, band, errcard, gantt, label = lo.col, lo.band, lo.errcard, sm.gantt, kit.label


def _parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--src", type=Path, default=None,
                   help=f"the template deck; by default {TEMPLATE_COMMIT}:{TEMPLATE_PATH} from git")
    p.add_argument("--out", type=Path, default=UNIT_DIR / "taskpipelining.pptx")
    p.add_argument("--figs", type=Path, default=UNIT_DIR / "figs")
    p.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()) / "taskpipe_build")
    p.add_argument("--skill-scripts", type=Path, default=None)
    p.add_argument("--no-refresh-figs", action="store_true",
                   help="use the figures in --figs as they are, not the demo's latest")
    a = p.parse_args()
    a.skill_scripts = a.skill_scripts or kit._find_skill_scripts()
    return a


# ------------------------------------------------------------- the measurements ---
def _load_measurements():
    """The numbers every slide quotes, from demos/scatter's results."""
    res = DEMO / "results"
    iso = json.loads((res / "seq" / "timing_isolated.json").read_text(encoding="utf-8"))
    tot = json.loads((res / "seq" / "timing_totals.json").read_text(encoding="utf-8"))
    pipe = json.loads((res / "pipe" / "timing_back_to_back.json").read_text(encoding="utf-8"))
    stream = json.loads((res / "stream" / "timing_back_to_back.json").read_text(encoding="utf-8"))
    pp = json.loads((res / "stream" / "pingpong.json").read_text(encoding="utf-8"))["events"]
    row = next(r for r in iso["rows"] if r["n"] == 512 and r["status"] == "OK")
    c = row["cmd_last"]
    ev = {k: v - c for k, v in row.items()
          if isinstance(v, int) and k.endswith(("_first", "_last", "_req", "_bresp"))}
    util = {u["n"]: u for u in iso["utilization"]}
    return {"ev": ev, "util": util, "spans": {u["n"]: u["span"] for u in iso["utilization"]},
            "b2b": tot["back_to_back_total"], "iso_sum": tot["isolated_sum"],
            "njobs": len(tot["isolated_spans"]), "pipe": pipe["steady_state"],
            "stream": stream["steady_state"],
            "stream_rows": {r["job_id"]: r for r in stream["rows"]},
            "pp": _pingpong_numbers(pp),
            "bram": {d: json.loads((res / d / "synth.json").read_text(encoding="utf-8"))["bram"]
                     for d in ("seq", "pipe", "stream")},
            "synth": {d: json.loads((res / d / "synth.json").read_text(encoding="utf-8"))
                      for d in ("pipe", "stream")},
            "iso_lat": _isolated_latency(res)}


def _isolated_latency(res: Path) -> dict:
    """One job of n = 512 alone: first word in to last word out.  scatter_pipe: its first read
    beat to its last write response; scatter_stream: its first word on s_in to its last on s_out."""
    out = {}
    for d, a, b in (("pipe", "r_first", "wr_bresp"), ("stream", "in_first", "out_last")):
        rows = json.loads((res / d / "timing_isolated.json").read_text(encoding="utf-8"))["rows"]
        r = next(r for r in rows if r["n"] == 512 and r["status"] == "OK" and r["job_id"] > 5)
        out[d] = r[b] - r[a] + 1
    return out


def _pingpong_numbers(ev):
    """What the ping-pong slides quote, from scatter_stream's pingpong.json (the back-to-back
    run)."""
    by = {b: {j["job_id"]: j for j in ev[b]} for b in ev}
    ind, x, y = by["ind"], by["x"], by["y"]
    return {
        # steady state, job 8 on ind_blk: the load's job, the compute's, and the compute's wait
        "L": ind[8]["w"][1] - ind[8]["w"][0] + 1,
        "C": ind[8]["r"][1] - ind[8]["r"][0] + 1,
        "empty_wait": ind[8]["push"] - ind[7]["pop"],
        # the stall: job 2's store, the compute holding job 3's blocks, the load holding job 4's
        "store2": y[2]["r"][1] - y[2]["r"][0] + 1,
        "comp_held": x[3]["pop"] - x[3]["r"][1] - 1,
        "load_stall": x[4]["push"] - x[4]["w"][1] - 1,
        "ind_rel_gap": x[8]["push"] - ind[8]["push"],
    }


M = None          # set in main(): the measurements


def refresh_figs(figs: Path):
    """The demo's figures, copied in under the names the slides use."""
    figs.mkdir(parents=True, exist_ok=True)
    for src, name in ((DEMO / "results/seq/timeline.png", "scatter_seq_timeline.png"),
                      (DEMO / "results/pipe/compare.png", "scatter_compare.png"),
                      (DEMO / "results/stream/pingpong_steady.png", "pingpong_steady.png"),
                      (DEMO / "results/stream/pingpong_stall.png", "pingpong_stall.png")):
        if src.exists():
            shutil.copyfile(src, figs / name)
        elif not (figs / name).exists():
            raise SystemExit(f"missing {src}: build demos/scatter first (scatter_seq.py, "
                             "scatter_pipe.py, scatter_stream.py)")


#: The demo figures' phase colours, so a Gantt drawn here matches them: load, compute, store.
PH_LOAD, PH_COMP, PH_STORE = "257DE0", "F47230", "00B894"

MEASURED = ("Measured: demos/scatter, scatter_seq under XSI, 100 MHz; cycles from the "
            "command's last word.  The testbench memory answers in a cycle.")


def measured_note(ids, extra="", y=6.2):
    return label(ids, L, y, W, 0.32, MEASURED + extra, sz=11)


# --------------------------------------------------------------- outline ---
SECTIONS = ["The Sequential Kernel", "Load, Compute and Store as Tasks",
            "Memory in the Pipeline", "Deadlock"]


def s_outline(active):
    def build(ids):
        paras = []
        for k, name in enumerate(SECTIONS):
            on = k == active
            paras.append(para(f"**{name}**" if on else name, sz=24, spcBef=0 if k == 0 else 14,
                              color=VIOLET if on else "8C8C8C"))
        return [title_ph(ids, "Outline"), kit.textbox(ids, 1.2, 1.9, 10.5, 4.0, paras),
                sldnum_ph(ids)]
    return build


def s_objectives(ids):
    rows = [["Skill", "You will be able to"],
            ["Find where a kernel's time goes",
             "Split a job into load, compute and store, and measure how busy each resource is"],
            ["Build a task pipeline",
             "Give load, compute and store their own tasks, joined by ping-pong blocks"],
            ["Predict its latency and II",
             "Find the II from the busiest stage or port, and tell it apart from latency"],
            ["Put memory behind it",
             "Feed the tasks from memory with data movers, one descriptor per job"],
            ["Avoid deadlock",
             "Size the FIFOs and send every job through every task, so no token is lost"]]
    return [title_ph(ids, "Learning Objectives"),
            table(ids, 1.0, 1.75, [3.7, 7.6], rows, rowh=0.56, sz=14),
            label(ids, 1.0, 5.4, 11.0, 0.4,
                  "Unit 9's hls::task is used throughout, and its data movers from section 3.",
                  sz=12),
            sldnum_ph(ids)]


# ============================================================ section 1 ======
def s_where_left(ids):
    return [title_ph(ids, "Where Unit 9 Left Off"),
            lo.pic(ids, "u9/hist_timeline_simple", L, 1.6, 6.6, 4.4, align="l"),
            textbox(ids, 7.55, 1.75, 5.0, 3.0, [
                kit.bullet("`hist_simple`: one kernel task between the two data movers", sz=15,
                           spcBef=0),
                kit.bullet("**One job at a time**: read, bin, write, wait, respond", sz=15),
                kit.bullet("The read port sat idle while each job's counts were written", sz=15),
                kit.bullet("Overlapping the jobs would gain little: the store is only **32 "
                           "words**", sz=15)]),
            card(ids, 7.55, 4.5, 5.0, 1.3, [
                para("**This unit needs a kernel whose store is as big as its load**", sz=14,
                     color=TEXT, spcAft=3),
                para("Then load, compute and store each take a real share of the job.", sz=13,
                     color=TEXT)]),
            label(ids, L, 6.1, W, 0.32, "Unit 9's measured timeline: demos/histogram, "
                  "hist_simple under XSI.", sz=11),
            sldnum_ph(ids)]


# The n = 8 example drawn on the next slides: x[i] goes to y[IND8[i]].
IND8 = [3, 0, 6, 1, 7, 2, 5, 4]
X8 = "abcdefgh"


def _cells(ids, x0, y, names, w=0.5, h=0.42, fill=TINT, line=VIOLET, sz=13, color=TEXT):
    return [shape(ids, x0 + k * w, y, w, h, fill=fill, line=line, lw=1.0,
                  paras=[para(t, sz=sz, color=color, b=True, align="ctr")])
            for k, t in enumerate(names)]


def s_scatter_example(ids):
    x0, w = 7.4, 0.6
    ytop, ybot = 2.15, 4.35
    out = [title_ph(ids, "A New Running Example: Scatter"),
           col(ids, L, 6.1, [
               "**Scatter**: y[ind[i]] = x[i], for i = 0 … n−1",
               ("-", "Each input goes to the place its index names"),
               "Beside it, **gather**: y[i] = x[ind[i]]",
               ("-", "A gather **reads** at random; a scatter **writes** at random"),
               "Everywhere in hardware",
               ("-", "Channel interleavers, FFT bit reversal, matrix transpose, packet "
                     "reordering, sparse matrices, GPU scatter and gather"),
               "For now ind is a **permutation**: every y[j] is written exactly once"],
               h=4.0, sz=16, sub=14)]
    out += [label(ids, x0 - 0.75, ytop + 0.07, 0.7, 0.3, "x", sz=14, color=TEXT, b=True),
            label(ids, x0 - 0.75, ytop + 0.5, 0.7, 0.3, "ind", sz=12, color=MUTED),
            label(ids, x0 - 0.75, ybot + 0.07, 0.7, 0.3, "y", sz=14, color=TEXT, b=True)]
    out += _cells(ids, x0, ytop, list(X8), w=w)
    for i, k in enumerate(IND8):
        out.append(label(ids, x0 + i * w, ytop + 0.45, w, 0.3, str(k), sz=12, color=MUTED,
                         align="ctr"))
        out.append(arrow(ids, x0 + i * w + w / 2, ytop + 0.8, x0 + k * w + w / 2, ybot, TEAL,
                         lw=1.25))
    y = [""] * 8
    for i, k in enumerate(IND8):
        y[k] = X8[i]
    out += _cells(ids, x0, ybot, y, w=w, fill=TEALTINT, line=TEAL)
    out += [label(ids, x0 + j * w, ybot + 0.45, w, 0.3, str(j), sz=11, color=MUTED, align="ctr")
            for j in range(8)]
    out += [band(ids, "Cheap arithmetic, hard memory: every write lands somewhere unpredictable.",
                 y=5.55, h=0.6, sz=16),
            sldnum_ph(ids)]
    return out


def s_why_block(ids):
    # The step at which each y[j] is written, for the n = 8 example.
    step = [0] * 8
    for i, k in enumerate(IND8):
        step[k] = i
    x0, w, yc = 7.4, 0.6, 2.6
    out = [title_ph(ids, "Why Scatter Needs a Block"),
           col(ids, L, 6.1, [
               "x and ind arrive **in order**: they could stream",
               "y is written **at random**, so it must be held **on chip**",
               ("-", "Unit 9: share, or buffer, when the data is used out of order"),
               "The store cannot start until the **last** write",
               ("-", "Any y[j] might be the one written last"),
               "So a job has **three periods**: load, compute, store",
               ("-", "n is bounded by the block: n ≤ N_MAX = 1024 words, 4 KB of BRAM each")],
               h=4.0, sz=16, sub=14),
           label(ids, x0 - 0.1, yc - 0.45, 8 * w + 0.2, 0.3,
                 "When each y[j] is written, in the example", sz=12, color=MUTED, align="ctr")]
    out += _cells(ids, x0, yc, [f"y{j}" for j in range(8)], w=w, fill=TEALTINT, line=TEAL,
                  sz=12)
    for j in range(8):
        last = step[j] == 7
        out.append(label(ids, x0 + j * w, yc + 0.47, w, 0.3, f"step {step[j]}", sz=10,
                         color=AMBER if last else MUTED, b=last, align="ctr"))
    out += [card(ids, x0 - 0.1, 3.55, 8 * w + 0.2, 1.05, fill=kit.AMBERTINT, paras=[
                para("Storing y in order: y0 is ready at step 1, but y4 only at step **7**, "
                     "the last.", sz=13, color=TEXT, spcAft=3),
                para("Nothing after y4 can go out before the scatter ends.", sz=13,
                     color=TEXT)]),
            band(ids, "The block is why load–compute–store has a **load**: a stream cannot be "
                      "written backwards.", y=5.55, h=0.6, sz=16),
            sldnum_ph(ids)]
    return out


def s_scatter_format(ids):
    cmd = [["Command, 5 words", "Meaning"],
           ["`job_id`", "A number the host chooses; echoed in the response"],
           ["`ind_addr`", "Where the n indices are (a **word offset**)"],
           ["`x_addr`", "Where the n samples are"],
           ["`y_addr`", "Where to write the n outputs"],
           ["`n`", "How many elements"]]
    rsp = [["Response, 2 words", "Meaning"],
           ["`job_id`", "Which command this answers"],
           ["`status`", "OK (0); N_TOO_LARGE (1); BAD_INDEX (2)"]]
    return [title_ph(ids, "Scatter: Command and Response"),
            table(ids, L, 1.8, [2.0, 4.7], cmd, rowh=0.48, sz=14),
            table(ids, 7.75, 1.8, [1.9, 2.9], rsp, rowh=0.48, sz=14),
            textbox(ids, 7.75, 3.4, 4.8, 2.6, [
                kit.bullet("The same pattern as the histogram: a command in, buffers in memory, "
                           "a response out", sz=14, spcBef=0),
                kit.bullet("One element per 32-bit word; ind, x and y in separate arrays",
                           sz=14),
                kit.bullet("n > 1024: refused before any read", sz=14),
                kit.bullet("An index ≥ n: read, but **nothing stored**, and the job says so",
                           sz=14)]),
            label(ids, L, 6.1, W, 0.32, "demos/scatter/scatter_schema.py: ScatterCmd and "
                  "ScatterResp, generated into C++ headers as in unit 9.", sz=11),
            sldnum_ph(ids)]


def s_seq_kernel(ids):
    y, h, bw = 2.2, 1.6, 1.3
    xr, xk, xw, kw = 6.55, 8.6, 11.25, 1.9
    out = [title_ph(ids, "The Kernel: One Task"),
           col(ids, L, 5.5, [
               "**Unit 9's shape**: one kernel task between the two data movers",
               "The task runs the whole job, step by step",
               ("-", "Load ind, then x, into two buffers"),
               ("-", "Scatter into a third"),
               ("-", "Store y, wait for MemComplete, respond"),
               "Two read commands on **one read port**: ind, then x"],
               h=3.6, sz=16, sub=14)]
    for x, name in ((xr, "Read\nadaptor"), (xw, "Write\nadaptor")):
        out.append(shape(ids, x, y, bw, h, fill=SLATETINT, line=SLATE, lw=1.25,
                         prst="roundRect", adj=10000,
                         paras=[para(t, sz=13, color=TEXT, b=True, align="ctr")
                                for t in name.split("\n")]))
    out += [shape(ids, xk, y, kw, h, fill=TINT, line=VIOLET, lw=1.25, prst="roundRect",
                  adj=8000, anchor="t", inset=0.08,
                  paras=[para("scatter_compute", sz=12, color=VIOLET, b=True, align="ctr")])]
    for k, name in enumerate(("ind_buf", "x_buf", "y_buf")):
        out.append(shape(ids, xk + 0.2, y + 0.45 + k * 0.36, kw - 0.4, 0.3, fill=WHITE,
                         line=VIOLET, lw=0.75,
                         paras=[para(name, sz=11, color=TEXT, align="ctr")]))
    my = 4.45
    out += [arrow(ids, xr + bw, y + 0.55, xk, y + 0.55, TEAL, lw=1.75),
            label(ids, xr + bw - 0.05, y + 0.2, xk - xr - bw + 0.1, 0.3, "ind, x", sz=11,
                  color=TEAL, b=True, align="ctr"),
            arrow(ids, xk + kw, y + 0.55, xw, y + 0.55, TEAL, lw=1.75),
            label(ids, xk + kw - 0.05, y + 0.2, xw - xk - kw + 0.1, 0.3, "y", sz=11, color=TEAL,
                  b=True, align="ctr"),
            shape(ids, xr, my, xw + bw - xr, 0.5, fill=TEALTINT, line=TEAL, lw=1.25,
                  prst="roundRect", adj=20000,
                  paras=[para("Memory: ind and x in, y out", sz=13, color=TEXT, b=True,
                              align="ctr")]),
            arrow(ids, xr + bw / 2, my, xr + bw / 2, y + h, TEAL, lw=1.75),
            arrow(ids, xw + bw / 2, y + h, xw + bw / 2, my, TEAL, lw=1.75),
            band(ids, "Nothing new in Vitis: unit 9's three tasks, with a different kernel.",
                 y=5.45, h=0.6, sz=16),
            sldnum_ph(ids)]
    return out


# The kernel, demos/scatter/seq/scatter_seq.cpp, in two halves.  Long lines wrapped.
SEQ_SRC_PATH = "demos/scatter/seq/scatter_seq.cpp"
SEQ_A = """
static void scatter_compute(
        hls::stream<word_t>& s_cmd, hls::stream<word_t>& s_done,
        hls::stream<word_t>& rd_cmd, hls::stream<word_t>& rd_data,
        hls::stream<word_t>& wr_cmd, hls::stream<word_t>& wr_data,
        hls::stream<word_t>& wr_done) {
    ScatterCmd cmd;
    cmd.read_stream<MEM_DW>(s_cmd);
    ScatterResp resp;
    resp.job_id = cmd.job_id;
    resp.status = (cmd.n <= N_MAX) ? ScatterStatus::OK
                                   : ScatterStatus::N_TOO_LARGE;
    if (resp.status == ScatterStatus::OK) {
        const int n = (int)cmd.n;
        word_t ind_buf[N_MAX], x_buf[N_MAX], y_buf[N_MAX];
        MRCmd rc;                         // load: two reads
        rc.addr = cmd.ind_addr;
        rc.len = cmd.n;
        rc.write_stream<MEM_DW>(rd_cmd);
        rc.addr = cmd.x_addr;             // queued behind the first
        rc.write_stream<MEM_DW>(rd_cmd);
    LOAD_IND: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            ind_buf[i] = rd_data.read();
        }
    LOAD_X: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            x_buf[i] = rd_data.read();
        }"""

SEQ_B = """
        bool bad = false;                 // compute: the scatter
    SCATTER: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            const word_t k = ind_buf[i];
            if (k < (word_t)n) {
                y_buf[k] = x_buf[i];
            } else {
                bad = true;
            }
        }
        if (bad) {
            resp.status = ScatterStatus::BAD_INDEX;
        } else {
            MWCmd wc;                     // store: n outputs to y_addr
            wc.addr = cmd.y_addr;
            wc.len = cmd.n;
            wc.write_stream<MEM_DW>(wr_cmd);
        STORE: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
                wr_data.write(y_buf[i]);
            }
            MemComplete done;             // wait: y is in memory
            done.read_stream<MEM_DW>(wr_done);
        }
    }
    resp.write_stream<MEM_DW>(s_done);
}"""

# One colour per role, the same as unit 9: external ports slate, streams teal; the on-chip
# buffers violet.
ROLE = {**{t: SLATE for t in ("s_cmd", "s_done")},
        **{t: TEAL for t in ("rd_cmd", "rd_data", "wr_cmd", "wr_data", "wr_done")},
        **{t: VIOLET for t in ("ind_buf", "x_buf", "y_buf")}}
#: Section 2's: the ping-pong pairs violet, the job FIFOs between tasks teal, the ports slate.
ROLE2 = {**{t: VIOLET for t in ("ind_blk", "x_blk", "y_blk")},
         **{t: TEAL for t in ("job_in", "job_out", "job_lc", "job_cs")},
         **{t: SLATE for t in ("s_in", "s_out")}}


def colour_code(ids, x, y, w, src, sz=9.0, inset=0.14, role=None):
    """A code box whose role tokens are bold and coloured, as unit 9's."""
    role = role or ROLE
    token = re.compile(r"\b(" + "|".join(sorted(role, key=len, reverse=True)) + r")\b")
    lines = src.strip("\n").split("\n")
    paras = []
    for ln in lines:
        runs, pos = [], 0
        for m in token.finditer(ln):
            if m.start() > pos:
                runs.append(kit.run(ln[pos:m.start()], sz=sz, color=TEXT, font="code"))
            runs.append(kit.run(m.group(0), sz=sz, color=role[m.group(0)], b=True, font="code"))
            pos = m.end()
        if pos < len(ln):
            runs.append(kit.run(ln[pos:], sz=sz, color=TEXT, font="code"))
        paras.append(f"<a:p>{''.join(runs)}{kit.rpr(sz=sz, tag='a:endParaRPr')}</a:p>")
    h = 2 * inset + len(lines) * sz * 1.22 / 72
    return shape(ids, x, y, w, h, fill=kit.CODEFILL, line=kit.GRAYLINE, lw=0.75, anchor="t",
                 inset=inset, paras=paras)


def _src_note(ids):
    return label(ids, L, 6.2, W, 0.3, f"{SEQ_SRC_PATH}: the kernel as in the demo; long lines "
                 "wrapped.", sz=11)


def s_seq_load(ids):
    return [title_ph(ids, "The Kernel: Command and Load"),
            colour_code(ids, L, 1.65, 7.4, SEQ_A, sz=8.5),
            textbox(ids, 8.45, 1.75, 4.1, 4.3, [
                kit.bullet("Like the histogram: read the command, decide the status", sz=14,
                           spcBef=0),
                kit.bullet("Three **on-chip buffers** of N_MAX words: three BRAMs", sz=14),
                kit.bullet("**Two** `MRCmd`s.  The data mover runs them one after the other: "
                           "ind, then x", sz=14),
                kit.bullet("Two loops land them, one word a cycle: **II = 1**", sz=14),
                kit.bullet("This is the **load** phase: only the read port works", sz=14)]),
            _src_note(ids), sldnum_ph(ids)]


def s_seq_store(ids):
    return [title_ph(ids, "The Kernel: Scatter, Store, Respond"),
            colour_code(ids, L, 1.65, 7.4, SEQ_B, sz=8.5),
            textbox(ids, 8.45, 1.75, 4.1, 2.75, [
                kit.bullet("**Compute**: one write per element, buffer to buffer.  Nothing "
                           "carries between iterations, so **II = 1**", sz=14, spcBef=0),
                kit.bullet("An index past the end is dropped, and the job stores nothing", sz=14),
                kit.bullet("**Store**: an `MWCmd`, n outputs, then wait for `MemComplete`",
                           sz=14)]),
            card(ids, 8.45, 4.55, 4.1, 1.45, [
                para("**Only then** does the task respond, and only then can it read the next "
                     "command.", sz=13, color=TEXT, spcAft=3),
                para("Every word of the job passes through one task, one phase at a time.",
                     sz=13, color=TEXT)]),
            _src_note(ids), sldnum_ph(ids)]


def s_seq_job(ids):
    e = M["ev"]
    n = 512
    comp = M["util"][n]["compute_busy"]
    load, store = e["x_last"], e["resp_last"] - e["x_last"] - comp
    wait = ("F4F4F4", MUTED)
    rows = [
        ("kernel", [(0, e["ind_first"], "", *wait),
                    (e["ind_first"], e["x_last"], "load ind, x", PH_LOAD, WHITE),
                    (e["x_last"], e["mwcmd_first"], "scatter", PH_COMP, WHITE),
                    (e["mwcmd_first"], e["out_last"], "store y", PH_STORE, WHITE),
                    (e["out_last"], e["resp_last"], "", *wait)]),
        ("read port", [(e["rd_req"], e["r_last"], "ind, then x", PH_LOAD, WHITE)]),
        ("write port", [(e["wr_req"], e["wr_bresp"], "y", PH_STORE, WHITE)]),
    ]
    tmax = e["resp_last"] + 10
    spans = M["spans"]
    out = [title_ph(ids, "One Job, Phase by Phase"),
           *gantt(ids, rows, tmax, [0, e["x_last"], e["mwcmd_first"], e["resp_last"]],
                  x=L, y=1.8, w=W, lab_w=1.4, row_h=0.55, gap=0.16),
           textbox(ids, L, 4.15, W, 1.2, [
               kit.bullet(f"Load **{load:,}** cycles, scatter **{comp}**, store, wait and "
                          f"respond **{store}**: **{e['resp_last']:,}** in all.  Grey: the "
                          "kernel waiting on a mover", sz=15, spcBef=0),
               kit.bullet("Each read of n words takes about n·17/16: one extra cycle per 16-word "
                          "burst, as in unit 9", sz=15)]),
           band(ids, f"Job ≈ 4.25·n + 64.  n = 256: **{spans[256]:,}**.  n = 512: "
                     f"**{spans[512]:,}**.  n = 1024: **{spans[1024]:,}**.", y=5.45, h=0.6, sz=16),
           measured_note(ids, f"  n = {n}.")]
    return out + [sldnum_ph(ids)]


def s_seq_busy(ids):
    u = M["util"][512]
    return [title_ph(ids, "Who Is Busy, and When"),
            lo.pic(ids, "scatter_seq_timeline", L, 1.6, 7.3, 4.3, align="l"),
            textbox(ids, 8.25, 1.75, 4.3, 2.6, [
                kit.bullet("Busy cycles over the job's cycles, n = 512:", sz=15, spcBef=0),
                para(f"read port   **{u['read_util']:.0%}**", sz=15, color=TEXT, marL=0.3,
                     spcBef=4),
                para(f"compute     **{u['compute_util']:.0%}**", sz=15, color=TEXT, marL=0.3),
                para(f"write port  **{u['write_util']:.0%}**", sz=15, color=TEXT, marL=0.3),
                kit.bullet("The read port is the busiest, and it is **still idle half the "
                           "time**", sz=15)]),
            card(ids, 8.25, 4.45, 4.3, 1.4, [
                para("**Every resource is idle most of the job.**", sz=14, color=TEXT,
                     spcAft=3),
                para("The same shares at n = 256 and 1024: they do not depend on n.", sz=13,
                     color=TEXT)]),
            label(ids, L, 6.1, W, 0.32, "demos/scatter: python scatter_seq.py.  Cycles from the "
                  "end of reset; hatched: the kernel waiting on a mover.", sz=11),
            sldnum_ph(ids)]


def s_seq_b2b(ids):
    u = M["util"][512]
    rows = [["Resource", "Busy per job", "Share"],
            ["Read port: ind and x", f"{u['read_busy']:,}", f"{u['read_util']:.0%}"],
            ["Compute: the scatter", f"{u['compute_busy']:,}", f"{u['compute_util']:.0%}"],
            ["Write port: y", f"{u['write_busy']:,}", f"{u['write_util']:.0%}"],
            [{"t": "One job, start to finish", "b": True, "align": "ctr"},
             {"t": f"{u['span']:,}", "b": True, "align": "ctr"}, ""]]
    return [title_ph(ids, "Back to Back: One Job at a Time"),
            col(ids, L, 6.0, [
                "The task reads job 2's command only after job 1's response",
                ("-", f"{M['njobs']} jobs back to back: **{M['b2b']:,}** cycles, against "
                      f"{M['iso_sum']:,} one at a time.  **Nothing overlaps**"),
                "If load, compute and store could overlap **across jobs**:",
                ("-", "Unit 9's rule: add up each port's work; the **largest sets the rate**"),
                ("-", f"Read port {u['read_busy']:,}, compute {u['compute_busy']}, write port "
                      f"{u['write_busy']}: a job every **{u['bound_cycles']:,}** cycles"),
                ("-", f"About **{u['speedup_bound']:.1f}×**, from the same hardware")],
                h=3.6, sz=16, sub=14),
            table(ids, 7.15, 1.85, [2.6, 1.45, 1.35], lo.ctr(rows), rowh=0.48, sz=14),
            band(ids, "The read port could take a new job every ~2n cycles; the kernel lets it "
                      "take one every ~4n.", y=5.45, h=0.6, sz=16),
            measured_note(ids, "  n = 512."),
            sldnum_ph(ids)]


def s_why_not_faster(ids):
    u = M["util"][512]
    span, comp, bound = u["span"], u["compute_busy"], u["bound_cycles"]
    rows = [["Change", "One job", "Speedup"],
            ["As measured", f"{span:,}", "1×"],
            ["A scatter that takes **no time at all**", f"{span - comp:,}",
             f"{span / (span - comp):.2f}×"],
            ["Overlap load, compute and store across jobs", f"a job every {bound:,}",
             f"!!{span / bound:.2f}×!!"]]
    return [title_ph(ids, "Why Not Just Speed Up the Compute?"),
            col(ids, L, W, [
                "Units 7–8 made loops faster: unroll, partition, pipeline",
                ("-", f"Here the compute is **{u['compute_util']:.0%}** of the job.  Even "
                      "removing it entirely saves only that"),
                "Amdahl: speeding up one phase shortens the job a little",
                "The read port's ~2n cycles are the **floor** for any one-task design"],
                y=1.75, h=2.2, sz=16, sub=14),
            table(ids, L, 3.55, [6.5, 2.65, 2.65], lo.ctr(rows), rowh=0.45, sz=14),
            band(ids, "Speeding up one phase shortens the job a little; overlapping jobs moves "
                      "the period to the bottleneck.", y=5.65, h=0.6, sz=15),
            sldnum_ph(ids)]


# Two practice pairs, from the unit's homework (hwdesign-soln units/unit10_taskpipelining/prob/
# taskpipelining.xml): "Overlapping load, compute and store" in full, and "Which phases can
# overlap" with part (a) solved here and the rest left to the homework.

AVG_SRC = """
void avg2(hls::stream<data_t>& in_stream,
          hls::stream<data_t>& out_stream, int n) {
    data_t x[N_MAX], y[N_MAX];
    for (int i = 0; i < n; i++)          // load
        x[i] = in_stream.read();
    for (int i = 0; i < n - 1; i++)      // compute
        y[i] = (x[i] + x[i+1]) >> 1;
    for (int i = 0; i < n - 1; i++)      // store
        out_stream.write(y[i]);
}"""

AVG_SOLN = """
void avg2(hls::stream<data_t>& in_stream,
          hls::stream<data_t>& out_stream, int n) {
    data_t prev = in_stream.read();       // x[0]
    for (int i = 1; i < n; i++) {
#pragma HLS PIPELINE II=1
        data_t cur = in_stream.read();    // x[i]
        out_stream.write((prev + cur) >> 1);
        prev = cur;
    }
}"""


def homework(ids, names, y=6.2):
    return label(ids, L, y, W, 0.32, f"Homework in the LLM grader: {UNIT} › {names}", sz=12)


def s_avg_practice(ids):
    return [title_ph(ids, "Overlapping the Three Phases"), pill(ids, "PRACTICE"),
            label(ids, L, 1.65, W, 0.6,
                  "A kernel averages neighbouring samples in three loops.  Every loop runs at "
                  "II = 1, each stream moves one sample a cycle, and n is large.",
                  sz=15, color=TEXT),
            lo.code(ids, L, 2.35, 6.3, AVG_SRC, sz=11),
            textbox(ids, 7.3, 2.35, 5.25, 3.7, [
                part("(a)", "About how many cycles does each loop take, and the kernel in all, "
                            "in terms of n?", 15, spcBef=0),
                part("(b)", "Rewrite the kernel so load, compute and store overlap, with as "
                            "little storage as you can", 15),
                part("(c)", "About how many cycles, in terms of n, and how much storage, now?",
                     15)]),
            homework(ids, "Overlapping load, compute and store"),
            sldnum_ph(ids)]


def s_avg_solution(ids):
    return [title_ph(ids, "Overlapping the Three Phases"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.65, 6.0, 4.4, [
                part("(a)", "n + (n−1) + (n−1): about !!3n!! cycles, the loops one after "
                            "another", 15, spcBef=0),
                part("(b)", "y[i] needs only x[i] and x[i+1], and y leaves in the order it is "
                            "made, so **no phase waits for a whole array**.  One loop, keeping "
                            "only the previous sample (right)", 15),
                part("(c)", "About !!n!! cycles, 3× faster, and **no arrays**: one register "
                            "for prev", 15)]),
            lo.code(ids, 7.0, 1.75, 5.55, AVG_SOLN, sz=10.5),
            card(ids, 7.0, 4.05, 5.55, 0.85, [
                para("Each iteration loads one sample, computes one average and stores it: "
                     "the three phases run **together**, one sample apart.", sz=13, color=TEXT)]),
            sldnum_ph(ids)]


def s_phases_practice(ids):
    return [title_ph(ids, "Which Phases Can Overlap?"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.65, W, 1.0, [
                para("Each kernel reads one input stream and writes its n outputs, in order, to "
                     "one output stream, one word a cycle each.  Restructure the loops as you "
                     "like.  For each: **what must be buffered**, and how many words?  **Which "
                     "phases overlap?**  About **how many cycles**?", sz=15, color=TEXT)]),
            textbox(ids, L, 2.55, W, 3.2, [
                part("(a)", "**Reverse**: input x[0], …, x[n−1]; output y[i] = x[n−1−i]", 15,
                     spcBef=0),
                part("(b)", "**Subtract the mean**: input x[0], …, x[n−1]; output y[i] = x[i] − m, "
                            "with m the mean of all n samples", 15),
                part("(c)", "**Two inputs on one stream**: all of a[0..n−1], then all of "
                            "b[0..n−1]; output y[i] = a[i] · b[i]", 15),
                part("(d)", "**The same, interleaved**: a[0], b[0], a[1], b[1], …  What did the "
                            "order of the inputs in (c) cost?", 15)]),
            homework(ids, "Which phases can overlap: parts (b)–(d)"),
            sldnum_ph(ids)]


def s_phases_solution(ids):
    """Part (a) only: the others are the homework."""
    T = 2.0                                     # the axis, in units of n
    rows = [("load x", [(0, 1, "n samples into a buffer", PH_LOAD, WHITE)]),
            ("compute", [(1, 2, "read the buffer backwards", PH_COMP, WHITE)]),
            ("store", [(1, 2, "write y[0], y[1], …", PH_STORE, WHITE)])]
    x0, w, lab_w = L, 7.0, 1.3
    out = [title_ph(ids, "Which Phases Can Overlap?"), pill(ids, "SOLUTION"),
           label(ids, L, 1.65, W, 0.35, "Part (a), Reverse.  Parts (b)–(d) are the homework.",
                 sz=14, color=MUTED),
           textbox(ids, L, 2.1, W, 1.6, [
               part("Buffer", "**All of x, n words.**  The first output, y[0] = x[n−1], needs "
                              "the **last** input", 15, spcBef=0),
               part("Overlap", "Compute and store overlap: read the buffer backwards, writing "
                               "each word as it is read.  The load overlaps nothing", 15),
               part("Cycles", "n to load, then n to read back and write: about !!2n!!, against "
                              "3n as three loops", 15)]),
           *gantt(ids, rows, T, [], x=x0, y=3.95, w=w, lab_w=lab_w, row_h=0.36, gap=0.08)]
    scale = (w - lab_w) / T
    for t, txt in ((0, "0"), (1, "n"), (2, "2n")):
        out.append(label(ids, x0 + lab_w + t * scale - 0.3, 5.3, 0.6, 0.25, txt, sz=11,
                         align="ctr"))
    out += [errcard(ids, 8.1, 3.95, 4.45, 1.55, "Common error", [
                "Starting the compute as the data arrives.  Each output needs a **different** "
                "input than the one just read: the order, not the arithmetic, forces the "
                "buffer."], sz=13),
            sldnum_ph(ids)]
    return out


def s_demo(ids):
    return kit._demo(ids, "The Demo: Scatter, One Task", "Demos › Scatter",
                     ["cd demos/scatter",
                      "python scatter_seq.py",
                      "python scatter_seq.py --through verify_csim"],
                     ["C simulation, synthesis, XSI and the timing figure: about 2 minutes",
                      "Every word of memory and every response checked against NumPy",
                      "Nine jobs: three sizes, bit reversal, a bad index, one refused, four in "
                      "a row",
                      "results/seq/: timing tables, timeline.png, synth.json"],
                     ("scatter_seq: one kernel task and Waveflow's two plain data movers, as "
                      "hist_simple in unit 9.",
                      "The numbers on these slides are its XSI run."))


def s_where_going(ids):
    p = M["pipe"]
    u = M["util"][512]
    return [title_ph(ids, "Where We Are Going"),
            lo.pic(ids, "scatter_compare", L, 1.72, W, 3.68),
            band(ids, f"The same three jobs, pipelined: a job every **{p['period']:,}** cycles "
                      f"against {u['span']:,}, set by the read port.  Sections 2 and 3 build it.",
                 y=5.5, h=0.6, sz=15),
            label(ids, L, 6.15, W, 0.32, "demos/scatter: python scatter_pipe.py.  The same "
                  "jobs through both designs, from each run's first read.", sz=11),
            sldnum_ph(ids)]


# ============================================================ section 2 ======
PH_TINT = {PH_LOAD: "DCEBFB", PH_COMP: "FDE6D8", PH_STORE: "D6F3EC"}
S2_MEASURED = ("Measured: demos/scatter, scatter_stream under XSI, the nine jobs back to back, "
               "100 MHz.")


def _task(ids, x, y, w, h, name, fill, sz=14, sub=None):
    paras = [para(name, sz=sz, color=WHITE, b=True, align="ctr")]
    if sub:
        paras.append(para(sub, sz=11, color=WHITE, align="ctr"))
    return shape(ids, x, y, w, h, fill=fill, line=None, prst="roundRect", adj=12000,
                 paras=paras)


def _pair(ids, x, y, w, name, color, h=0.32):
    """A ping-pong pair drawn as two stacked blocks, its name above."""
    return [label(ids, x - 0.3, y - 0.34, w + 0.6, 0.3, name, sz=11, color=VIOLET, b=True,
                  align="ctr"),
            shape(ids, x, y, w, h, fill=TINT, line=VIOLET, lw=1.0),
            shape(ids, x, y + h, w, h, fill=TINT, line=VIOLET, lw=1.0)]


def s_three_tasks(ids):
    xs, w, y1, y2, h = 1.0, 5.4, 2.05, 4.0, 0.75
    seg = w / 3
    out = [title_ph(ids, "One Task per Phase"),
           label(ids, xs, y1 - 0.4, w, 0.3, "Section 1: one task, one job at a time", sz=12,
                 color=MUTED)]
    for k, (name, fill) in enumerate((("load", PH_LOAD), ("compute", PH_COMP),
                                      ("store", PH_STORE))):
        out.append(shape(ids, xs + k * seg, y1, seg, h, fill=fill, line=WHITE, lw=1.5,
                         paras=[para(name, sz=14, color=WHITE, b=True, align="ctr")]))
    out += [shape(ids, xs - 0.08, y1 - 0.08, w + 0.16, h + 0.16, fill=None, line=VIOLET, lw=1.5,
                  prst="roundRect", adj=8000),
            label(ids, xs, y2 - 0.4, w, 0.3, "Now: three tasks, each on its own job", sz=12,
                  color=MUTED)]
    bw, gap = 1.3, (w - 3 * 1.3) / 2
    for k, (name, fill, job) in enumerate((("load", PH_LOAD, "job k+1"),
                                           ("compute", PH_COMP, "job k"),
                                           ("store", PH_STORE, "job k−1"))):
        bx = xs + k * (bw + gap)
        out.append(_task(ids, bx, y2, bw, h, name, fill, sub=job))
        if k < 2:
            out.append(arrow(ids, bx + bw, y2 + h / 2, bx + bw + gap, y2 + h / 2, VIOLET,
                             lw=2.0))
    out += [col(ids, 7.15, 5.4, [
                "In section 1 the phases took turns, inside one task",
                ("-", "Each resource idle most of the job"),
                "Give each phase **its own task**: separate hardware, running at the same time",
                ("-", "While the compute works on job k, the load fetches job k+1 and the store "
                      "writes job k−1"),
                "The question for this section: **what passes between them?**"],
                y=1.75, h=3.7, sz=16, sub=14),
            band(ids, "To overlap jobs, the phases must be separate hardware that runs at once.",
                 y=5.45, h=0.6, sz=16),
            sldnum_ph(ids)]
    return out


def s_stream_or_block(ids):
    rows = [["Data", "Written", "Read", "So"],
            ["x", "in order, after all of ind", "in order", "a FIFO would do: **practice**"],
            ["ind", "in order, **before any x**", "in order, with x[i]", "!!block!!: hold it until x arrives"],
            ["y", "y[ind[i]]: **any order**", "in order", "!!block!!: any y[j] may come last"]]
    return [title_ph(ids, "Stream or Block?"),
            col(ids, L, W, [
                "Section 1's local arrays ind_buf, x_buf, y_buf become **channels** between "
                "tasks",
                ("-", "A **stream** (FIFO): words in order, a few words deep, no addresses"),
                ("-", "A **block**: a whole array in BRAM, read and written at any address")],
                y=1.7, h=1.5, sz=16, sub=14),
            table(ids, L, 3.15, [1.2, 3.3, 2.6, 4.7], rows, rowh=0.46, sz=14),
            band(ids, "A block when the reader's order differs from the writer's: homework Q2(c) "
                      "is ind.", y=5.45, h=0.6, sz=16),
            sldnum_ph(ids)]


def _pp_snapshot(ids, x, y, phase, fill_a, read_b):
    """Writer, two buffers, reader: the writer fills one, the reader empties the other."""
    bw, bh = 1.25, 0.42
    xa, xr = x + 1.95, x + 4.1
    a_fill, b_fill = (PH_TINT[PH_LOAD], PH_TINT[PH_COMP]) if fill_a else \
                     (PH_TINT[PH_COMP], PH_TINT[PH_LOAD])
    out = [label(ids, x, y - 0.38, 5.4, 0.3, phase, sz=12, color=MUTED, b=True),
           _task(ids, x, y + 0.1, 1.35, 0.75, "writer", PH_LOAD, sz=13),
           _task(ids, xr, y + 0.1, 1.35, 0.75, "reader", PH_COMP, sz=13),
           shape(ids, xa, y, bw, bh, fill=a_fill, line=VIOLET, lw=1.0,
                 paras=[para("buffer A", sz=12, color=TEXT, b=True, align="ctr")]),
           shape(ids, xa, y + bh + 0.1, bw, bh, fill=b_fill, line=VIOLET, lw=1.0,
                 paras=[para("buffer B", sz=12, color=TEXT, b=True, align="ctr")])]
    ya, yb = y + bh / 2, y + bh * 1.5 + 0.1
    yw, yr = (ya, yb) if fill_a else (yb, ya)
    out += [arrow(ids, x + 1.35, yw, xa, yw, PH_LOAD, lw=2.0),
            arrow(ids, xa + bw, yr, xr, yr, PH_COMP, lw=2.0)]
    return out


def s_pingpong(ids):
    out = [title_ph(ids, "The Ping-Pong Buffer"),
           col(ids, L, 5.9, [
               "**Two buffers**: the writer fills one while the reader empties the other",
               ("-", "When both are done, they **swap**"),
               "Used everywhere data arrives in blocks",
               ("-", "Displays: front and back frame buffers"),
               ("-", "DMA and audio: fill one half while the other is processed"),
               ("-", "GPUs: load the next tile while computing on this one"),
               "Not a Vitis idea: Vitis calls it a PIPO, or a stream of blocks"],
               y=1.75, h=3.6, sz=16, sub=14)]
    out += _pp_snapshot(ids, 7.1, 2.1, "Job k:  writer fills A, reader empties B", True, True)
    out += _pp_snapshot(ids, 7.1, 3.75, "Job k+1:  swapped", False, False)
    out += [band(ids, "With one buffer, writer and reader take turns: section 1's kernel.  With "
                      "two, they overlap.", y=5.45, h=0.6, sz=15),
            sldnum_ph(ids)]
    return out


LOCK_SRC = """
{   hls::write_lock<block_t> b(ind_blk);    // acquire an empty block
    for (int i = 0; i < n; i++)
        b[i] = ...;                         // fill it
}                                           // release: now full"""


def s_ownership(ids):
    rows = [["", "Acquire", "Use", "Release"],
            ["Writer", "an **empty** block; wait if there is none", "fill it", "as **full**"],
            ["Reader", "a **full** block; wait if there is none", "read it", "as **empty**"]]
    return [title_ph(ids, "Ownership: Acquire and Release"),
            label(ids, L, 1.7, W, 0.4, "Each block belongs to **one side at a time**.  The "
                  "protocol, in any language:", sz=16, color=TEXT),
            table(ids, L, 2.25, [1.4, 4.6, 1.6, 2.2], rows, rowh=0.5, sz=14),
            label(ids, L, 3.95, 6.6, 0.3, "In Vitis the acquire and release are a lock's scope:",
                  sz=13, color=MUTED),
            colour_code(ids, L, 4.3, 6.6, LOCK_SRC, sz=10.5, role=ROLE2),
            card(ids, 7.7, 3.95, 4.85, 1.1, [
                para("**No word is ever shared.**", sz=14, color=TEXT, spcAft=3),
                para("The writer and reader never touch the same block, so there is nothing to "
                     "lock word by word, and nothing to arbitrate.", sz=13, color=TEXT)]),
            label(ids, L, 5.65, W, 0.3, "hls::read_lock<block_t> is the reader's side, the same "
                  "way.", sz=12),
            sldnum_ph(ids)]


def s_pp_hardware(ids):
    ytop, ybot = 1.95, 4.75
    wx, ww, mx, mw, rx = L, 1.75, 4.65, 4.0, 10.8
    bh = 0.95
    out = [title_ph(ids, "In Hardware: One Two-Port BRAM"),
           _task(ids, wx, ytop, ww, ybot - ytop, "writer", PH_LOAD, sub="load task"),
           _task(ids, rx, ytop, ww, ybot - ytop, "reader", PH_COMP, sub="compute task"),
           shape(ids, mx, ytop, mw, bh, fill=PH_TINT[PH_LOAD], line=VIOLET, lw=1.25,
                 paras=[para("block 0: N words", sz=13, color=TEXT, b=True, align="ctr"),
                        para("the writer's now (iptr = 0)", sz=11, color=MUTED, align="ctr")]),
           shape(ids, mx, ytop + bh, mw, bh, fill=PH_TINT[PH_COMP], line=VIOLET, lw=1.25,
                 paras=[para("block 1: N words", sz=13, color=TEXT, b=True, align="ctr"),
                        para("the reader's now (tptr = 1)", sz=11, color=MUTED, align="ctr")]),
           label(ids, mx, ytop - 0.33, mw, 0.3, "one BRAM, 2N words", sz=11, color=MUTED,
                 align="ctr"),
           shape(ids, mx, 4.1, mw, 0.65, fill=SLATETINT, line=SLATE, lw=1.0, prst="roundRect",
                 adj=15000, paras=[para("control:  `iptr`   `tptr`   `count`", sz=13,
                                        color=TEXT, align="ctr")])]
    ya, yb = ytop + bh / 2, ytop + 1.5 * bh
    out += [arrow(ids, wx + ww, ya, mx, ya, PH_LOAD, lw=2.0),
            label(ids, wx + ww, ya - 0.36, mx - wx - ww, 0.3, "port A: {iptr, i}", sz=11,
                  color=TEXT, align="ctr"),
            arrow(ids, mx + mw, yb, rx, yb, PH_COMP, lw=2.0),
            label(ids, mx + mw, yb - 0.36, rx - mx - mw, 0.3, "port B: {tptr, j}", sz=11,
                  color=TEXT, align="ctr")]
    for (x1, x2, yy, txt) in ((wx + ww, mx, 4.25, "i_write →"), (mx, wx + ww, 4.6, "← i_full_n"),
                              (rx, mx + mw, 4.25, "← t_read"), (mx + mw, rx, 4.6, "t_empty_n →")):
        out.append(arrow(ids, x1, yy, x2, yy, SLATE, lw=1.25))
        lx = min(x1, x2)
        out.append(label(ids, lx, yy - 0.27, abs(x2 - x1), 0.25, txt, sz=10, color=SLATE,
                         align="ctr"))
    out += [textbox(ids, L, 4.95, W, 1.2, [
                kit.bullet("**Acquire** is waiting on a flag.  **Release** is one strobe: it moves "
                           "that side's pointer and the count of full blocks", sz=14, spcBef=0),
                kit.bullet("A swap moves a pointer, a single address bit: **nothing is copied**",
                           sz=14),
                kit.bullet("i_full_n drops as soon as **one** block waits: a release then would "
                           "leave the writer no block to move on to", sz=14)]),
            label(ids, L, 6.15, W, 0.3, "From the RTL Vitis generated for ind_blk "
                  "(scatter_stream_ind_blk_RAM_AUTO_1R1W.v).  It puts the block bit at the "
                  "bottom of the address, {i_address0, iptr}: either end works.", sz=11),
            sldnum_ph(ids)]
    return out


def s_pp_signals(ids):
    p = M["pp"]
    return [title_ph(ids, "The Signals, Measured"),
            lo.pic(ids, "pingpong_steady", L, 1.72, W, 3.6),
            band(ids, f"The load fills one block (**{p['L']:,}** a job) while the compute reads "
                      f"the other (**{p['C']}**), then waits **{p['empty_wait']}** on "
                      "t_empty_n: the load sets the pace.", y=5.45, h=0.6, sz=14),
            label(ids, L, 6.15, W, 0.3, S2_MEASURED + "  ind_blk, jobs 7–9.", sz=11),
            sldnum_ph(ids)]


def s_pp_stall(ids):
    p = M["pp"]
    return [title_ph(ids, "A Stall Travels Backwards"),
            lo.pic(ids, "pingpong_stall", L, 1.72, W, 3.65),
            band(ids, f"Job 2's store takes **{p['store2']:,}** cycles.  The compute cannot release "
                      f"y, so it holds x too (**{p['comp_held']}**), and the load cannot release "
                      f"x (**{p['load_stall']}**).", y=5.45, h=0.62, sz=14),
            label(ids, L, 6.15, W, 0.3, S2_MEASURED + "  Jobs 2–4; hatched: done with its "
                  "blocks, waiting to release them.", sz=11),
            sldnum_ph(ids)]


def s_ppt_practice(ids):
    return [title_ph(ids, "Ping-Pong Timing"), pill(ids, "PRACTICE"),
            label(ids, L, 1.7, W, 0.7, "A writer fills a block in L cycles; a reader uses it in "
                  "C cycles.  Many jobs, back to back.  Ignore the cycle or two each handshake "
                  "takes.", sz=15, color=TEXT),
            textbox(ids, L, 2.5, W, 3.5, [
                part("(a)", "With **one** block, how many cycles per job?", 15, spcBef=0),
                part("(b)", "With **two**, L = 1100 and C = 500 (about the scatter's): cycles "
                            "per job?  Which side waits, and on which signal?", 15),
                part("(c)", "With two, L = 400 and C = 600: the same questions.  How long does "
                            "the writer wait each job?", 15),
                part("(d)", "With two, C = 400 and L **alternating** 200, 600, 200, 600, …  "
                            "The average L is 400.  Do two blocks reach a job every 400 "
                            "cycles?", 15)]),
            homework(ids, "Ping-pong timing"),
            sldnum_ph(ids)]


def s_ppt_solution(ids):
    return [title_ph(ids, "Ping-Pong Timing"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, 7.0, 4.4, [
                part("(a)", "L + C: the writer waits for the reader to finish before filling "
                            "again.  1,600 for (b)'s numbers", 15, spcBef=0),
                part("(b)", "!!1,100!!, max(L, C).  The **reader** waits, on t_empty_n, 600 a "
                            "job", 15),
                part("(c)", "!!600!!.  The **writer** waits, on i_full_n: its block is full "
                            "but cannot be released, 200 a job", 15),
                part("(d)", "No: !!500!! a job.  A short fill cannot get ahead by more than one "
                            "block, so the 200-cycle jobs do not bank time for the 600s", 15)]),
            errcard(ids, 8.1, 1.75, 4.45, 1.3, "Common error", [
                "Expecting two blocks to run at the **faster** side's rate.  The period is the "
                "**slower** side's: max(L, C)."], sz=13),
            card(ids, 8.1, 3.25, 4.45, 0.85, [
                para("**(d) is what more blocks fix.**", sz=14, color=TEXT, spcAft=3),
                para("Next: the ring buffer.", sz=13, color=TEXT)]),
            label(ids, L, 6.15, W, 0.3, "Times from a model of the generated control: a push "
                  "needs count < K − 1, and each side starts when it holds a block.", sz=11),
            sldnum_ph(ids)]


RING_SRC = """
hls::stream_of_blocks<block_t>    ind_blk;    // K = 2
hls::stream_of_blocks<block_t, 3> ind_blk3;   // K = 3"""


def s_ring(ids):
    k, bw, x0, y0 = 4, 0.95, 7.45, 2.2
    out = [title_ph(ids, "The Ring Buffer: K Blocks"),
           col(ids, L, 6.2, [
               "**K blocks** in a ring: two pointers and a count, mod K",
               ("-", "Ping-pong is K = 2.  A FIFO is the same ring with **one-word** blocks"),
               "The RTL on slide 26 **is** a ring: iptr and tptr wrap at a BufferCount "
               "parameter, which is 2",
               "More blocks **absorb variation**; they do not raise the average rate",
               ("-", "The period is still the slower side's"),
               ("-", "Cost: K·N words of BRAM, and up to K jobs in flight")],
               y=1.75, h=3.6, sz=16, sub=14)]
    for i in range(k):
        fill = PH_TINT[PH_LOAD] if i == 1 else (PH_TINT[PH_COMP] if i == 3 else TINT)
        out.append(shape(ids, x0 + i * bw, y0, bw, 0.55, fill=fill, line=VIOLET, lw=1.0,
                         paras=[para(f"block {i}", sz=11, color=TEXT, align="ctr")]))
    out += [label(ids, x0 + 1 * bw - 0.1, y0 - 0.35, bw + 0.2, 0.3, "iptr", sz=11, color=PH_LOAD,
                  b=True, align="ctr"),
            label(ids, x0 + 3 * bw - 0.1, y0 - 0.35, bw + 0.2, 0.3, "tptr", sz=11, color=PH_COMP,
                  b=True, align="ctr"),
            arrow(ids, x0 + k * bw, y0 + 0.75, x0, y0 + 0.75, MUTED, lw=1.0, dash=True),
            label(ids, x0, y0 + 0.8, k * bw, 0.3, "wraps", sz=10, align="ctr"),
            table(ids, 7.3, 3.4, [2.1, 1.5, 1.6], lo.ctr([
                ["Practice (d)", "Blocks", "Per job"],
                ["L 200/600, C 400", "1", "800"], ["", "2", "500"],
                ["", "3", "!!400!!"]]), rowh=0.4, sz=13),
            colour_code(ids, L, 5.15, 6.2, RING_SRC, sz=10.5, role=ROLE2),
            sldnum_ph(ids)]
    return out


SOB_SRC = """
typedef word_t block_t[N_MAX];             // one block: N_MAX words
hls_thread_local hls::stream_of_blocks<block_t> ind_blk, x_blk, y_blk;
hls_thread_local hls::stream<word_t, 2 * JOB> job_lc, job_cs;

hls_thread_local hls::task t_load(scatter_load, s_in, job_lc,
                                  ind_blk, x_blk);
hls_thread_local hls::task t_comp(scatter_compute, job_lc, job_cs,
                                  ind_blk, x_blk, y_blk);
hls_thread_local hls::task t_store(scatter_store, job_cs, y_blk, s_out);"""


def s_sob(ids):
    p = M["pp"]
    return [title_ph(ids, "hls::stream_of_blocks"),
            colour_code(ids, L, 1.75, 7.4, SOB_SRC, sz=10, role=ROLE2),
            card(ids, L, 4.1, 7.4, 0.85, [
                para("**The price: a second block per pair.**", sz=14, color=TEXT, spcAft=3),
                para(f"Synthesis: {M['bram']['stream']} BRAMs, against {M['bram']['seq']} for "
                     "section 1's three buffers.", sz=13, color=TEXT)]),
            textbox(ids, 8.45, 1.75, 4.1, 4.3, [
                kit.bullet("Slides 24–26 in Vitis: a pair is declared like a stream, and passed "
                           "to a task like one", sz=14, spcBef=0),
                kit.bullet("Three pairs: **ind** and **x** from load to compute, **y** from "
                           "compute to store", sz=14),
                kit.bullet("A task takes a block with write_lock or read_lock, and indexes it "
                           "like an array", sz=14),
                kit.bullet("Measured: the load releases ind_blk **one cycle** before x_blk, "
                           "after filling both.  A task's blocks are released together, when "
                           "its job ends", sz=14)]),
            label(ids, L, 6.15, W, 0.3, "demos/scatter/stream/scatter_stream.cpp, the top.  "
                  "The graph is next.", sz=11),
            sldnum_ph(ids)]


def s_task_graph(ids):
    """Section 2's graph: three tasks, a stream in, a stream out."""
    y, h, bw, gap = 2.8, 1.0, 2.0, 1.4
    xs = [L + 1.3 + k * (bw + gap) for k in range(3)]
    tasks = [("load", PH_LOAD, "reads s_in: the job,\nn indices, n samples"),
             ("compute", PH_COMP, "the scatter,\nblock to block"),
             ("store", PH_STORE, "writes s_out: the job,\nthen y")]
    out = [title_ph(ids, "The Task Graph")]
    for x, (name, fill, sub_) in zip(xs, tasks):
        out.append(_task(ids, x, y, bw, h, name, fill, sz=15))
        out.append(textbox(ids, x - 0.3, y + h + 0.08, bw + 0.6, 0.6,
                           [para(t, sz=11, color=MUTED, align="ctr") for t in sub_.split("\n")]))
    for k in range(2):
        x1, x2 = xs[k] + bw, xs[k + 1]
        out += _pair(ids, x1 + (gap - 0.6) / 2, y - 0.75, 0.6, "ind, x" if k == 0 else "y",
                     VIOLET, h=0.22)
        out += [arrow(ids, x1, y + 0.32, x2, y + 0.32, VIOLET, lw=2.0),
                arrow(ids, x1, y + 0.72, x2, y + 0.72, TEAL, lw=1.5),
                label(ids, x1, y + 0.74, gap, 0.25, "job", sz=10, color=TEAL, b=True,
                      align="ctr")]
    out += [arrow(ids, L, y + h / 2, xs[0], y + h / 2, SLATE, lw=2.0),
            label(ids, L, y + h / 2 - 0.34, xs[0] - L, 0.3, "s_in", sz=12, color=SLATE, b=True,
                  align="ctr"),
            arrow(ids, xs[2] + bw, y + h / 2, xs[2] + bw + 1.2, y + h / 2, SLATE, lw=2.0),
            label(ids, xs[2] + bw, y + h / 2 - 0.34, 1.2, 0.3, "s_out", sz=12, color=SLATE,
                  b=True, align="ctr"),
            textbox(ids, L, 4.75, W, 1.3, [
                kit.bullet("**Three tasks**, joined by the ind, x and y pairs (violet), and two "
                           "small FIFOs that carry each **job** from task to task (teal)", sz=14,
                           spcBef=0),
                kit.bullet("**No memory yet**: one stream in, one stream out.  Section 3 puts "
                           "memory behind the load and the store", sz=14)]),
            label(ids, L, 6.15, W, 0.3, "demos/scatter/stream/: one header per task.", sz=11),
            sldnum_ph(ids)]
    return out


def s_task_graph_mem(ids):
    """For section 3: the seven tasks of scatter_pipe, memory behind them."""
    y, h, bw, gap = 2.85, 0.95, 1.38, 0.33
    names = [("control", SLATE, "builds the job"), ("read\nmover", "7F8FA6", None),
             ("load", PH_LOAD, None), ("compute", PH_COMP, None), ("store", PH_STORE, None),
             ("write\nmover", "7F8FA6", None), ("response", SLATE, "answers")]
    out = [title_ph(ids, "Five Tasks, and Two More")]
    xs = [L + k * (bw + gap) for k in range(len(names))]
    for x, (name, fill, sub) in zip(xs, names):
        lines = name.split("\n")
        paras = [para(t, sz=13, color=WHITE, b=True, align="ctr") for t in lines]
        if sub:
            paras.append(para(sub, sz=10, color=WHITE, align="ctr"))
        out.append(shape(ids, x, y, bw, h, fill=fill, line=None, prst="roundRect", adj=12000,
                         paras=paras))
    for k in range(len(names) - 1):
        x1, x2 = xs[k] + bw, xs[k + 1]
        if k in (2, 3):         # the ping-pong pairs
            out += _pair(ids, x1 + 0.03, y - 0.75, gap - 0.06, "ind, x" if k == 2 else "y",
                         VIOLET, h=0.22)
            out.append(arrow(ids, x1, y + h / 2, x2, y + h / 2, VIOLET, lw=2.0))
        else:
            out.append(arrow(ids, x1, y + h / 2, x2, y + h / 2, TEAL, lw=1.75))
    out += [arrow(ids, L - 0.45, y + h / 2, xs[0], y + h / 2, SLATE, lw=1.75),
            label(ids, L - 0.62, y + h / 2 - 0.32, 0.7, 0.3, "s_cmd", sz=10, color=SLATE),
            shape(ids, xs[1], y + h + 0.55, xs[5] + bw - xs[1], 0.42, fill=TEALTINT, line=TEAL,
                  lw=1.0, prst="roundRect", adj=20000,
                  paras=[para("memory: m_rd (ind, x), m_wr (y)", sz=12, color=TEXT,
                              align="ctr")]),
            arrow(ids, xs[1] + bw / 2, y + h + 0.55, xs[1] + bw / 2, y + h, TEAL, lw=1.5),
            arrow(ids, xs[5] + bw / 2, y + h, xs[5] + bw / 2, y + h + 0.55, TEAL, lw=1.5),
            textbox(ids, L, 4.85, W, 1.3, [
                kit.bullet("**Load, compute, store**: section 2's three tasks, and their "
                           "ping-pong pairs (violet).  Compute is unchanged", sz=14, spcBef=0),
                kit.bullet("A **read mover** and a **write mover** own the two ports: five tasks "
                           "on the data path", sz=14),
                kit.bullet("**Control** turns the command into read commands; **response** turns "
                           "the end of the write into the ScatterResp", sz=14)]),
            label(ids, L, 6.15, W, 0.3, "demos/scatter/pipe/: one header per task; teal "
                  "arrows are FIFOs.  The movers are Waveflow's framed reader and writer.",
                  sz=11),
            sldnum_ph(ids)]
    return out


LOAD_SRC = """
static void scatter_load(hls::stream<word_t>& s_in,
                         hls::stream<word_t>& job_out,
                         hls::stream_of_blocks<block_t>& ind_blk,
                         hls::stream_of_blocks<block_t>& x_blk) {
    ScatterJob job;
    job.read_stream<MEM_DW>(s_in);              // the job's header
    int n = (int)job.n;
    if (n > N_MAX) {                            // refused: drop its data
        job.status = ScatterStatus::N_TOO_LARGE;
    DRAIN: for (int i = 0; i < 2 * n; i++) {
#pragma HLS PIPELINE II=1
            s_in.read();
        }
        n = 0;  job.n = 0;
    }
    {
        hls::write_lock<block_t> ib(ind_blk);
    LOAD_IND: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            ib[i] = s_in.read();
        }
    }
    {
        hls::write_lock<block_t> xb(x_blk);
    LOAD_X: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            xb[i] = s_in.read();
        }
    }
    job.write_stream<MEM_DW>(job_out);          // blocks full: go
}"""

COMP_SRC = """
static void scatter_compute(hls::stream<word_t>& job_in,
                            hls::stream<word_t>& job_out,
                            hls::stream_of_blocks<block_t>& ind_blk,
                            hls::stream_of_blocks<block_t>& x_blk,
                            hls::stream_of_blocks<block_t>& y_blk) {
    ScatterJob job;
    job.read_stream<MEM_DW>(job_in);
    const int n = (int)job.n;
    bool bad = false;
    {
        hls::read_lock<block_t> ib(ind_blk);
        hls::read_lock<block_t> xb(x_blk);
        hls::write_lock<block_t> yb(y_blk);
    SCATTER: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            const word_t k = ib[i];
            if (k < (word_t)n) {
                yb[k] = xb[i];
            } else {
                bad = true;
            }
        }
    }
    if (bad) {
        job.status = ScatterStatus::BAD_INDEX;
    }
    job.write_stream<MEM_DW>(job_out);
}"""

STORE_SRC = """
static void scatter_store(hls::stream<word_t>& job_in,
                          hls::stream_of_blocks<block_t>& y_blk,
                          hls::stream<word_t>& s_out) {
    ScatterJob job;
    job.read_stream<MEM_DW>(job_in);
    const int n = (job.status == ScatterStatus::OK) ? (int)job.n : 0;
    job.n = n;
    job.write_stream<MEM_DW>(s_out);    // header: status, words to follow

    hls::read_lock<block_t> yb(y_blk);
STORE: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
        s_out.write(yb[i]);
    }
}"""


def _pipe_src(ids, name):
    return label(ids, L, 6.2, W, 0.3, f"demos/scatter/stream/{name}: the task as in the demo, "
                 "without its LOOP_TRIPCOUNT pragmas; long lines wrapped.", sz=11)


def s_load_code(ids):
    return [title_ph(ids, "The Load Task"),
            colour_code(ids, L, 1.7, 7.4, LOAD_SRC, sz=8, role=ROLE2),
            textbox(ids, 8.45, 1.75, 4.1, 4.3, [
                kit.bullet("Reads the **job's header** from s_in first: job_id and n (slide 43)",
                           sz=14, spcBef=0),
                kit.bullet("A job too big for a block is **refused**, but its 2n words are on the "
                           "stream anyway: the load reads and drops them", sz=14),
                kit.bullet("Section 1's two loops, each into a block it has **acquired**.  s_in "
                           "carries all of ind, then all of x: why ind needs a block", sz=14),
                kit.bullet("Passes the job on **after** both blocks are full (slide 44)",
                           sz=14)]),
            _pipe_src(ids, "scatter_load.h"), sldnum_ph(ids)]


def s_compute_code(ids):
    return [title_ph(ids, "The Compute Task"),
            colour_code(ids, L, 1.7, 7.4, COMP_SRC, sz=8.5, role=ROLE2),
            textbox(ids, 8.45, 1.75, 4.1, 4.3, [
                kit.bullet("Section 1's scatter loop, **block to block**: still II = 1", sz=14,
                           spcBef=0),
                kit.bullet("Two blocks read, one written, all three held for the loop", sz=14),
                kit.bullet("It can release ind and x only when it can also release y: that is "
                           "slide 28's stall", sz=14),
                kit.bullet("Marks a bad index in the job, for the store", sz=14)]),
            _pipe_src(ids, "scatter_compute.h"), sldnum_ph(ids)]


def s_store_code(ids):
    return [title_ph(ids, "The Store Task"),
            colour_code(ids, L, 1.7, 7.4, STORE_SRC, sz=9, role=ROLE2),
            textbox(ids, 8.45, 1.75, 4.1, 4.3, [
                kit.bullet("Writes the job's **header** first: its final status, and how many "
                           "words follow", sz=14, spcBef=0),
                kit.bullet("Then the y block, **in order**, one word a cycle", sz=14),
                kit.bullet("A refused job, or one with a bad index: the header alone, with "
                           "n = 0", sz=14)]),
            _pipe_src(ids, "scatter_store.h"), sldnum_ph(ids)]


# A practice pair, from the unit's homework: a block-reverse task, written from a skeleton.
REV_QTAG = "A block-reverse task"
REV_SKEL = """
static const int N = 1024;
typedef data_t block_t[N];

static void reverse( /* (a) the ports */ ) {
    {
        /* (b) the locks */

        /* (c) the body */
    }
}"""

REV_SYNTAX = """
hls::stream_of_blocks<T>& name   // a port

hls::read_lock<T>  b(name);  // a full block
hls::write_lock<T> b(name);  // an empty block
// b[i] reads or writes it; the block is
// released at the end of the lock's scope"""

REV_SOLN = """
static void reverse(hls::stream_of_blocks<block_t>& x_blk,   // (a)
                    hls::stream_of_blocks<block_t>& y_blk) {
    {
        hls::read_lock<block_t>  xb(x_blk);                 // (b)
        hls::write_lock<block_t> yb(y_blk);

    REV: for (int i = 0; i < N; i++) {                       // (c)
#pragma HLS PIPELINE II=1
            yb[i] = xb[N - 1 - i];
        }
    }                                     // both blocks released here
}"""

ROLE_REV = {"x_blk": VIOLET, "y_blk": VIOLET, "xb": PH_LOAD, "yb": PH_STORE}


def s_rev_practice(ids):
    return [title_ph(ids, "A Block-Reverse Task"), pill(ids, "PRACTICE"),
            label(ids, L, 1.7, W, 0.65, "A free-running task between two ping-pong pairs: it "
                  "takes a full block x, fills an empty block y with y[i] = x[N−1−i], and "
                  "releases both.  N is fixed; one call, one block.", sz=15, color=TEXT),
            colour_code(ids, L, 2.5, 6.0, REV_SKEL, sz=11, role=ROLE_REV),
            label(ids, 7.15, 2.45, 5.4, 0.3, "The syntax, for a block type T:", sz=12,
                  color=MUTED),
            colour_code(ids, 7.15, 2.8, 5.4, REV_SYNTAX, sz=10, role=ROLE_REV),
            textbox(ids, L, 4.95, W, 1.2, [
                part("(a)", "Write the parameter list: the task's input and its output", 15,
                     spcBef=0),
                part("(b)", "Write the locks", 15, spcBef=4),
                part("(c)", "Write the body, one word a cycle", 15, spcBef=4)]),
            homework(ids, REV_QTAG),
            sldnum_ph(ids)]


def s_rev_solution(ids):
    return [title_ph(ids, "A Block-Reverse Task"), pill(ids, "SOLUTION"),
            colour_code(ids, L, 1.75, 7.6, REV_SOLN, sz=10.5, role=ROLE_REV),
            textbox(ids, L, 4.35, 7.6, 1.75, [
                part("(a)", "Two ports of the **same** type.  The lock taken on each says which "
                            "is the input", 14, spcBef=0),
                part("(b)", "read_lock waits for a full block; write_lock for an empty one", 14,
                     spcBef=4),
                part("(c)", "One read of xb and one write of yb a cycle: !!II = 1!!, about N "
                            "cycles a block", 14, spcBef=4)]),
            errcard(ids, 8.65, 1.8, 3.9, 1.3, "Common error", [
                "Copying x into a local array, then reversing it.  The lock **is** the array: "
                "index it directly."], sz=13),
            card(ids, 8.65, 3.3, 3.9, 1.5, [
                para("**Compare homework Q2(a)**", sz=14, color=TEXT, spcAft=3),
                para("As one kernel, reverse takes about 2n: the load overlaps nothing.  As a "
                     "task between pairs, block k is reversed while k+1 loads: a block every "
                     "~N.", sz=13, color=TEXT)]),
            sldnum_ph(ids)]


def s_task_ii(ids):
    rows = [["", "A pipelined loop (units 7–8)", "A task pipeline (now)"],
            ["One unit of work", "an iteration", "a **job**: a whole block"],
            ["Latency", "cycles for one iteration", "one job alone: first input word to last "
                                                    "output word"],
            ["II", "cycles between iterations", "cycles between jobs, back to back"],
            ["Set by", "the slowest resource per iteration", "the **busiest task or port** "
                                                         "per job"]]
    return [title_ph(ids, "Task-Level Latency and II"),
            table(ids, L, 1.75, [2.4, 4.3, 5.1], rows, rowh=0.5, sz=14),
            card(ids, L, 4.4, 5.6, 0.95, [
                para("For tasks joined by blocks, stage k taking T_{k} cycles a job:", sz=13,
                     color=TEXT, spcAft=3),
                para("latency ≈ T_{1} + T_{2} + T_{3}      II = max(T_{1}, T_{2}, T_{3})", sz=15,
                     color=VIOLET, b=True)]),
            textbox(ids, 6.75, 4.4, 5.8, 1.0, [
                kit.bullet("A job passes every stage in turn: the times **add**", sz=14,
                           spcBef=0),
                kit.bullet("Each stage takes a new job once it is free: the slowest one "
                           "**paces** the rest (unit 9's rule)", sz=14)]),
            band(ids, "Overlapping jobs lowers the II, not the latency: one job still goes "
                      "through every stage.", y=5.55, h=0.6, sz=15),
            sldnum_ph(ids)]


def s_task_ii_measured(ids):
    R, jobs = M["stream_rows"], [7, 8, 9]
    t0 = R[jobs[0]]["in_first"] - 30
    colors = ["257DE0", "F47230", "00B894"]
    lanes = [("load", "in_first", "in_last"), ("compute", "cmp_first", "cmp_last"),
             ("store", "out_first", "out_last")]
    rows = []
    for name, a, b in lanes:
        spans = []
        for k, j in enumerate(jobs):
            r = R[j]
            fg = TEXT if colors[k] == "F2A600" else WHITE
            spans.append((r[a] - t0, r[b] - t0, f"job {j}", colors[k], fg))
        rows.append((name, spans))
    tmax = R[jobs[-1]]["out_last"] - t0 + 40
    x, y, w, lab_w, row_h, gap = L, 2.25, W, 1.2, 0.5, 0.14
    scale = (w - lab_w) / tmax
    X = lambda t: x + lab_w + (t - t0) * scale
    j8, j9 = R[8], R[9]
    lat = j8["latency"]
    ii = j9["in_first"] - j8["in_first"]
    out = [title_ph(ids, "The Scatter, Measured"),
           *gantt(ids, rows, tmax, [], x=x, y=y, w=w, lab_w=lab_w, row_h=row_h, gap=gap)[:-1]]
    # II: between two jobs' first words in, above the load lane
    ya = y - 0.25
    out += [arrow(ids, X(j8["in_first"]), ya, X(j9["in_first"]), ya, VIOLET, lw=1.5),
            arrow(ids, X(j9["in_first"]), ya, X(j8["in_first"]), ya, VIOLET, lw=1.5),
            label(ids, X(j8["in_first"]), ya - 0.36, X(j9["in_first"]) - X(j8["in_first"]), 0.3,
                  f"II = {ii:,}", sz=13, color=VIOLET, b=True, align="ctr")]
    # latency: job 8, first word in to last word out, below the store lane
    yl = y + 3 * (row_h + gap) + 0.12
    out += [arrow(ids, X(j8["in_first"]), yl, X(j8["out_last"]), yl, TEAL, lw=1.5),
            arrow(ids, X(j8["out_last"]), yl, X(j8["in_first"]), yl, TEAL, lw=1.5),
            label(ids, X(j8["in_first"]), yl + 0.04, X(j8["out_last"]) - X(j8["in_first"]), 0.3,
                  f"latency of job 8 = {lat:,}", sz=13, color=TEAL, b=True, align="ctr")]
    b = M["stream"]["busy"]
    out += [band(ids, f"Stages: load {b['load']:,}, compute {b['compute']}, store {b['store']}.  "
                      f"II = the load's **{ii:,}**; latency ≈ their sum, **{lat:,}**.", y=4.75,
                 h=0.62, sz=14),
            label(ids, L, 5.5, W, 0.6, "s_in carries 2n + 3 words a job, so the load paces the "
                  "pipeline, and compute and store sit idle half of each II.  A faster compute "
                  "would shorten the latency, not the II.", sz=14, color=TEXT),
            label(ids, L, 6.15, W, 0.3, S2_MEASURED + "  Jobs 7–9, n = 512; a few cycles "
                  "between stages are the handshakes.", sz=11),
            sldnum_ph(ids)]
    return out


IIQ = "Task-level latency and II"


def s_iiq_practice(ids):
    return [title_ph(ids, "Latency and II"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.7, W, 1.7, [
                para("A task pipeline, **load → compute → store**, joined by ping-pong blocks, "
                     "processes jobs of n 32-bit words in, n 32-bit words out.  The compute "
                     "needs the whole block before it starts, and takes **n / U** cycles with "
                     "the loop unrolled by U.  The input and output ports each carry **BW** bits "
                     "a cycle.", sz=15, color=TEXT)]),
            label(ids, L, 2.75, W, 0.4, "Find the latency of one job and the II, in terms of "
                  "n, when:", sz=15, color=TEXT),
            textbox(ids, L, 3.25, 6.0, 2.0, [
                part("(a)", "U = 1, BW = 32", 15, spcBef=0),
                part("(b)", "U = 1, BW = 64", 15, spcBef=4),
                part("(c)", "U = 2, BW = 64", 15, spcBef=4),
                part("(d)", "U = 4, BW = 64", 15, spcBef=4)]),
            textbox(ids, 6.9, 3.25, 5.65, 1.5, [
                part("(e)", "What did unrolling by 4 buy over unrolling by 2?", 15, spcBef=0)]),
            homework(ids, IIQ),
            sldnum_ph(ids)]


def s_iiq_solution(ids):
    rows = [["", "Load", "Compute", "Store", "Latency", "II"],
            ["(a) U 1, BW 32", "n", "n", "n", "3n", "n"],
            ["(b) U 1, BW 64", "n/2", "**n**", "n/2", "2n", "!!n!!: compute"],
            ["(c) U 2, BW 64", "n/2", "n/2", "n/2", "1.5n", "!!n/2!!"],
            ["(d) U 4, BW 64", "**n/2**", "n/4", "**n/2**", "1.25n", "!!n/2!!: I/O"]]
    return [title_ph(ids, "Latency and II"), pill(ids, "SOLUTION"),
            label(ids, L, 1.7, W, 0.4, "Load and store: 32n / BW cycles.  Compute: n / U.  "
                  "Latency = the sum; II = the largest.", sz=15, color=TEXT),
            table(ids, L, 2.2, [2.3, 1.2, 1.4, 1.2, 1.5, 2.2], lo.ctr(rows), rowh=0.45,
                  sz=14),
            textbox(ids, L, 4.65, 7.1, 1.4, [
                part("(e)", "Latency only: 1.5n → 1.25n.  The II stays n/2, set by the ports.  "
                            "Twice the compute hardware for no more jobs a second", 14,
                     spcBef=0)]),
            errcard(ids, 8.2, 4.6, 4.35, 1.3, "Common error", [
                "\"Unroll 4 is twice as fast as unroll 2.\"  Only while the compute is the "
                "busiest stage.  In (d) it is not."], sz=13),
            sldnum_ph(ids)]


def s_needs_job(ids):
    rows = [["Task", "Needs from the job"],
            ["load", "n; refuses a job too big"], ["compute", "n; sets status if an index is bad"],
            ["store", "status: how many words to send"], ["s_out", "job_id, status: which job, "
                                                                 "and how it went"]]
    return [title_ph(ids, "Every Task Needs the Job"),
            col(ids, L, 6.3, [
                "Each task works on a **different job**",
                ("-", "No task can be told about its job on the side: while the store writes "
                      "job k, the load is reading job k+2"),
                "So the job's **header** travels with it: from s_in, task to task, onto s_out",
                ("-", "Three words: job_id, status, n.  Section 3 adds where the data lives in "
                      "memory"),
                "Every job passes **every** task, even one that moves nothing",
                ("-", "Refused: n = 0.  Bad index: stored as 0 words.  Skipping a task would "
                      "put the ping-pong pairs out of step")],
                y=1.75, h=3.6, sz=16, sub=14),
            table(ids, 7.55, 1.85, [1.5, 3.5], rows, rowh=0.46, sz=14),
            band(ids, "Once tasks work on different jobs, a job's parameters must travel with its "
                      "data.", y=5.45, h=0.6, sz=16),
            sldnum_ph(ids)]


def s_csim_trap(ids):
    return [title_ph(ids, "A C-Simulation Trap"),
            col(ids, L, 6.4, [
                "First version: the load sent the job **first**, then filled its blocks",
                ("-", "RTL: correct.  C simulation: job 1 right, every later job mostly zeros"),
                "Vitis's C model of stream_of_blocks hands a block to the reader at the writer's "
                "**acquire**; its release does nothing",
                ("-", "Right for a DATAFLOW region, where the writer finishes before the reader "
                      "runs.  Free-running tasks are threads"),
                "Fix: pass the job on only **after** the blocks are full"],
                y=1.75, h=4.0, sz=16, sub=14),
            card(ids, 7.5, 1.85, 5.05, 1.15, [
                para("**The descriptor becomes \"your blocks are ready\".**", sz=14, color=TEXT,
                     spcAft=3),
                para("It costs the hardware nothing: the compute could not start on an unfilled "
                     "block anyway.", sz=13, color=TEXT)]),
            errcard(ids, 7.5, 3.2, 5.05, 1.45, "The lesson", [
                "C simulation and RTL can disagree **both ways**.  A passing C simulation is not "
                "proof of the hardware, nor a failing one of a bug.  XSI is the check."], sz=13),
            label(ids, L, 6.15, W, 0.3, "Details: docs › Demos › Scatter › Tasks and "
                  "descriptor, and demos/scatter/README.md.", sz=11),
            sldnum_ph(ids)]


def s_blocks_practice(ids):
    return [title_ph(ids, "Blocks or Streams?"), pill(ids, "PRACTICE"),
            label(ids, L, 1.7, W, 0.4, "The scatter uses three ping-pong pairs: ind, x, y.",
                  sz=15, color=TEXT),
            textbox(ids, L, 2.25, W, 3.6, [
                part("(a)", "Could **x** be a FIFO instead of a block?  What would it save, and "
                            "what would it tie together?", 15, spcBef=0),
                part("(b)", "If s_in carried ind and x **interleaved**, ind[0], x[0], ind[1], "
                            "x[1], …, which pairs could become FIFOs?", 15),
                part("(c)", "For the **scatter-add**, y[ind[i]] += x[i], with repeated "
                            "indices, does any of your answers change?", 15)]),
            homework(ids, "Blocks or streams"),
            sldnum_ph(ids)]


def s_blocks_solution(ids):
    return [title_ph(ids, "Blocks or Streams?"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, 7.2, 4.4, [
                part("(a)", "Yes: x is read in order, x[i] with ind[i].  It saves two blocks of "
                            "BRAM.  But the compute now runs **in step with s_in**, and a stall "
                            "after it, like slide 28's, stops the input.  And the job must now "
                            "go **before** x (section 4)", 15,
                     spcBef=0),
                part("(b)", "**ind and x** both: each pair arrives together.  Only y must be a "
                            "block (homework Q2(d))", 15),
                part("(c)", "No: y is still written in any order, so still a block, and the "
                            "store still waits for the last write.  What changes is the "
                            "**compute**: a read-modify-write, beyond this unit", 15)]),
            errcard(ids, 8.25, 1.75, 4.3, 1.25, "Common error", [
                "\"x must be a block because ind is.\"  Each channel is decided by its own "
                "write and read order."], sz=13),
            sldnum_ph(ids)]


def s_s2_next(ids):
    st, p = M["stream"], M["pipe"]
    return [title_ph(ids, "Where We Are Going"),
            col(ids, L, W, [
                "Three tasks on streams, joined by ping-pong pairs",
                ("-", f"Measured: a job every **{st['period']:,}** cycles, set by s_in; latency "
                      f"{st['latency']:,}"),
                "Section 3: **memory in the pipeline**",
                ("-", "A read mover in front of the load, a write mover after the store: five "
                      "tasks"),
                ("-", f"The job's header rides through the movers; the read port sets the pace, "
                      f"a job every {p['period']:,}"),
                "Section 4: deadlock"],
                y=1.75, h=3.5, sz=18, sub=15),
            band(ids, "A ping-pong pair lets two tasks overlap; it cannot make the slower one "
                      "faster.", y=5.45, h=0.6, sz=16),
            sldnum_ph(ids)]


# ============================================================ section 3 ======
PIPE_MEASURED = ("Measured: demos/scatter, scatter_pipe under XSI, 100 MHz.  The testbench memory "
                 "answers in a cycle.")
MOVER, MOVERTINT = "7F8FA6", "ECEFF3"
#: scatter_pipe's streams: the framed ones between tasks and movers teal, the pairs violet.
ROLE3 = {**{t: TEAL for t in ("cmd_in", "rd_cmd", "rd_data", "wr_data", "wr_done", "resp_out",
                              "desc_out", "desc_in")},
         **{t: VIOLET for t in ("ind_blk", "x_blk", "y_blk")},
         **{t: SLATE for t in ("m_rd",)}}


def _chain(ids, x, y, items, h=0.62, gap=0.42):
    """A row of boxes joined by arrows: items = [(text, width, fill, text colour, arrow colour)],
    the arrow colour being the one into the next box."""
    out, cx = [], x
    for k, (txt, w, fill, fg, acol) in enumerate(items):
        out.append(shape(ids, cx, y, w, h, fill=fill, line=None, prst="roundRect", adj=15000,
                         paras=[para(t, sz=12, color=fg, b=True, align="ctr")
                                for t in txt.split("\n")]))
        if k < len(items) - 1:
            out.append(arrow(ids, cx + w, y + h / 2, cx + w + gap, y + h / 2, acol, lw=1.75))
        cx += w + gap
    return out


def s_s3_where(ids):
    mem = ("memory", 1.15, TEALTINT, TEXT, SLATE)
    tasks = [("load", 1.15, PH_LOAD, WHITE, VIOLET), ("compute", 1.3, PH_COMP, WHITE, VIOLET),
             ("store", 1.15, PH_STORE, WHITE, SLATE)]
    a = [mem] + tasks + [("memory", 1.15, TEALTINT, TEXT, SLATE)]
    b = ([mem, ("read\nmover", 1.15, MOVER, WHITE, TEAL)] + tasks[:2] +
         [("store", 1.15, PH_STORE, WHITE, TEAL), ("write\nmover", 1.15, MOVER, WHITE, SLATE),
          ("memory", 1.15, TEALTINT, TEXT, SLATE)])
    return [title_ph(ids, "Where Does the Data Come From?"),
            label(ids, L, 1.7, W, 0.4, "Section 2 read s_in and wrote s_out.  In a real "
                  "accelerator, ind and x are in memory, and y must go back there.", sz=16,
                  color=TEXT),
            label(ids, L, 2.3, W, 0.3, "**Option A**: the load and the store own the memory "
                  "ports themselves", sz=14, color=TEXT),
            *_chain(ids, L + 0.3, 2.7, a, gap=0.55),
            label(ids, L, 3.65, W, 0.3, "**Option B**: data movers own the ports; the load and "
                  "the store still see only streams", sz=14, color=TEXT),
            *_chain(ids, L + 0.3, 4.05, b, gap=0.32),
            band(ids, "Option A is section 2's pattern with memory in place of the streams.  "
                      "Option B adds two tasks.  Why would we?", y=5.2, h=0.6, sz=15),
            label(ids, L, 6.0, W, 0.3, "Violet arrows: ping-pong pairs.  Slate: an m_axi port.  "
                  "Teal: a stream.", sz=11),
            sldnum_ph(ids)]


DIRECT_SRC = """
static void scatter_load(const word_t* m_rd,          // owns the read port
                         hls::stream<word_t>& cmd_in,
                         hls::stream<word_t>& job_out,
                         hls::stream_of_blocks<block_t>& ind_blk,
                         hls::stream_of_blocks<block_t>& x_blk) {
    ScatterCmd cmd;
    cmd.read_stream<MEM_DW>(cmd_in);
    const int n = (int)cmd.n;                         // (refusal as before)
    {
        hls::write_lock<block_t> ib(ind_blk);
    LOAD_IND: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            ib[i] = m_rd[cmd.ind_addr + i];            // a burst read
        }
    }
    {
        hls::write_lock<block_t> xb(x_blk);
    LOAD_X: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            xb[i] = m_rd[cmd.x_addr + i];
        }
    }
    /* ... pass the job on, as in section 2 */
}

// in the top:
#pragma HLS INTERFACE m_axi port=m_rd offset=off bundle=gmem0
#pragma HLS stable variable=m_rd"""


def s_direct(ids):
    return [title_ph(ids, "Option A: The Load Owns the Port"),
            colour_code(ids, L, 1.7, 7.4, DIRECT_SRC, sz=8.5, role={**ROLE3, "m_rd": SLATE}),
            textbox(ids, 8.45, 1.75, 4.1, 4.3, [
                kit.bullet("Section 2's load, with s_in.read() replaced by **reads of memory**",
                           sz=14, spcBef=0),
                kit.bullet("Vitis's textbook load–compute–store: m_axi **only** in the load and "
                           "the store", sz=14),
                kit.bullet("Allowed on a task if the pointer is **stable** with **offset=off**, "
                           "and **one task owns each port** (unit 9)", sz=14),
                kit.bullet("Here the load owns the read port and the store the write port: "
                           "**if that is all you need, stop here**", sz=14)]),
            label(ids, L, 6.2, W, 0.3, "A sketch: the demo does not build Option A.", sz=11),
            sldnum_ph(ids)]


def s_why_movers(ids):
    rows = [["When", "Option A: the task owns m_axi", "Option B: a data mover"],
            ["Several tasks need one port", "you write the arbiter", "the mover merges their "
                                                                   "commands"],
            ["The bus or its width changes", "every task that touches it changes",
             "only the mover changes"],
            ["m_axi inside a free-running task", "fragile: unit 9's RTL deadlocks",
             "one small task, tested once"],
            ["When is y in memory?", "the store must find out", "the mover's **completion** "
                                                               "says so"],
            ["Testing a kernel", "needs a bus model", "needs only streams"]]
    return [title_ph(ids, "Why Data Movers Anyway?"),
            label(ids, L, 1.7, W, 0.4, "Unit 9's reasons, again: a mover is a small task that "
                  "**owns a port** and talks to everyone else in **streams**.", sz=15,
                  color=TEXT),
            table(ids, L, 2.25, [3.4, 4.1, 4.3], rows, rowh=0.46, sz=14),
            band(ids, "Movers cost two tasks and some FIFOs.  They buy modularity, and one place "
                      "for the bus to live.", y=5.3, h=0.6, sz=15),
            sldnum_ph(ids)]


def s_general(ids):
    rows = [["", "Command", "Data", "Completion carries"],
            ["Waveflow's movers", "MemRCmd, MemWCmd", "a stream", "the job, echoed (in-band)"],
            ["AMD AXI DataMover", "address, length, **tag**", "AXI4-Stream", "the **tag**"],
            ["AXI DMA, scatter-gather", "descriptors in memory", "AXI4-Stream",
             "status written into the descriptor"],
            ["NVMe SSD", "submission entry, **command ID**", "buffers in memory",
             "a completion entry with the **command ID**"],
            ["Network card", "descriptor rings", "packet buffers", "descriptor write-back"]]
    return [title_ph(ids, "Not Just Waveflow"),
            table(ids, L, 1.75, [3.0, 3.3, 2.2, 3.3], rows, rowh=0.46, sz=13),
            card(ids, L, 4.7, W, 0.8, [
                para("**Decoupled access/execute** (J. E. Smith, 1982): an access unit and an "
                     "execute unit, joined only by queues.  Load–compute–store with movers is that "
                     "idea.", sz=14, color=TEXT)], anchor="ctr"),
            label(ids, L, 5.65, W, 0.55, "What is Waveflow's: the message formats, and carrying "
                  "the job **through** the mover.  The command–data–completion shape, and a tag "
                  "that names the job, are everywhere.", sz=14, color=TEXT),
            sldnum_ph(ids)]


def s_who_knows(ids):
    ctl = ("control", 1.25, SLATE, WHITE, TEAL)
    rm = ("read\nmover", 1.25, MOVER, WHITE, TEAL)
    ld = ("load", 1.25, PH_LOAD, WHITE, TEAL)
    xs = L + 0.2
    out = [title_ph(ids, "How Does the Job Reach the Load?"),
           col(ids, L, W, [
               "Section 2's load read the job **and** its data from s_in",
               ("-", "Now the read must be **requested** before any data comes: someone else "
                     "must send the mover its commands, the **control** task"),
               "So how does the **job** reach the load?"],
               y=1.65, h=1.4, sz=16, sub=14),
           label(ids, xs, 3.05, 5.6, 0.3, "**Side-band**: the job goes around the mover", sz=13,
                 color=TEXT),
           *_chain(ids, xs, 3.45, [ctl, rm, ld], gap=0.5),
           arrow(ids, xs + 1.25 / 2, 3.45 + 0.62, xs + 2 * 1.75 + 1.25 / 2, 3.45 + 0.62, TEAL,
                 lw=1.5, dash=True),
           label(ids, xs + 1.0, 4.12, 3.0, 0.3, "job FIFO", sz=11, color=TEAL, b=True,
                 align="ctr"),
           label(ids, 6.9, 3.05, 5.6, 0.3, "**In-band**: the mover carries the job", sz=13,
                 color=TEXT),
           *_chain(ids, 6.9, 3.45, [ctl, rm, ld], gap=0.5),
           label(ids, 6.9, 4.12, 5.5, 0.3, "[ MemRCmd | job | MemRCmd ]  →  [ job | ind | x ]",
                 sz=11, color=TEAL, b=True, align="ctr"),
           textbox(ids, L, 4.55, W, 0.9, [
               kit.bullet("Both rely on the mover keeping **order**: job k's data comes back "
                          "before job k+1's", sz=14, spcBef=0),
               kit.bullet("Waveflow's movers are in-band (**fwd_bursts**); AXI DataMover is "
                          "side-band, with a **tag** to check", sz=14)]),
           band(ids, "In-band, the load's input looks exactly like section 2's s_in: "
                     "[ job | ind | x ].", y=5.55, h=0.58, sz=15),
           sldnum_ph(ids)]
    return out


def s_desc_path(ids):
    rows = [["From", "To", "How the job travels"],
            ["control", "read mover", "framed behind the first MemRCmd: \"relay 1 burst\""],
            ["read mover", "load", "relayed unread, **ahead of ind**"],
            ["load", "compute", "on a FIFO, once the ind and x blocks are full (section 2)"],
            ["compute", "store", "on a FIFO, once the y block is full, with its status"],
            ["store", "write mover", "framed behind the MemWCmd, ahead of y"],
            ["write mover", "response", "held across the write; **echoed after the last B**"]]
    return [title_ph(ids, "The Job's Path"),
            table(ids, L, 1.75, [2.2, 2.2, 7.4], rows, rowh=0.44, sz=14),
            card(ids, L, 5.0, W, 0.8, [
                para("The movers never parse it: they count bursts by their **last** bit and pass "
                     "them on.  ScatterDesc is four words: job_id, status, n and **y_addr**, "
                     "the one field section 2 did not need.", sz=14, color=TEXT)]),
            label(ids, L, 6.15, W, 0.3, "Details: docs › Demos › Scatter › Tasks and descriptor.",
                  sz=11),
            sldnum_ph(ids)]


def s_done_in_memory(ids):
    return [title_ph(ids, "Done Means in Memory"),
            col(ids, L, 6.4, [
                "The store finishes when it has handed y to the write mover",
                ("-", "y is **not in memory yet**: it is in FIFOs and on the bus"),
                "The write mover holds the job while it writes",
                ("-", "and echoes it only after the memory's **last write response** (B)"),
                "The **response** task turns that echo into the ScatterResp",
                ("-", "the same response section 1 sent: the host cannot tell the designs "
                      "apart")],
                y=1.75, h=3.6, sz=16, sub=14),
            card(ids, 7.45, 1.85, 5.1, 1.2, [
                para("**A completion that names its job**", sz=14, color=TEXT, spcAft=3),
                para("Section 1's MemComplete said only \"a write finished\".  With jobs "
                     "overlapping, the response must say **which**.", sz=13, color=TEXT)]),
            card(ids, 7.45, 3.25, 5.1, 0.95, fill=TEALTINT, paras=[
                para("**The same as NVMe**", sz=14, color=TEXT, spcAft=3),
                para("A completion entry carries the command ID it answers.", sz=13,
                     color=TEXT)]),
            band(ids, "The store is free for the next job while this one's writes are still "
                      "in flight.", y=5.45, h=0.6, sz=15),
            sldnum_ph(ids)]


CONTROL_SRC = """
static void scatter_control(hls::stream<word_t>& cmd_in,
                            hls::stream<frame_t>& rd_cmd) {
    ScatterCmd cmd;
    cmd.read_stream<MEM_DW>(cmd_in);
    const bool ok = (cmd.n <= N_MAX);

    ScatterDesc d;                              // the job, for every later task
    d.job_id = cmd.job_id;
    d.status = ok ? ScatterStatus::OK : ScatterStatus::N_TOO_LARGE;
    d.n = ok ? (int)cmd.n : 0;                  // refused: read and store nothing
    d.y_addr = cmd.y_addr;

    MemRCmd rc;
    rc.addr = cmd.ind_addr;                     // read ind, after relaying the job
    rc.len = d.n;
    rc.fwd_bursts = 1;
    rc.write_framed_stream<MEM_DW>(rd_cmd);
    d.write_framed_stream<MEM_DW>(rd_cmd);
    rc.addr = cmd.x_addr;                       // then x, relaying nothing
    rc.fwd_bursts = 0;
    rc.write_framed_stream<MEM_DW>(rd_cmd);
}"""


def s_control_code(ids):
    return [title_ph(ids, "The Control Task"),
            colour_code(ids, L, 1.7, 7.4, CONTROL_SRC, sz=9.5, role=ROLE3),
            textbox(ids, 8.45, 1.75, 4.1, 4.3, [
                kit.bullet("The only task that sees the **ScatterCmd**, and the one that "
                           "refuses a job too big", sz=14, spcBef=0),
                kit.bullet("Builds the job's descriptor, then frames it between the two read "
                           "commands", sz=14),
                kit.bullet("The read mover relays the job, then reads ind, then x: the load sees "
                           "[ job | ind | x ]", sz=14),
                kit.bullet("Owns no port.  Free as soon as the commands are queued, so the next "
                           "job's reads wait only for the mover", sz=14)]),
            label(ids, L, 6.2, W, 0.3, "demos/scatter/pipe/scatter_control.h, as in the demo; comments "
                  "shortened.",
                  sz=11),
            sldnum_ph(ids)]


def s_what_changed(ids):
    rows = [["Task", "Section 2: on streams", "Section 3: with movers"],
            ["load: the job", "job.read_stream(s_in)", "d.read_framed_stream(rd_data)"],
            ["load: a word", "s_in.read()", "read_boundary_word(rd_data, last)"],
            ["compute", "", "**unchanged**"],
            ["store: the job", "job.write_stream(s_out)", "MemWCmd(y_addr, n), then the job, on "
                                                          "wr_data"],
            ["store: a word", "s_out.write(yb[i])", "write_boundary_word(wr_data, yb[i], last)"],
            ["new", "", "control, response, two movers"]]
    return [title_ph(ids, "What Changed"),
            table(ids, L, 1.75, [2.3, 4.2, 5.3], rows, rowh=0.46, sz=14),
            band(ids, "The three tasks barely change: the memory lives in the movers, and the job "
                      "rides with the data.", y=5.2, h=0.6, sz=15),
            label(ids, L, 6.0, W, 0.3, "demos/scatter/stream/ against demos/scatter/pipe/; the "
                  "framed words carry a last bit, so a mover can count bursts.", sz=11),
            sldnum_ph(ids)]


def s_s3_measured(ids):
    st, p = M["stream"], M["pipe"]
    sy = M["synth"]
    lat = M["iso_lat"]
    bp, bs = p["busy"], st["busy"]
    rows = [["n = 512", "scatter_stream", "scatter_pipe"],
            ["II, back to back", f"{st['period']:,}", f"!!{p['period']:,}!!"],
            ["latency, one job alone", f"{lat['stream']:,}", f"{lat['pipe']:,}"],
            ["busy: load / compute / store", f"{bs['load']:,} / {bs['compute']} / {bs['store']}",
             f"{bp['load']:,} / {bp['compute']} / {bp['store']}"],
            ["busy: read port / write port", "", f"**{bp['read port']:,}** / {bp['write port']}"],
            ["tasks; BRAM", f"3; {sy['stream']['bram']}", f"7; {sy['pipe']['bram']}"],
            ["FF, LUT", f"{sy['stream']['ff']:,}, {sy['stream']['lut']:,}",
             f"{sy['pipe']['ff']:,}, {sy['pipe']['lut']:,}"]]
    return [title_ph(ids, "Memory in the Pipeline, Measured"),
            table(ids, L, 1.7, [3.6, 3.0, 3.0], lo.ctr(rows), rowh=0.44, sz=13),
            textbox(ids, 10.45, 1.75, 2.1, 3.2, [
                para("The **read port** now sets the II: ind and x share it, 2n words in "
                     "16-word bursts, one extra cycle each", sz=13, color=TEXT)]),
            band(ids, f"Movers cost a few percent: II {st['period']:,} → {p['period']:,}, latency "
                      f"{lat['stream']:,} → {lat['pipe']:,}.  The read port is the new "
                      "bottleneck.", y=5.0, h=0.62, sz=15),
            label(ids, L, 5.75, W, 0.3, "The stream's II is its input, 2n + 3 words on s_in; the "
                  "memory design's is the same 2n words, plus the bursts' overhead.", sz=13,
                  color=TEXT),
            label(ids, L, 6.2, W, 0.3, "Measured: demos/scatter, scatter_stream and scatter_pipe "
                  "under XSI, 100 MHz.  Latency: first word in to last word "
                  "out (for scatter_pipe, to the last write response).", sz=11),
            sldnum_ph(ids)]


# Two hands-on practice pairs, from the unit's homework: the commands of a histogram pipeline,
# and the timing of two jobs through the movers.
HCMDQ = "Commands for a histogram pipeline"

HIST_STRUCTS = """
struct HistCmd {                 // from the host
    ap_uint<64> data_addr;       // the samples: a BYTE address
    ap_uint<64> cnt_addr;        // the counts: a BYTE address
    ap_uint<32> ndata;           // how many 32-bit samples
    ap_uint<16> nbins;           // how many 32-bit counts
    ap_uint<16> job_id;
};

struct MemRCmd {                 // the read mover's command
    ap_uint<32> addr;            // a 32-bit WORD offset
    ap_uint<32> len;             // words to read
    ap_uint<32> fwd_bursts;      // bursts to relay first
};
// MemWCmd: the same three fields, for the write mover"""


def s_hcmd_practice(ids):
    return [title_ph(ids, "Commands for a Histogram"), pill(ids, "PRACTICE"),
            colour_code(ids, L, 1.7, 6.6, HIST_STRUCTS, sz=10, role={}),
            textbox(ids, 7.65, 1.75, 4.9, 4.3, [
                para("A histogram pipeline built like scatter_pipe: control, read mover, load, "
                     "compute, store, write mover, response, the job carried **in-band**.",
                     sz=14, color=TEXT, spcAft=6),
                part("(a)", "Write the descriptor, **HistDesc**: which fields do the later "
                            "tasks need?  Which can they do without?", 14, spcBef=0),
                part("(b)", "Fill in the control task's **MemRCmd**.  What does it send on "
                            "rd_cmd, in order?", 14),
                part("(c)", "Fill in the store's **MemWCmd**.  What does it send on wr_data "
                            "before the counts?", 14)]),
            homework(ids, HCMDQ),
            sldnum_ph(ids)]


HIST_SOLN = """
struct HistDesc {                // (a) what the later tasks need
    ap_uint<16> job_id;          //   the response
    ap_uint<16> nbins;           //   compute and store
    ap_uint<32> ndata;           //   the load: how many samples
    ap_uint<32> cnt_word;        //   the store: where the counts go
};                               //   data_addr: only the control needs it

d.job_id = cmd.job_id;    d.nbins = cmd.nbins;
d.ndata = cmd.ndata;      d.cnt_word = cmd.cnt_addr >> 2;   // bytes -> words

MemRCmd rc;                      // (b) the control task
rc.addr = cmd.data_addr >> 2;    //   bytes -> 32-bit words
rc.len = cmd.ndata;
rc.fwd_bursts = 1;               //   relay one burst: the descriptor
rc.write_framed_stream<32>(rd_cmd);
d.write_framed_stream<32>(rd_cmd);

MemWCmd wc;                      // (c) the store task
wc.addr = d.cnt_word;  wc.len = d.nbins;  wc.fwd_bursts = 1;
wc.write_framed_stream<32>(wr_data);
d.write_framed_stream<32>(wr_data);       // echoed after the last B
/* then the nbins counts */"""


def s_hcmd_solution(ids):
    return [title_ph(ids, "Commands for a Histogram"), pill(ids, "SOLUTION"),
            colour_code(ids, L, 1.7, 7.6, HIST_SOLN, sz=9.5,
                        role={"rd_cmd": TEAL, "wr_data": TEAL}),
            textbox(ids, 8.6, 1.75, 3.95, 2.5, [
                kit.bullet("**data_addr** is used once, by the control task, to read the "
                           "samples: it need not go forward", sz=13, spcBef=0),
                kit.bullet("Every **address** becomes a word offset: >> 2 for 32-bit words",
                           sz=13),
                kit.bullet("**fwd_bursts = 1**: the descriptor is one framed burst, ahead of the "
                           "data", sz=13)]),
            errcard(ids, 8.6, 4.4, 3.95, 1.2, "Common error", [
                "Passing the byte address to the mover.  It reads four times too far into "
                "memory, and no error says so."], sz=12),
            sldnum_ph(ids)]


TIMEQ = "Timing a job through the movers"


def s_time_practice(ids):
    return [title_ph(ids, "Timing Two Jobs"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.65, 6.6, 4.5, [
                para("scatter_pipe's tasks.  Two jobs of **n = 100** words arrive at t = 0.",
                     sz=14, color=TEXT, spcAft=4),
                kit.bullet("**Control**: 5 cycles per job to send its read command and "
                           "descriptor", sz=13),
                kit.bullet("**Read mover**: one command at a time.  It sends a request once it has "
                           "the command and has finished the last job's data.  The first word "
                           "returns **20 cycles** after the request, then one a cycle", sz=13),
                kit.bullet("**Load**: fills its ping-pong buffer as words arrive, and releases "
                           "it with the last", sz=13),
                kit.bullet("**Compute** and **store**: n cycles each, once input and output "
                           "buffers allow", sz=13),
                kit.bullet("The memory acknowledges the last write **10 cycles** after the "
                           "store's last word; the response goes out then", sz=13)]),
            textbox(ids, 7.65, 1.7, 4.9, 4.4, [
                part("(a)", "When does job 0's first word reach the load?  When is its "
                            "buffer full?", 14, spcBef=0),
                part("(b)", "When do its compute and store run?  When does its response go "
                            "out?", 14),
                part("(c)", "When does the mover request job 1, and when is job 1's response "
                            "sent?", 14),
                part("(d)", "What is the II, and what sets it?", 14),
                part("(e)", "Let the mover send job 1's request as soon as it has it, while job "
                            "0's data still streams.  What changes?", 14)]),
            homework(ids, TIMEQ),
            sldnum_ph(ids)]


def _time_schedule(outstanding=False, n=100, ctl=5, lat=20, ack=10):
    """The practice's rules, for two jobs.  Returns per job its events."""
    jobs, rd_free, cmp_free, st_free = [], 0, 0, 0
    for k in range(2):
        c_end = ctl * (k + 1)
        req = c_end if outstanding or k == 0 else max(c_end, rd_free)
        first = max(req + lat, rd_free)
        full = first + n
        rd_free = full
        c0 = max(full, cmp_free)
        cmp_free = c0 + n
        s0 = max(cmp_free, st_free)
        st_free = s0 + n
        jobs.append({"ctl": (c_end - ctl, c_end), "req": req, "first": first, "full": full,
                     "cmp": (c0, c0 + n), "st": (s0, s0 + n), "resp": s0 + n + ack})
    return jobs


def s_time_solution(ids):
    J = _time_schedule()
    E = _time_schedule(outstanding=True)
    cols = ["257DE0", "F47230"]
    gray = ("E6E6E6", MUTED)
    rows = [("control", [(j["ctl"][0], j["ctl"][1], "", cols[k], WHITE) for k, j in
                         enumerate(J)]),
            ("read mover", [x for k, j in enumerate(J) for x in
                            ((j["req"], j["first"], "wait", *gray),
                             (j["first"], j["full"], f"job {k}", cols[k], WHITE))]),
            ("compute", [(j["cmp"][0], j["cmp"][1], f"job {k}", cols[k], WHITE)
                         for k, j in enumerate(J)]),
            ("store", [x for k, j in enumerate(J) for x in
                       ((j["st"][0], j["st"][1], f"job {k}", cols[k], WHITE),
                        (j["st"][1], j["resp"], "", *gray))])]
    j0, j1 = J
    ticks = [0, j0["first"], j0["full"], j1["full"], j0["resp"], j1["resp"]]
    ii = j1["full"] - j0["full"]
    return [title_ph(ids, "Timing Two Jobs"), pill(ids, "SOLUTION"),
            *gantt(ids, rows, j1["resp"] + 10, ticks, x=L, y=1.75, w=W, lab_w=1.5,
                   row_h=0.38, gap=0.1),
            textbox(ids, L, 3.95, 7.3, 2.3, [
                part("(a)", f"Request at {j0['req']}; first word at **{j0['first']}**; buffer "
                            f"full at **{j0['full']}**", 13, spcBef=0),
                part("(b)", f"Compute [{j0['cmp'][0]}, {j0['cmp'][1]}], store [{j0['st'][0]}, "
                            f"{j0['st'][1]}], response at **{j0['resp']}**", 13, spcBef=3),
                part("(c)", f"Requested at **{j1['req']}**, when the mover is free; response at "
                            f"**{j1['resp']}**", 13, spcBef=3),
                part("(d)", f"!!{ii}!!: the read mover, 20 cycles of latency plus n words, "
                            "never overlapped", 13, spcBef=3)]),
            card(ids, 8.25, 3.95, 4.3, 1.6, [
                para("**(e) Outstanding requests**", sz=13, color=TEXT, spcAft=3),
                para(f"Job 1's request goes out at {E[1]['req']}; its first word follows job "
                     f"0's last, at {E[1]['first']}.  Response at {E[1]['resp']}.  II "
                     f"!!{E[1]['full'] - E[0]['full']}!!: the latency is hidden, and every "
                     "stage is now n.  Unit 9's outstanding transactions.", sz=12,
                     color=TEXT)]),
            sldnum_ph(ids)]


def s_demo_pipe(ids):
    return kit._demo(ids, "The Demo: Scatter with Memory", "Demos › Scatter",
                     ["cd demos/scatter",
                      "python scatter_pipe.py",
                      "python scatter_pipe.py --through verify_csim"],
                     ["Seven tasks: control, two movers, load, compute, store, response",
                      "Every word of memory and every response checked against NumPy",
                      "The same nine jobs as scatter_seq and scatter_stream",
                      "results/pipe/: timing tables, compare.png, the ping-pong waveforms"],
                     ("scatter_pipe: section 2's three tasks with Waveflow's framed movers, the "
                      "job carried in-band.",
                      "Build scatter_seq first: compare.png draws the two side by side."))


def s_s3_next(ids):
    return [title_ph(ids, "Where We Are Going"),
            col(ids, L, W, [
                "Section 2's three tasks, now with memory behind them",
                ("-", "Two movers own the ports; the job rides through them; the response says "
                      "which job is in memory"),
                "Seven tasks and their FIFOs, all running at once",
                ("-", "Every task blocks on a read or a write that someone else must satisfy"),
                "Section 4: **deadlock**",
                ("-", "A FIFO too shallow for a header, a job that skips a task, a token that "
                      "never comes")],
                y=1.75, h=3.6, sz=18, sub=15),
            band(ids, "With blocking streams, a mistake is a hang, not a wrong answer.", y=5.45,
                 h=0.6, sz=16),
            sldnum_ph(ids)]


# ============================================================ section 4 ======
GRAPH_FILL, GRAPH_LINE = TINT, VIOLET


def _node(ids, x, y, name, w=1.2, h=0.55, fill=None, fg=TEXT, sz=13):
    return shape(ids, x, y, w, h, fill=fill or GRAPH_FILL, line=GRAPH_LINE, lw=1.0,
                 prst="roundRect", adj=15000,
                 paras=[para(t, sz=sz, color=fg, b=True, align="ctr") for t in name.split("\n")])


def _fifo(ids, x, y, name, w=1.2, h=0.45, sz=11):
    return shape(ids, x, y, w, h, fill=TEALTINT, line=TEAL, lw=1.0,
                 paras=[para(name, sz=sz, color=TEXT, align="ctr")])


MEAN_SRC = """
static const int N = 512;

void split(hls::stream<int>& x_in, hls::stream<int>& to_mean,
           hls::stream<int>& to_sub) {
    for (int i = 0; i < N; i++) {
        int x = x_in.read();
        to_mean.write(x);
        to_sub.write(x);              // the bypass: a FIFO of depth 2
    }
}

void mean(hls::stream<int>& in, hls::stream<int>& m_out) {
    int acc = 0;
    for (int i = 0; i < N; i++)
        acc += in.read();
    m_out.write(acc / N);             // only after all N samples
}

void subtract(hls::stream<int>& m_in, hls::stream<int>& x_in,
              hls::stream<int>& y_out) {
    int m = m_in.read();              // first, the mean
    for (int i = 0; i < N; i++)
        y_out.write(x_in.read() - m);
}"""

ROLE_MEAN = {"to_mean": TEAL, "to_sub": AMBER, "m_out": VIOLET, "m_in": VIOLET}


def _mean_graph(ids, x0=7.35, y0=2.3, wait=False):
    """split, mean, subtract and the bypass FIFO; with *wait*, the cycle of waits instead."""
    sx, mx, ux = x0, x0 + 2.0, x0 + 4.0
    out = [_node(ids, sx, y0 + 0.8, "split"), _node(ids, mx, y0, "mean"),
           _node(ids, ux, y0 + 0.8, "subtract"),
           _fifo(ids, mx, y0 + 1.65, "bypass, depth 2")]
    out += [arrow(ids, sx + 1.2, y0 + 0.95, mx, y0 + 0.3, TEAL, lw=1.75),
            arrow(ids, mx + 1.2, y0 + 0.3, ux, y0 + 0.95, VIOLET, lw=1.75),
            label(ids, mx + 1.25, y0 + 0.1, 0.5, 0.3, "m", sz=12, color=VIOLET, b=True),
            arrow(ids, sx + 1.2, y0 + 1.2, mx, y0 + 1.87, AMBER, lw=1.75),
            arrow(ids, mx + 1.2, y0 + 1.87, ux, y0 + 1.2, AMBER, lw=1.75),
            label(ids, sx + 1.3, y0 + 0.4, 0.4, 0.3, "x", sz=12, color=TEAL, b=True)]
    return out


def s_mean_kernel(ids):
    return [title_ph(ids, "Subtract the Mean"),
            colour_code(ids, L, 1.65, 6.3, MEAN_SRC, sz=8.5, role=ROLE_MEAN),
            label(ids, 7.35, 1.7, 5.2, 0.6, "y[i] = x[i] − mean(x): homework Q2(b), as three "
                  "tasks", sz=14, color=TEXT),
            *_mean_graph(ids),
            textbox(ids, 7.35, 4.6, 5.2, 1.5, [
                kit.bullet("**mean** can emit m only after all N samples", sz=14, spcBef=0),
                kit.bullet("**subtract** needs m before its first output", sz=14),
                kit.bullet("Every task is correct on its own", sz=14)]),
            sldnum_ph(ids)]


def s_mean_hangs(ids):
    rows = [["Step", "split", "mean", "subtract"],
            ["1", "x[0] to both", "adds x[0]", "waits for m"],
            ["2", "x[1] to both: bypass **full**", "adds x[1]", "waits for m"],
            ["3", "x[2] to mean, then ^^blocked^^ on the bypass", "adds x[2]; waits for x[3]",
             "waits for m"]]
    tx, ty = 8.15, 2.05
    sp, su, me = (tx, ty), (tx + 3.2, ty), (tx + 1.6, ty + 1.9)
    out = [title_ph(ids, "It Hangs"),
           table(ids, L, 1.8, [0.6, 3.1, 1.85, 1.3], rows, rowh=[0.42, 0.42, 0.42, 0.62], sz=12),
           _node(ids, *sp, "split", fill=kit.AMBERTINT),
           _node(ids, *su, "subtract", fill=kit.AMBERTINT),
           _node(ids, *me, "mean", fill=kit.AMBERTINT),
           arrow(ids, sp[0] + 1.2, sp[1] + 0.27, su[0], su[1] + 0.27, AMBER, lw=2.0),
           label(ids, sp[0] + 1.1, sp[1] - 0.33, 2.2, 0.3, "bypass full", sz=11, color=AMBER,
                 b=True, align="ctr"),
           arrow(ids, su[0] + 0.5, su[1] + 0.55, me[0] + 1.0, me[1], AMBER, lw=2.0),
           label(ids, su[0] + 0.55, su[1] + 0.95, 1.6, 0.3, "no m yet", sz=11, color=AMBER,
                 b=True),
           arrow(ids, me[0] + 0.2, me[1], sp[0] + 0.7, sp[1] + 0.55, AMBER, lw=2.0),
           label(ids, sp[0] - 0.55, sp[1] + 0.95, 1.6, 0.3, "no x[3]", sz=11, color=AMBER,
                 b=True, align="r"),
           label(ids, tx - 0.2, ty + 2.6, 4.6, 0.3, "Arrows: \"waits for\"", sz=11,
                 align="ctr"),
           band(ids, "Every task waits for another.  Nothing moves, and nothing reports an "
                     "error: a **deadlock**.", y=5.45, h=0.6, sz=16),
           sldnum_ph(ids)]
    return out


def s_mean_testing(ids):
    return [title_ph(ids, "Why Testing Misses It"),
            col(ids, L, 6.6, [
                "It depends on n",
                ("-", "N ≤ 3 works: mean has every sample before split blocks.  N = 512 hangs"),
                "C simulation passes",
                ("-", "In Vitis's C model an hls::stream has **no depth limit**: the bypass "
                      "holds all N, and nothing ever blocks"),
                "The RTL hangs",
                ("-", "No error and no wrong answer: the outputs just stop"),
                ("-", "Our XSI testbenches run to a cycle limit, and report a hang as missing "
                      "output words")],
                y=1.75, h=4.0, sz=16, sub=14),
            errcard(ids, 7.75, 1.85, 4.8, 1.2, "So", [
                "Test with the **largest** job, in **RTL**.  A passing C simulation says "
                "nothing about deadlock."], sz=14),
            card(ids, 7.75, 3.25, 4.8, 1.15, [
                para("**Section 2's C-sim trap, reversed**", sz=14, color=TEXT, spcAft=3),
                para("There, C simulation failed and the RTL was right.  Here, C simulation "
                     "passes and the RTL hangs.", sz=13, color=TEXT)]),
            sldnum_ph(ids)]


def s_mean_fix(ids):
    x1, x2, y0 = L, 6.9, 2.35
    out = [title_ph(ids, "Two Fixes"),
           label(ids, x1, 1.7, 5.6, 0.35, "**1. A bypass that holds a whole job**", sz=15,
                 color=TEXT),
           lo.code(ids, x1, 2.1, 5.6, "hls_thread_local hls::stream<int, N> to_sub;", sz=11),
           textbox(ids, x1, 2.75, 5.6, 1.4, [
               kit.bullet("Same three tasks; the bypass now holds all N while mean adds", sz=13,
                          spcBef=0),
               kit.bullet("Costs a FIFO of N words: a BRAM", sz=13)]),
           label(ids, x2, 1.7, 5.65, 0.35, "**2. Buffer x in a block: no cycle at all**",
                 sz=15, color=TEXT),
           _node(ids, x2, y0, "load + sum", w=1.6, fill=PH_TINT[PH_LOAD]),
           _node(ids, x2 + 3.0, y0, "subtract", w=1.6, fill=PH_TINT[PH_COMP]),
           arrow(ids, x2 + 1.6, y0 + 0.18, x2 + 3.0, y0 + 0.18, VIOLET, lw=1.75),
           label(ids, x2 + 1.6, y0 - 0.3, 1.4, 0.3, "x block", sz=11, color=VIOLET, b=True,
                 align="ctr"),
           arrow(ids, x2 + 1.6, y0 + 0.42, x2 + 3.0, y0 + 0.42, TEAL, lw=1.5),
           label(ids, x2 + 1.6, y0 + 0.45, 1.4, 0.3, "m, after", sz=11, color=TEAL, b=True,
                 align="ctr"),
           textbox(ids, x2, 3.2, 5.65, 1.2, [
               kit.bullet("The load sums as x arrives, then sends m once the block is full: "
                          "Q2(b)'s answer, with section 2's pattern", sz=13, spcBef=0),
               kit.bullet("A chain: nothing splits, nothing rejoins", sz=13)]),
           band(ids, "Where paths split and rejoin, the shorter path must hold everything the "
                     "longer one holds back before its first output.", y=5.0, h=0.75, sz=15),
           sldnum_ph(ids)]
    return out


def s_why_cycles(ids):
    return [title_ph(ids, "When Can Tasks Deadlock?"),
            col(ids, L, 6.9, [
                "A task blocks for one of two reasons",
                ("-", "An **empty input**: it waits for the task upstream"),
                ("-", "A **full output**: it waits for the task downstream"),
                "A deadlock is a **cycle of waits**",
                "One channel cannot be both empty and full",
                ("-", "Two tasks cannot block each other across one channel"),
                "So a deadlock needs a cycle in the **undirected** graph of channels"],
                y=1.75, h=4.0, sz=16, sub=14),
            card(ids, 8.0, 1.85, 4.55, 1.2, [
                para("**No cycle, no deadlock**", sz=15, color=TEXT, spcAft=3),
                para("A chain or a tree of tasks, one channel per edge, cannot deadlock, at "
                     "any FIFO depth.", sz=13, color=TEXT)]),
            errcard(ids, 8.0, 3.25, 4.55, 1.15, "But", [
                "A cycle is **necessary**, not sufficient.  Each one has to be checked."],
                sz=13),
            band(ids, "Draw the graph, ignore the arrows, and look for loops.", y=5.55, h=0.6,
                 sz=16),
            sldnum_ph(ids)]


def _mini(ids, x, y, kind):
    """A small graph of one shape of cycle, about 3.5 wide."""
    out = []
    if kind == "reconverge":
        out += [_node(ids, x, y + 0.45, "A", w=0.7, h=0.45), _node(ids, x + 1.4, y, "B", w=0.7,
                                                                    h=0.45),
                _node(ids, x + 1.4, y + 0.9, "C", w=0.7, h=0.45),
                _node(ids, x + 2.8, y + 0.45, "D", w=0.7, h=0.45),
                arrow(ids, x + 0.7, y + 0.6, x + 1.4, y + 0.22, TEAL, lw=1.5),
                arrow(ids, x + 0.7, y + 0.8, x + 1.4, y + 1.12, TEAL, lw=1.5),
                arrow(ids, x + 2.1, y + 0.22, x + 2.8, y + 0.6, TEAL, lw=1.5),
                arrow(ids, x + 2.1, y + 1.12, x + 2.8, y + 0.8, TEAL, lw=1.5)]
    elif kind == "feedback":
        out += [_node(ids, x + 0.3, y + 0.45, "P", w=0.7, h=0.45),
                _node(ids, x + 2.4, y + 0.45, "C", w=0.7, h=0.45),
                arrow(ids, x + 1.0, y + 0.57, x + 2.4, y + 0.57, TEAL, lw=1.5),
                arrow(ids, x + 2.4, y + 0.78, x + 1.0, y + 0.78, AMBER, lw=1.5),
                label(ids, x + 1.0, y + 0.2, 1.4, 0.3, "data", sz=10, align="ctr"),
                label(ids, x + 1.0, y + 0.85, 1.4, 0.3, "credits", sz=10, color=AMBER,
                      align="ctr")]
    else:                                   # parallel channels
        out += [_node(ids, x + 0.3, y + 0.45, "A", w=0.7, h=0.45),
                _node(ids, x + 2.4, y + 0.45, "B", w=0.7, h=0.45),
                arrow(ids, x + 1.0, y + 0.57, x + 2.4, y + 0.57, TEAL, lw=1.5),
                arrow(ids, x + 1.0, y + 0.78, x + 2.4, y + 0.78, VIOLET, lw=1.5),
                label(ids, x + 1.0, y + 0.2, 1.4, 0.3, "data", sz=10, align="ctr"),
                label(ids, x + 1.0, y + 0.85, 1.4, 0.3, "header", sz=10, color=VIOLET,
                      align="ctr")]
    return out


def s_cycle_shapes(ids):
    cols = [("Reconvergence", "reconverge", "Paths split and rejoin: subtract the mean"),
            ("Feedback", "feedback", "A path back upstream: credits, completions, a "
                                     "response the host waits on"),
            ("Parallel channels", "parallel", "Two channels between the same two tasks: data "
                                              "and its header")]
    out = [title_ph(ids, "Three Shapes of Cycle")]
    for k, (name, kind, text) in enumerate(cols):
        x = L + k * 4.0
        out += [label(ids, x, 1.75, 3.7, 0.35, f"**{name}**", sz=15, color=TEXT, align="ctr"),
                *_mini(ids, x + 0.1, 2.3, kind),
                label(ids, x, 3.85, 3.7, 0.9, text, sz=13, color=TEXT, align="ctr")]
    out += [band(ids, "The third is the easiest to miss: the task graph looks like a straight "
                      "line.", y=5.3, h=0.6, sz=15),
            sldnum_ph(ids)]
    return out


def s_scatter_parallel(ids):
    x0, y0 = L + 0.3, 2.05
    return [title_ph(ids, "Parallel Channels in the Scatter"),
            _node(ids, x0, y0 + 0.3, "load", w=1.4, fill=PH_LOAD, fg=WHITE),
            _node(ids, x0 + 3.4, y0 + 0.3, "compute", w=1.4, fill=PH_COMP, fg=WHITE),
            arrow(ids, x0 + 1.4, y0 + 0.42, x0 + 3.4, y0 + 0.42, VIOLET, lw=1.75),
            label(ids, x0 + 1.4, y0 + 0.08, 2.0, 0.3, "ind, x blocks", sz=11, color=VIOLET,
                  b=True, align="ctr"),
            arrow(ids, x0 + 1.4, y0 + 0.7, x0 + 3.4, y0 + 0.7, TEAL, lw=1.5),
            label(ids, x0 + 1.4, y0 + 0.75, 2.0, 0.3, "job, after", sz=11, color=TEAL, b=True,
                  align="ctr"),
            textbox(ids, L, 3.4, 5.4, 1.9, [
                kit.bullet("The load sends the job **after** the blocks; the compute reads it "
                           "**before** them", sz=14, spcBef=0),
                kit.bullet("Safe only because a block holds a **whole job**: the load never "
                           "waits on the compute before it sends the job", sz=14)]),
            card(ids, 6.65, 1.85, 5.9, 2.3, fill=kit.AMBERTINT, paras=[
                para("^^Now make x a FIFO^^ (Blocks or Streams, (a))", sz=14, spcAft=4),
                para("The load streams x into a FIFO of depth 2, then sends the job.  The "
                     "compute waits for the job before reading any x.", sz=13, color=TEXT,
                     spcAft=4),
                para("Deadlock as soon as n > 2.  **Fix**: send the job **before** x.", sz=13,
                     color=TEXT)]),
            label(ids, 6.65, 4.3, 5.9, 0.9, "The rule at work again: on the x path the job is "
                  "held back behind n words, so that path must hold n, or the job must go "
                  "first.", sz=13, color=TEXT),
            band(ids, "Parallel channels need the same order at both ends, or room for a whole "
                      "job between them.", y=5.45, h=0.6, sz=15),
            sldnum_ph(ids)]


def s_starvation(ids):
    return [title_ph(ids, "Starvation: A Token Never Comes"),
            col(ids, L, 6.6, [
                "A hang needs **no cycle** at all",
                ("-", "A writes n words; B reads n + 1.  B waits forever"),
                "In the scatter: a **refused** job",
                ("-", "If the load skipped it, writing no blocks and no job, the compute would "
                      "wait for blocks that never come"),
                ("-", "Or pair the next job with the wrong blocks: wrong answers, then a hang"),
                "Why every job passes every task, with n = 0 (slide 43)"],
                y=1.75, h=4.0, sz=16, sub=14),
            card(ids, 7.75, 1.85, 4.8, 1.4, [
                para("**Count the tokens**", sz=15, color=TEXT, spcAft=3),
                para("On every channel, per job, both ends must agree: the same number of "
                     "words, blocks and headers, for **every kind** of job, refused ones "
                     "included.", sz=13, color=TEXT)]),
            band(ids, "From outside, starvation and deadlock look the same: nothing moves.",
                 y=5.45, h=0.6, sz=16),
            sldnum_ph(ids)]


def s_checklist(ids):
    rows = [["", "Capacity deadlock", "Starvation"],
            ["What it is", "a cycle of tasks, each waiting on the next",
             "a task waiting for a token never sent"],
            ["Needs", "a cycle in the undirected graph", "nothing: even a chain"],
            ["Check", "at each cycle: can the shorter path hold what the longer holds back?  "
                      "Same order on parallel channels?",
             "every channel: the same tokens per job at both ends, for every kind of job"],
            ["Caught by", "RTL with the largest job (not C simulation)",
             "every kind of job, in C simulation or RTL"]]
    return [title_ph(ids, "A Checklist"),
            table(ids, L, 1.75, [2.0, 5.0, 4.8], rows, rowh=[0.45, 0.55, 0.45, 0.8, 0.55],
                  sz=13),
            band(ids, "Blocking streams make results depend only on order, never on timing.  "
                      "The price is that a mistake hangs.", y=5.1, h=0.7, sz=15),
            sldnum_ph(ids)]


# The practice: a host that sends every command before reading any response, walked through.
HSQ = "A host and a server"

HS_SRC = """
void host(hls::stream<int>& cmd, hls::stream<int>& resp, int njobs) {
    int sum = 0;
    for (int k = 0; k < njobs; k++)
        cmd.write(k);                  // send every command first
    for (int k = 0; k < njobs; k++)
        sum += resp.read();            // then collect the responses
}

void server(hls::stream<int>& cmd, hls::stream<int>& resp) {
    int k = cmd.read();                // free-running: once per command
    resp.write(k * k);
}

// cmd and resp: FIFOs of depth 2"""

ROLE_HS = {"cmd": TEAL, "resp": VIOLET}


def s_hs_practice(ids):
    return [title_ph(ids, "A Host and a Server"), pill(ids, "PRACTICE"),
            colour_code(ids, L, 1.7, 6.9, HS_SRC, sz=10.5, role=ROLE_HS),
            textbox(ids, 7.95, 1.75, 4.6, 4.3, [
                para("A read blocks while its FIFO is empty; a write, while it is full.",
                     sz=13, color=TEXT, spcAft=4),
                part("(a)", "Draw the undirected graph.  Is there a cycle?", 14, spcBef=0),
                part("(b)", "Walk through njobs = 3: what each task does, and what is in each "
                            "FIFO, until both finish", 14, spcBef=5),
                part("(c)", "Walk through njobs = 8.  Where does each task stop, and what is it "
                            "waiting for?", 14, spcBef=5),
                part("(d)", "For which njobs does it deadlock, in terms of the two depths?", 14,
                     spcBef=5),
                part("(e)", "Fix it: once in the host, once in the FIFOs.  Which works for any "
                            "njobs?", 14, spcBef=5)]),
            homework(ids, HSQ),
            sldnum_ph(ids)]


def s_hs_walk(ids):
    b = [["Step", "host", "cmd", "server", "resp"],
         ["1", "sends c0, c1", "c0 c1", "", ""],
         ["2", "sends c2", "c2", "answers c0, c1", "r0 r1"],
         ["3", "done sending", "", "reads c2; ^^blocked^^", "r0 r1"],
         ["4", "reads r0", "", "writes r2", "r1 r2"],
         ["5", "reads r1, r2: !!done!!", "", "waits for a command", ""]]
    c = [["Step", "host", "cmd", "server", "resp"],
         ["1–2", "sends c0, c1, c2", "", "answers c0, c1", "r0 r1"],
         ["3", "", "", "reads c2; ^^blocked^^", "r0 r1"],
         ["4", "sends c3, c4", "c3 c4", "^^blocked^^", "r0 r1"],
         ["5", "^^blocked^^ on c5", "c3 c4", "^^blocked^^", "r0 r1"]]
    cw = [0.55, 1.85, 0.7, 1.75, 0.65]
    return [title_ph(ids, "A Host and a Server"), pill(ids, "SOLUTION"),
            label(ids, L, 1.65, 6.3, 0.35, "**(b) njobs = 3: it finishes**", sz=14, color=TEXT),
            table(ids, L, 2.05, cw, b, rowh=0.4, sz=11),
            label(ids, 6.6, 1.65, 5.95, 0.35, "**(c) njobs = 8: it deadlocks**", sz=14,
                  color=TEXT),
            table(ids, 6.6, 2.05, [0.55, 1.55, 0.7, 1.75, 0.65], c, rowh=0.4, sz=11),
            textbox(ids, 6.6, 4.25, 5.95, 1.2, [
                para("The host waits for room in **cmd**: only the server can make it.  The "
                     "server waits for room in **resp**: only the host can make it, and it will "
                     "not read until every command is sent.", sz=13, color=TEXT)]),
            label(ids, L, 4.6, 5.6, 0.8, "In (b) the server blocks at step 3 too, but the host "
                  "is about to read, so it drains.", sz=13, color=TEXT),
            band(ids, "Each step: what happens until something blocks.  The exact interleaving "
                      "does not change where it stops.", y=5.55, h=0.6, sz=14),
            sldnum_ph(ids)]


def s_hs_solution(ids):
    return [title_ph(ids, "A Host and a Server"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, 7.3, 4.4, [
                part("(a)", "Two channels between two tasks, one each way: a **feedback** cycle",
                     14, spcBef=0),
                part("(d)", "The host can get as far ahead as the loop holds: 2 in cmd, 1 held "
                            "by the server, 2 in resp.  !!njobs ≥ 6!! deadlocks: njobs > "
                            "depth(cmd) + depth(resp) + 1", 14),
                part("(e)", "**Host**: read responses as you go, never more than 5 ahead.  "
                            "Works for **any** njobs", 14),
                kit.cont("**FIFOs**: make one at least njobs deep.  Works only up to that size: "
                         "it moves the threshold", 14, spcBef=6)]),
            errcard(ids, 8.35, 1.75, 4.2, 1.25, "Common error", [
                "\"It passed C simulation.\"  The C model's streams are unbounded: the host "
                "sends everything, and nothing blocks."], sz=12),
            card(ids, 8.35, 3.2, 4.2, 1.3, [
                para("**Unit 9's situation**", sz=14, color=TEXT, spcAft=3),
                para("A host that pushes every job into the command queue before reading the "
                     "completion queue is exactly this design.", sz=13, color=TEXT)]),
            sldnum_ph(ids)]


def s_unit_summary(ids):
    u, st, p = M["util"][512], M["stream"], M["pipe"]
    rows = [["Section", "Design", "A job every (n = 512)", "The idea"],
            ["1. The sequential kernel", "scatter_seq", f"{u['span']:,}",
             "one task, one phase at a time: every resource idle most of the job"],
            ["2. Tasks on streams", "scatter_stream", f"{st['period']:,}",
             "load, compute, store as tasks; ping-pong blocks; II = the busiest stage"],
            ["3. Memory in the pipeline", "scatter_pipe", f"{p['period']:,}",
             "data movers own the ports; the job rides with its data"],
            ["4. Deadlock", "", "", "look for cycles; count the tokens"]]
    return [title_ph(ids, "Summary"),
            table(ids, L, 1.75, [3.0, 2.0, 2.2, 4.6], lo.ctr(rows), rowh=0.55, sz=13),
            band(ids, "Split a job into tasks, join them with blocks, find the busiest stage, "
                      "and keep every job in every task.", y=5.0, h=0.7, sz=15),
            sldnum_ph(ids)]


# --------------------------------------------------------------------- plan ---
PLAN = [
    ("old", 1, None), ("old", 2, s_objectives), ("new", s_outline(0)),
    # section 1: the sequential kernel
    ("new", s_where_left), ("new", s_scatter_example), ("new", s_why_block),
    ("new", s_scatter_format), ("new", s_seq_kernel), ("new", s_seq_load),
    ("new", s_seq_store), ("new", s_seq_job), ("new", s_seq_busy), ("new", s_seq_b2b),
    ("new", s_why_not_faster),
    ("new", s_avg_practice), ("new", s_avg_solution),
    ("new", s_phases_practice), ("new", s_phases_solution),
    ("new", s_demo), ("new", s_where_going),
    # section 2: load, compute and store as tasks
    ("new", s_outline(1)),
    ("new", s_three_tasks), ("new", s_stream_or_block),
    ("new", s_pingpong), ("new", s_ownership), ("new", s_pp_hardware),
    ("new", s_pp_signals), ("new", s_pp_stall),
    ("new", s_ppt_practice), ("new", s_ppt_solution), ("new", s_ring),
    ("new", s_sob), ("new", s_task_graph),
    ("new", s_load_code), ("new", s_compute_code), ("new", s_store_code),
    ("new", s_rev_practice), ("new", s_rev_solution),
    ("new", s_task_ii), ("new", s_task_ii_measured),
    ("new", s_iiq_practice), ("new", s_iiq_solution),
    ("new", s_needs_job), ("new", s_csim_trap),
    ("new", s_blocks_practice), ("new", s_blocks_solution),
    ("new", s_s2_next),
    # section 3: memory in the pipeline
    ("new", s_outline(2)),
    ("new", s_s3_where), ("new", s_direct), ("new", s_why_movers), ("new", s_general),
    ("new", s_task_graph_mem), ("new", s_who_knows), ("new", s_desc_path),
    ("new", s_done_in_memory), ("new", s_control_code), ("new", s_what_changed),
    ("new", s_s3_measured),
    ("new", s_hcmd_practice), ("new", s_hcmd_solution),
    ("new", s_time_practice), ("new", s_time_solution),
    ("new", s_demo_pipe), ("new", s_s3_next),
    # section 4: deadlock
    ("new", s_outline(3)),
    ("new", s_mean_kernel), ("new", s_mean_hangs), ("new", s_mean_testing), ("new", s_mean_fix),
    ("new", s_why_cycles), ("new", s_cycle_shapes), ("new", s_scatter_parallel),
    ("new", s_starvation), ("new", s_checklist),
    ("new", s_hs_practice), ("new", s_hs_walk), ("new", s_hs_solution),
    ("new", s_unit_summary),
]
EXPECTED = {1: "Unit 9", 2: "Learning Objectives"}


def main():
    global M
    args = _parse_args()
    if not args.no_refresh_figs:
        refresh_figs(args.figs)
    M = _load_measurements()
    build = (args.work / "unpacked").resolve()
    slides = build / "ppt" / "slides"
    kit.BUILD, kit.SLIDES = build, slides
    lo.BUILD, lo.SLIDES, lo.FIGS = build, slides, args.figs.resolve()
    lo.FIG_DIRS["u9"] = ROOT / "units/unit09_sharedmem/figs"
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

    # 1. structure: every new slide duplicates the objectives slide, which has only its layout
    # relationship; every template slide but the title and that one is dropped.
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

    # 2. content
    for name, fn in jobs:
        lo.write(name, fn(Ids()))
    kit.fix(old[1], "<a:t>Unit 9 </a:t>", f"<a:t>{UNIT} </a:t>")
    kit.fix(old[1], "<a:t>Kernels and Shared Memory</a:t>", f"<a:t>{TITLE}</a:t>")

    # 3. pack
    print(kit.sh([sys.executable, "clean.py", str(build)], cwd=scripts).strip())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    kit.pack(args.out)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
