"""Build unit 10's slide deck, taskpipelining.pptx, in the style of unit 9 -- section 1 only.

WHAT THIS IS
------------
A builder, like tools/build_sharedmem_slides.py, whose drawing kit it uses
(tools/build_fifo_slides.py, tools/build_loopopt_slides.py).  It starts from unit 9's deck as
committed (TEMPLATE_COMMIT), keeps only its title slide, retitled, and builds the rest.  The
plan is plans/unit10_slides_outline.md: six sections, of which this builds section 1, the
sequential kernel, and the outline slide that names the other five.

The running example is the scatter, y[ind[i]] = x[i], from demos/scatter.  Every cycle count is
measured there: scatter_seq under XSI (results/seq/timing_isolated.json and
timing_totals.json) and scatter_pipe (results/pipe/timing_back_to_back.json).  The code on the
slides is demos/scatter/seq/scatter_seq.cpp, with long lines wrapped.  The two figures are the
demo's own, copied into units/unit10_taskpipelining/figs/ when the demo has been built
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
    row = next(r for r in iso["rows"] if r["n"] == 512 and r["status"] == "OK")
    c = row["cmd_last"]
    ev = {k: v - c for k, v in row.items()
          if isinstance(v, int) and k.endswith(("_first", "_last", "_req", "_bresp"))}
    util = {u["n"]: u for u in iso["utilization"]}
    return {"ev": ev, "util": util, "spans": {u["n"]: u["span"] for u in iso["utilization"]},
            "b2b": tot["back_to_back_total"], "iso_sum": tot["isolated_sum"],
            "njobs": len(tot["isolated_spans"]), "pipe": pipe["steady_state"]}


M = None          # set in main(): the measurements


def refresh_figs(figs: Path):
    """The demo's figures, copied in under the names the slides use."""
    figs.mkdir(parents=True, exist_ok=True)
    for src, name in ((DEMO / "results/seq/timeline.png", "scatter_seq_timeline.png"),
                      (DEMO / "results/pipe/compare.png", "scatter_compare.png")):
        if src.exists():
            shutil.copyfile(src, figs / name)
        elif not (figs / name).exists():
            raise SystemExit(f"missing {src}: build demos/scatter first (scatter_seq.py, "
                             "then scatter_pipe.py)")


#: The demo figures' phase colours, so a Gantt drawn here matches them: load, compute, store.
PH_LOAD, PH_COMP, PH_STORE = "257DE0", "F47230", "00B894"

MEASURED = ("Measured: demos/scatter, scatter_seq under XSI, 100 MHz; cycles from the "
            "command's last word.  The testbench memory answers in a cycle.")


def measured_note(ids, extra="", y=6.2):
    return label(ids, L, y, W, 0.32, MEASURED + extra, sz=11)


# --------------------------------------------------------------- outline ---
SECTIONS = ["The Sequential Kernel", "Load, Compute and Store as Tasks", "Overlapping Jobs",
            "The Descriptor Travels with the Data", "Balancing and Deadlock", "Scatter-Add"]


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
            ["Predict its throughput",
             "Find the period from the busiest port or stage, and tell it apart from latency"],
            ["Keep a job's data together",
             "Carry one descriptor per job through every task, in front of its data"],
            ["Balance it, and avoid deadlock",
             "Move the bottleneck, size the FIFOs, and see why a lost token hangs the design"],
            ["Pipeline a read-modify-write",
             "Bring a scatter-add, y[ind[i]] += x[i], to one element per cycle"]]
    return [title_ph(ids, "Learning Objectives"),
            table(ids, 1.0, 1.75, [3.7, 7.6], rows, rowh=0.56, sz=14),
            label(ids, 1.0, 5.85, 11.0, 0.4,
                  "Unit 9's data movers, transactions and hls::task are used throughout.  "
                  "Units 7–8's loop pipelining returns in the last section.", sz=12),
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
_TOKEN = re.compile(r"\b(" + "|".join(sorted(ROLE, key=len, reverse=True)) + r")\b")


def colour_code(ids, x, y, w, src, sz=9.0, inset=0.14):
    """A code box whose role tokens are bold and coloured, as unit 9's."""
    lines = src.strip("\n").split("\n")
    paras = []
    for ln in lines:
        runs, pos = [], 0
        for m in _TOKEN.finditer(ln):
            if m.start() > pos:
                runs.append(kit.run(ln[pos:m.start()], sz=sz, color=TEXT, font="code"))
            runs.append(kit.run(m.group(0), sz=sz, color=ROLE[m.group(0)], b=True, font="code"))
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


# A practice pair on round numbers stated in the problem: the sequential kernel's job.
PR = dict(L=20, B=30, rsp=10, n=512, jobs=10)


def _pr():
    n, Lr = PR["n"], PR["L"]
    read = 2 * (Lr + n)
    write = n + PR["B"]
    job = read + n + write + PR["rsp"]
    period = max(read, n, write)
    return dict(read=read, comp=n, write=write, job=job, period=period,
                serial=PR["jobs"] * job, piped=job + (PR["jobs"] - 1) * period,
                job0=job - n, piped0=(job - n) + (PR["jobs"] - 1) * period)


def s_pr_practice(ids):
    return [title_ph(ids, "Where the Time Goes"), pill(ids, "PRACTICE"),
            textbox(ids, L, 1.75, W, 4.5, [
                para(f"A scatter kernel like scatter_seq, with n = {PR['n']}.  Each read's first "
                     f"word comes L = {PR['L']} cycles after its command, then one a cycle; the "
                     "two reads (ind, then x) take turns on the one read port.  The scatter "
                     f"takes n cycles.  The store sends n words, the last B comes {PR['B']} "
                     f"cycles after the last word, and the response {PR['rsp']} after that.  "
                     "Ignore everything else.", sz=16, color=TEXT, spcAft=8),
                part("(a)", f"How long is one job?  And {PR['jobs']} jobs back to back?", 16),
                part("(b)", "What share of a job is each resource busy: the read port, the "
                            "compute, the write port (first word to last B)?", 16),
                part("(c)", "Load, compute and store become tasks, and the jobs overlap.  What is "
                            f"the period, and what sets it?  How long do {PR['jobs']} jobs "
                            "take now?", 16),
                part("(d)", "Instead, the scatter is made to take no time at all.  Redo (a).  "
                            "Does it change (c)?", 16)]),
            sldnum_ph(ids)]


def s_pr_solution(ids):
    p = _pr()
    n, Lr, j = PR["n"], PR["L"], PR["jobs"]
    rd, cp, wr = (PH_LOAD, WHITE), (PH_COMP, WHITE), (PH_STORE, WHITE)
    jobs = 3
    ser, ovl_r, ovl_c, ovl_w = [], [], [], []
    for k in range(jobs):
        t = k * p["job"]
        ser += [(t, t + p["read"], "load", *rd),
                (t + p["read"], t + p["read"] + n, "scatter", *cp),
                (t + p["read"] + n, t + p["job"], "store", *wr)]
        u = k * p["period"]
        ovl_r.append((u, u + p["read"], f"job {k + 1}", *rd))
        ovl_c.append((u + p["read"], u + p["read"] + n, "", *cp))
        ovl_w.append((u + p["read"] + n, u + p["job"], "", *wr))
    tmax = jobs * p["job"]
    return [title_ph(ids, "Where the Time Goes"), pill(ids, "SOLUTION"),
            textbox(ids, L, 1.7, W, 2.4, [
                part("(a)", f"Two reads 2 × ({Lr} + {n}) = {p['read']}, scatter {n}, store "
                            f"{n} + {PR['B']}, respond {PR['rsp']}: !!{p['job']:,}!!.  {j} jobs: "
                            f"!!{p['serial']:,}!!", 15, spcBef=0),
                part("(b)", f"Read port **{p['read'] / p['job']:.0%}**, compute "
                            f"**{p['comp'] / p['job']:.0%}**, write port "
                            f"**{p['write'] / p['job']:.0%}**", 15),
                part("(c)", f"The largest: max({p['read']}, {n}, {p['write']}) = "
                            f"!!{p['period']:,}!!, the read port.  {j} jobs: the first job plus "
                            f"{j - 1} periods = !!{p['piped']:,}!!, "
                            f"{p['serial'] / p['piped']:.2f}×", 15),
                part("(d)", f"!!{p['job0']:,}!!, only {p['job'] / p['job0']:.2f}×.  (c)'s "
                            "period is unchanged: the read port still carries both reads", 15)]),
            *gantt(ids, [("serial", ser), ("read", ovl_r), ("compute", ovl_c),
                         ("write", ovl_w)], tmax + 4,
                   [0, p["period"], p["job"], tmax], x=L, y=3.75, w=W, lab_w=1.1,
                   row_h=0.28, gap=0.05),
            errcard(ids, L, 5.45, W, 0.75, "Common error", [
                "Adding the overlapped phases' times.  Overlap gives the **largest**, not the "
                "sum, and the two reads still share one port."], sz=13),
            sldnum_ph(ids)]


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
                      f"against {u['span']:,}, set by the read port.  Sections 2–4 build it.",
                 y=5.5, h=0.6, sz=15),
            label(ids, L, 6.15, W, 0.32, "demos/scatter: python scatter_pipe.py.  The same "
                  "jobs through both designs, from each run's first read.", sz=11),
            sldnum_ph(ids)]


# --------------------------------------------------------------------- plan ---
PLAN = [
    ("old", 1, None), ("old", 2, s_objectives), ("new", s_outline(0)),
    # section 1: the sequential kernel
    ("new", s_where_left), ("new", s_scatter_example), ("new", s_why_block),
    ("new", s_scatter_format), ("new", s_seq_kernel), ("new", s_seq_load),
    ("new", s_seq_store), ("new", s_seq_job), ("new", s_seq_busy), ("new", s_seq_b2b),
    ("new", s_why_not_faster), ("new", s_pr_practice), ("new", s_pr_solution),
    ("new", s_demo), ("new", s_where_going),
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
