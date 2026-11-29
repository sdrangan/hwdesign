"""Rework unit 5's section 3 around the command-response pattern.

WHAT THIS IS
------------
A one-shot revision of units/unit05_fifo/fifo.pptx, following
plans/fir_update.md.  Like tools/build_fifo_slides.py, whose helpers and
palette it reuses, it is a record of what was done once the deck is edited in
PowerPoint, and it refuses to run on its own output.

WHAT IT DOES
------------
Section 3 is renamed "Command-Response Pattern with FIFOs" and argues one
point: a register written while a free-running kernel runs makes the result
depend on *when* the write lands, so every input goes on a FIFO -- the same
discipline as threads that share no variables and talk through queues.

  * 30   Limitations of Pure Streaming: two problems, not three, with figures
  * 32   a caption naming theta "control" and x, y "data"
  * new  Recall: Vitis Kernel Types -- unit 4's slide 48, copied from
         procif.pptx, its free-running card pointed at this unit
  * new  Operation Requires Host Activation -- a sequence diagram
  * new  Problem with Host Activation -- jobs separated by restarts
  * new  Why Not Free-Running? -- one register write, two runs, two answers
  * 39   moved up and retitled The FIFO Command-Response Pattern
  * new  Why FIFOs Only? -- two runs with different stalls, one output sequence
  * new  Multiple Kernels -- a merge is where timing enters, on purpose
  * new  Analogy to Multi-Threading -- the actor model, as a table
  * new  (section 4) Hand-Written vs. Generated Serialization, before the demo
  * dropped: 35 (absorbed by the two host-activation slides) and 36-37, which
    called Vitis' execution model "flawed" -- wrong, since Vitis also has the
    free-running model this section is built on
  * text: the outline slides' section titles, slide 28's pointer to the old
    Problem 3, a watch-for line on the poly demo, slide 56's tagline

USAGE
-----
From the repo root, with the deck closed in PowerPoint:

    python tools/revise_fifo_cmdresp.py --out units/unit05_fifo/fifo_v6.pptx
    python <skill>/scripts/office/validate.py OUT --original units/unit05_fifo/fifo.pptx
    tools/render_slides.ps1 -Deck OUT -OutDir out
"""
import argparse
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_fifo_slides as bfs                       # noqa: E402
from build_fifo_slides import (                       # noqa: E402
    AMBER, AMBERTINT, CODEFILL, DEEP, GRAYFILL, GRAYLINE, L, MUTED, SLATE, SLATELINE,
    SLATETINT, TEAL, TEALLINE, TEALTINT, TEXT, TINT, TINT2, VIOLET, W, WHITE, Ids, arrow,
    bullet, card, code_box, flat, heading, label, para, run, rpr, shape, sldnum_ph, table,
    textbox, title_ph)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
MARKER = "Why Not Free-Running?"          # a slide only this script makes


# ============================================================ small parts ===
def cells(ids, x, y, w, h, items, sz=12):
    """A row of adjacent boxes: items = [(text, fill, line, colour), ...]."""
    out = []
    for k, (text, fill, line, colour) in enumerate(items):
        out.append(shape(ids, x + k * w, y, w, h, fill=fill, line=line, lw=0.75,
                         paras=[para(text, sz=sz, color=colour, b=bool(text), align="ctr")]))
    return out


def fifo_glyph(ids, x, y, n=4, cw=0.13, h=0.36):
    """A small horizontal FIFO, drawn like slide 32's: thin violet cells."""
    return [shape(ids, x + k * cw, y, cw, h, fill=TINT, line=VIOLET, lw=0.75)
            for k in range(n)]


def box(ids, x, y, w, h, text, fill, sz=14, colour=WHITE, adj=14000, line=None):
    return shape(ids, x, y, w, h, fill=fill, line=line, prst="roundRect", adj=adj,
                 paras=[para(text, sz=sz, color=colour, b=True, align="ctr")])


def band(ids, y, h, markup, fill=TINT, line=VIOLET, sz=16, colour=TEXT):
    return shape(ids, L, y, W, h, fill=fill, line=line, lw=1.25, inset=0.2,
                 paras=[para(markup, sz=sz, color=colour, align="ctr")])


def step_caption(ids, x, y, w, text, note, colour):
    """A sequence-diagram label on one line, as on unit 4's slide 49."""
    p = ('<a:p><a:pPr algn="ctr"/>' + run(text, sz=13, color=colour, b=True)
         + (run("   ·   " + note, sz=11, color=MUTED) if note else "")
         + rpr(sz=13, tag="a:endParaRPr") + "</a:p>")
    return textbox(ids, x, y, w, 0.34, [p])


# ========================================================== new slides ===
def s_limitations(ids):
    """Two problems, each with the picture that shows it."""
    top, h, w = 1.85, 4.45, 5.7
    lx, rx = L, 6.85
    out = [title_ph(ids, "Limitations of Pure Streaming")]
    for x, head in ((lx, "Problem 1:  Operations work on blocks"),
                    (rx, "Problem 2:  Control and data are hard to synchronize")):
        out += [shape(ids, x, top, w, 0.6, fill=VIOLET, prst="roundRect", adj=12000,
                      paras=[para(head, sz=17, color=WHITE, b=True, align="ctr")]),
                shape(ids, x, top + 0.6, w, h - 0.6, fill=TINT, line=TINT2)]

    # Problem 1: an endless stream above, the blocks it really carries below
    fx = lx + 0.45
    out.append(label(ids, fx, 2.75, 4.8, 0.3, "What the stream carries: samples", sz=12,
                     color=MUTED, b=True))
    out += cells(ids, fx, 3.1, 0.4, 0.42, [("", WHITE, VIOLET, TEXT)] * 12)
    out.append(label(ids, fx, 3.75, 4.8, 0.3, "What the operation needs: blocks", sz=12,
                     color=MUTED, b=True))
    out += cells(ids, fx, 4.1, 1.6, 0.6, [("image 0", TEALTINT, TEAL, TEAL),
                                          ("image 1", TEALTINT, TEAL, TEAL),
                                          ("image 2", TEALTINT, TEAL, TEAL)], sz=13)
    out.append(textbox(ids, fx, 5.0, 4.8, 1.0, [
        para("Pure streaming has **no block boundary**: where does one image end?",
             sz=15, color=TEXT)]))

    # Problem 2: control by one path, data by another, into one kernel
    kx, ky = rx + 3.35, 3.05
    out += [label(ids, rx + 0.35, 2.68, 1.9, 0.3, "control θ", sz=13, color=SLATE, b=True),
            shape(ids, rx + 2.35, 2.62, 0.42, 0.5, fill=SLATE),
            arrow(ids, rx + 2.77, 2.87, kx + 0.6, 2.87, SLATE, lw=1.5, head=False),
            arrow(ids, kx + 0.6, 2.87, kx + 0.6, ky, SLATE, lw=1.5),
            label(ids, rx + 0.35, 3.53, 1.9, 0.3, "data x[k]", sz=13, color=TEAL, b=True)]
    out += fifo_glyph(ids, rx + 2.2, 3.5)
    out += [arrow(ids, rx + 2.75, 3.68, kx, 3.68, TEAL, lw=1.5),
            box(ids, kx, ky, 1.2, 1.25, "kernel", VIOLET, sz=14),
            arrow(ids, kx + 1.2, 3.68, kx + 1.75, 3.68, TEAL, lw=1.5),
            label(ids, kx + 1.25, 3.25, 0.7, 0.3, "y[k]", sz=13, color=TEAL, b=True)]
    out.append(textbox(ids, rx + 0.45, 5.0, 4.8, 1.0, [
        para("Control and data come by **different paths**: which sample does a new θ "
             "apply to?", sz=15, color=TEXT)]))
    out.append(sldnum_ph(ids))
    return out


def s_host_activation(ids):
    """The host-activated job, as unit 4's call diagram, with streams."""
    out = [title_ph(ids, "Operation Requires Host Activation")]
    out.append(textbox(ids, L, 1.95, 4.6, 4.3, [
        bullet("The host runs the kernel **one job at a time**", sz=17, spcBef=0),
        bullet("Control is read **once**, at the start, and applies to every sample in "
               "the job", sz=17, spcBef=14),
        bullet("Safe: every register write happens **before** `ap_start`", sz=17,
               spcBef=14),
        para("The same protocol as unit 4's scalar function, with streams for the data.",
             sz=13, color=MUTED, marL=0.26, spcBef=18)]))

    lx, rx = 6.8, 11.25
    hw, hh, htop = 2.2, 0.46, 1.72
    out += [box(ids, lx - hw / 2, htop, hw, hh, "Host", SLATE, sz=15),
            box(ids, rx - hw / 2, htop, hw, hh, "Kernel", VIOLET, sz=15),
            arrow(ids, lx, htop + hh, lx, 6.3, GRAYLINE, lw=1.0, head=False, dash=True),
            arrow(ids, rx, htop + hh, rx, 6.3, GRAYLINE, lw=1.0, head=False, dash=True)]
    steps = [(2.65, "r", "load x[0 … n−1]", "in_stream", TEAL),
             (3.15, "r", "write a₀, a₁, a₂", "registers", SLATE),
             (3.65, "r", "write ap_start", "", SLATE),
             (5.25, "l", "ap_done", "", VIOLET),
             (5.85, "l", "read y[0 … n−1]", "out_stream", TEAL)]
    for y, d, text, note, colour in steps:
        x1, x2 = (lx, rx) if d == "r" else (rx, lx)
        out.append(arrow(ids, x1, y, x2, y, colour, lw=2.0))
        out.append(step_caption(ids, lx + 0.15, y - 0.38, rx - lx - 0.3, text, note, colour))
    out.append(shape(ids, rx - 1.15, 3.95, 2.3, 0.85, fill=TINT, line=VIOLET, lw=1.25,
                     paras=[para("reads a₀ … a₂ once", sz=13, color=VIOLET, b=True,
                                 align="ctr"),
                            para("then processes all n samples", sz=12, color=MUTED,
                                 align="ctr")]))
    out.append(label(ids, lx + 0.15, 4.2, 2.6, 0.35, "host waits, or does other work",
                     sz=11, color=MUTED))
    out.append(sldnum_ph(ids))
    return out


def s_host_problem(ids):
    """Each change of control is a stop, a write and a restart."""
    out = [title_ph(ids, "Problem with Host Activation")]
    x0, x1 = 2.05, 12.55
    hy, ky, ay = 2.25, 3.05, 4.05
    out += [label(ids, L, hy + 0.08, 1.2, 0.35, "Host", sz=15, color=SLATE, b=True),
            label(ids, L, ky + 0.13, 1.2, 0.35, "Kernel", sz=15, color=VIOLET, b=True),
            arrow(ids, x0, ay, x1, ay, MUTED, lw=1.25),
            label(ids, x1 - 0.8, ay + 0.05, 0.8, 0.3, "time", sz=12, color=MUTED, align="r")]
    jobs = [(x0, 3.0, "job 1  ·  coefficients a"), (6.65, 3.0, "job 2  ·  a′"),
            (11.25, 1.3, "job 3 …")]
    for x, w, text in jobs:
        out.append(box(ids, x, ky, w, 0.62, text, VIOLET, sz=14, adj=10000))
    for gx in (x0 + 3.0, 9.65):
        gw = 1.6
        out += [shape(ids, gx, ky, gw, 0.62, fill=AMBERTINT, line=AMBER, lw=1.0, dash=True,
                      paras=[para("idle", sz=13, color=AMBER, b=True, align="ctr")]),
                shape(ids, gx, hy, gw, 0.55, fill=SLATETINT, line=SLATELINE, lw=1.0,
                      paras=[para("done? · write · start", sz=11, color=SLATE, b=True,
                                  align="ctr")])]
    out.append(textbox(ids, L, 4.6, W, 1.9, [
        bullet("Control can change only **between** jobs, never within one", sz=18,
               spcBef=0),
        bullet("Every change costs a stop, a register write and a restart: the kernel "
               "sits **idle**, and the handshake and polling overhead from the start of "
               "this unit comes back", sz=18, spcBef=12)]))
    out.append(sldnum_ph(ids))
    return out


def s_why_not_free(ids):
    """One register write lands at a different sample in two runs."""
    out = [title_ph(ids, "Why Not Free-Running?")]
    x0, cw, ch = 1.75, 1.05, 0.46
    xs = ["x[998]", "x[999]", "x[1000]", "x[1001]", "x[1002]", "x[1003]"]
    ys = [s.replace("x", "y") for s in xs]
    for r, (top, lands) in enumerate(((1.95, 2), (3.75, 4))):
        out.append(label(ids, L, top - 0.05, 3.5, 0.3, f"Run {r + 1}", sz=14, color=TEXT,
                         b=True))
        out += [label(ids, L, top + 0.32, 0.9, ch, "in", sz=13, color=TEAL, b=True,
                      anchor="ctr"),
                label(ids, L, top + 0.32 + ch + 0.12, 0.9, ch, "out", sz=13, color=VIOLET,
                      b=True, anchor="ctr")]
        out += cells(ids, x0, top + 0.32, cw, ch, [(t, TEALTINT, TEALLINE, TEAL) for t in xs])
        out += cells(ids, x0, top + 0.32 + ch + 0.12, cw,
                     ch, [(t, TINT if k < lands else SLATETINT, TINT2 if k < lands else
                           SLATELINE, VIOLET if k < lands else SLATE)
                          for k, t in enumerate(ys)])
        bx = x0 + lands * cw
        out += [arrow(ids, bx, top + 0.05, bx, top + 0.32 + 2 * ch + 0.2, SLATE, lw=2.25,
                      head=False),
                label(ids, bx + 0.08, top - 0.05, 2.4, 0.3, "write a′ lands here", sz=12,
                      color=SLATE, b=True)]
    ly = 5.55
    out += [shape(ids, x0, ly, 0.35, 0.28, fill=TINT, line=TINT2, lw=0.75),
            label(ids, x0 + 0.42, ly - 0.03, 2.2, 0.3, "computed with a", sz=12),
            shape(ids, x0 + 2.6, ly, 0.35, 0.28, fill=SLATETINT, line=SLATELINE, lw=0.75),
            label(ids, x0 + 3.02, ly - 0.03, 2.2, 0.3, "computed with a′", sz=12),
            label(ids, L, 5.95, 7.4, 0.4, "Same inputs, same write: different outputs.",
                  sz=17, color=AMBER, b=True)]
    out.append(textbox(ids, 8.55, 1.95, 4.0, 4.4, [
        bullet("A register write to a running kernel lands **“around now”**", sz=16,
               spcBef=0),
        bullet("Which sample sees it depends on **timing**: bus traffic, stalls, how full "
               "the FIFO is", sz=16, spcBef=12),
        bullet("“Apply at sample k = 1000” needs extra logic to line the two paths up",
               sz=16, spcBef=12),
        bullet("Instead: put the control **in the stream**", sz=16, spcBef=12)]))
    out.append(sldnum_ph(ids))
    return out


def s_why_fifos(ids):
    """Two runs, different stalls, one output sequence."""
    out = [title_ph(ids, "Why FIFOs Only?")]
    x0, cw, ch = 1.75, 0.6, 0.42
    ncyc = 10
    out.append(label(ids, L, 1.72, 1.0, 0.3, "cycle", sz=11, color=MUTED))
    for c in range(ncyc):
        out.append(label(ids, x0 + c * cw, 1.72, cw, 0.3, str(c), sz=11, color=MUTED,
                         align="ctr"))

    def row(y, marks, colour, fill, line):
        items = [("", "FFFFFF", GRAYLINE, TEXT)] * ncyc
        for c, t in marks.items():
            items[c] = (t, fill, line, colour)
        return cells(ids, x0, y, cw, ch, items, sz=12)

    runs = [("Run A: no stalls", 2.05,
             {0: "cmd", 1: "x0", 2: "x1", 3: "x2"}, {3: "y0", 4: "y1", 5: "y2"}),
            ("Run B: the input stalls", 3.55,
             {0: "cmd", 2: "x0", 5: "x1", 6: "x2"}, {4: "y0", 7: "y1", 8: "y2"})]
    for name, top, ins, outs in runs:
        out.append(label(ids, L, top, 4.0, 0.3, name, sz=13, color=TEXT, b=True))
        out += [label(ids, L, top + 0.32, 0.9, ch, "in", sz=12, color=TEAL, b=True,
                      anchor="ctr"),
                label(ids, L, top + 0.32 + ch + 0.08, 0.9, ch, "out", sz=12, color=VIOLET,
                      b=True, anchor="ctr")]
        out += row(top + 0.32, ins, TEAL, TEALTINT, TEALLINE)
        out += row(top + 0.32 + ch + 0.08, outs, VIOLET, TINT, TINT2)
    out.append(shape(ids, L, 5.2, x0 + ncyc * cw - L, 0.62, fill=TEALTINT, line=TEAL, lw=1.25,
                     paras=[para("Both runs output  y0, y1, y2  computed with the same "
                                 "command", sz=14, color=TEXT, align="ctr")]))
    out.append(label(ids, L, 5.95, 7.0, 0.4, "Different cycles, same results.", sz=17,
                     color=TEAL, b=True))
    out.append(textbox(ids, 8.55, 1.95, 4.0, 4.4, [
        bullet("Every input, control included, is a FIFO read **in order**", sz=16,
               spcBef=0),
        bullet("Outputs depend only on the **order and values** of the inputs", sz=16,
               spcBef=12),
        bullet("Stalls, FIFO depth and latency change **when** an output appears, not "
               "**what** it is", sz=16, spcBef=12),
        bullet("Timing comes back only where you put it: next slide", sz=16,
               spcBef=12)]))
    out.append(sldnum_ph(ids))
    return out


def s_multi_kernel(ids):
    """A network of kernels: every arrow a FIFO, one merge where timing enters."""
    out = [title_ph(ids, "Multiple Kernels")]
    y1, y2, bh = 2.05, 3.25, 0.62
    m = 0.5 * (y1 + y2) + bh / 2            # the merge's centre line
    out += [box(ids, L, y1, 1.15, 1.82, "Host", SLATE, sz=15),
            box(ids, 2.55, y1, 1.55, bh, "kernel A", VIOLET),
            box(ids, 4.65, y1, 1.55, bh, "kernel B", VIOLET),
            box(ids, 4.65, y2, 1.55, bh, "kernel C", VIOLET),
            shape(ids, 6.85, m - 0.42, 1.45, 0.84, fill=AMBERTINT, line=AMBER, lw=1.5,
                  prst="roundRect", adj=30000,
                  paras=[para("merge", sz=14, color=AMBER, b=True, align="ctr")]),
            box(ids, 8.95, m - bh / 2, 1.55, bh, "kernel D", VIOLET),
            box(ids, 11.15, y1, 1.4, 1.82, "Host", SLATE, sz=15)]
    c1, c2 = y1 + bh / 2, y2 + bh / 2
    for xa, xb, y in ((1.9, 2.55, c1), (4.1, 4.65, c1), (1.9, 4.65, c2), (10.5, 11.15, m)):
        out.append(arrow(ids, xa, y, xb, y, TEAL, lw=1.75))
    out += [arrow(ids, 6.2, c1, 6.95, m - 0.22, TEAL, lw=1.75),
            arrow(ids, 6.2, c2, 6.95, m + 0.22, TEAL, lw=1.75),
            arrow(ids, 8.3, m, 8.95, m, TEAL, lw=1.75),
            textbox(ids, 6.3, y2 + bh + 0.05, 2.7, 0.6, [
                para("first come, first served:", sz=12, color=AMBER, b=True, align="ctr"),
                para("timing enters here", sz=12, color=AMBER, b=True, align="ctr")]),
            label(ids, 1.9, y2 + bh + 0.05, 2.6, 0.3, "every arrow is a FIFO", sz=12,
                  color=TEAL, b=True)]
    out.append(textbox(ids, L, 4.6, W, 1.9, [
        bullet("This unit uses one kernel.  For one kernel, registers written before a "
               "start would also work", sz=17, spcBef=0),
        bullet("Several free-running kernels have no single start to hide behind: "
               "**streams only**", sz=17, spcBef=10),
        bullet("A first-come merge or a shared memory port is fine when the latency "
               "allows it.  Timing enters where you **chose**, not through a register",
               sz=17, spcBef=10)]))
    out.append(sldnum_ph(ids))
    return out


def s_threads(ids):
    """A kernel is a thread with private state and queues: the actor model."""
    out = [title_ph(ids, "Analogy to Multi-Threading")]
    px, pw, ph = L, 4.7, 1.95

    def thread(x, y, text):
        return box(ids, x, y, 1.25, 0.55, text, VIOLET, sz=13)

    # shared variable: a race
    t = 1.8
    out += [shape(ids, px, t, pw, ph, fill=AMBERTINT, line=AMBER, lw=1.0),
            label(ids, px + 0.2, t + 0.1, 3.0, 0.3, "Shared variable", sz=14, color=AMBER,
                  b=True),
            thread(px + 0.3, t + 0.55, "thread 1"),
            thread(px + 0.3, t + 1.25, "thread 2"),
            shape(ids, px + 2.6, t + 0.85, 0.6, 0.55, fill=WHITE, line=AMBER, lw=1.25,
                  paras=[para("`a`", sz=14, align="ctr")]),
            arrow(ids, px + 1.55, t + 0.82, px + 2.6, t + 1.05, AMBER, lw=1.5),
            arrow(ids, px + 1.55, t + 1.52, px + 2.6, t + 1.25, AMBER, lw=1.5),
            label(ids, px + 3.3, t + 0.95, 1.3, 0.35, "race", sz=14, color=AMBER, b=True)]
    # message queues: private state
    t = 3.95
    out += [shape(ids, px, t, pw, ph, fill=TEALTINT, line=TEAL, lw=1.0),
            label(ids, px + 0.2, t + 0.1, 3.0, 0.3, "Message queues", sz=14, color=TEAL,
                  b=True),
            thread(px + 0.3, t + 0.75, "thread 1"),
            thread(px + 3.15, t + 0.75, "thread 2"),
            label(ids, px + 0.3, t + 1.35, 1.25, 0.3, "private a", sz=11, color=MUTED,
                  align="ctr"),
            label(ids, px + 3.15, t + 1.35, 1.25, 0.3, "private b", sz=11, color=MUTED,
                  align="ctr"),
            arrow(ids, px + 1.55, t + 1.02, px + 1.85, t + 1.02, TEAL, lw=1.5, head=False)]
    out += fifo_glyph(ids, px + 1.85, t + 0.84)
    out.append(arrow(ids, px + 2.37, t + 1.02, px + 3.15, t + 1.02, TEAL, lw=1.5))

    rows = [["Hardware", "Multi-threaded software"],
            ["Free-running kernel", "Thread (actor)"],
            ["Kernel's internal state", "Private variables"],
            ["AXI4-Lite register written mid-run", "Shared variable, no lock: a race"],
            ["Host-activated kernel with registers", "Set config, start thread, join"],
            ["Command / response FIFO", "Message queue / reply"],
            ["Queue merge, shared memory port", "Shared mailbox, shared resource"]]
    out.append(table(ids, 5.8, 1.8, [3.45, 3.3], rows, rowh=0.585, sz=13))
    out.append(band(ids, 6.0, 0.5, "Go proverb:  “Don't communicate by sharing memory; "
                                   "**share memory by communicating**.”", sz=15))
    out.append(sldnum_ph(ids))
    return out


FTR_BY_HAND = """
ap_uint<32> resp_ftr = 0;
resp_ftr.range(15, 0)  = nsamp_read;
resp_ftr.range(18, 16) = (unsigned) error;
write_word(out_stream, resp_ftr, true);
"""
FTR_SCHEMA = """
class PolyRespFtr(DataList):
    elements = {
        "nsamp_read": {"schema": Nsamp},
        "error": {"schema": PolyErrorField},
    }
"""


def s_serialization(ids):
    """The same footer, packed by hand and generated from a schema."""
    out = [title_ph(ids, "Hand-Written vs. Generated Serialization")]
    lx, rx, w = L, 6.85, 5.7
    out += [heading(ids, lx, 1.72, w, "BY HAND — poly32.cpp"),
            code_box(ids, lx, 2.05, w, 1.3, FTR_BY_HAND, sz=13),
            textbox(ids, lx, 3.6, w, 2.1, [
                bullet("The bit positions live in the kernel", sz=15, spcBef=0),
                bullet("The testbench reads the same word with the generated class: "
                       "bits 15:0 and 18:16 must match **by hand**", sz=15),
                bullet("Move a field, and every file that touches the message must move "
                       "with it", sz=15)])]
    out += [heading(ids, rx, 1.72, w, "FROM A SCHEMA — poly_schema.py"),
            code_box(ids, rx, 2.05, w, 1.6, FTR_SCHEMA, sz=13)]
    # The C++ sides use headers generated from the schema; the Python model
    # imports the schema itself.
    bw = (w - 0.3) / 3
    for k, (who, f, how) in enumerate((("kernel", "poly.cpp", "generated header"),
                                       ("testbench", "tb_poly.cpp", "generated header"),
                                       ("model", "poly_golden.py", "imports the schema"))):
        x = rx + k * (bw + 0.15)
        out += [arrow(ids, x + bw / 2, 3.7, x + bw / 2, 4.15, VIOLET, lw=1.75),
                shape(ids, x, 4.15, bw, 1.05, fill=TINT, line=TINT2, lw=0.75,
                      paras=[para(who, sz=14, color=VIOLET, b=True, align="ctr"),
                             para(f"`{f}`", sz=11, align="ctr", spcBef=2),
                             para(how, sz=11, color=MUTED, align="ctr", spcBef=2)])]
    out.append(band(ids, 5.95, 0.55, "Defined **once**: change the schema, and every side "
                                     "that packs or unpacks the message follows.", sz=15))
    out.append(sldnum_ph(ids))
    return out


# ======================================================= the copied slide ===
U4_DECK = ROOT / "units/unit04_procif/procif.pptx"
U4_TITLE = "Vitis Kernel Types"
U4_OLD_LINE = "Examined in the advanced course — and glimpsed next lecture, with AXI4-Stream."
U4_NEW_LINE = "The streaming filter is one.  Next: how to give it control."
U4_OLD_FOCUS = "Our focus — it is the easiest to reason about, and every idea in it carries over."
U4_NEW_FOCUS = "Unit 4's model: simple, but control can change only between jobs."


def kernel_types_xml():
    """Unit 4's slide, verbatim but for the title and the free-running card's
    last line.  Copied from the deck rather than rebuilt, so later edits to
    unit 4's slide come along."""
    with zipfile.ZipFile(U4_DECK) as z:
        pres = z.read("ppt/presentation.xml").decode("utf-8")
        rels = z.read("ppt/_rels/presentation.xml.rels").decode("utf-8")
        rid = dict(re.findall(r'Id="([^"]+)"[^>]*Target="([^"]+)"', rels))
        order = [rid[r].split("/")[-1]
                 for r in re.findall(r'<p:sldId[^>]*r:id="([^"]+)"', pres)]
        for name in order:
            xml = z.read(f"ppt/slides/{name}").decode("utf-8")
            if f"<a:t>{U4_TITLE}</a:t>" in xml:
                srels = z.read(f"ppt/slides/_rels/{name}.rels").decode("utf-8")
                break
        else:
            raise SystemExit(f"no {U4_TITLE!r} slide in {U4_DECK}")
    if srels.count("<Relationship ") != 1 or "slideLayout2.xml" not in srels:
        raise SystemExit(f"{U4_TITLE!r} now has pictures or another layout; copy it by hand")
    for old, new in ((f"<a:t>{U4_TITLE}</a:t>", "<a:t>Recall: Vitis Kernel Types</a:t>"),
                     (U4_OLD_LINE, U4_NEW_LINE), (U4_OLD_FOCUS, U4_NEW_FOCUS)):
        if xml.count(old) != 1:
            raise SystemExit(f"unit 4's slide has changed: {old!r} not found once")
        xml = xml.replace(old, new)
    return xml


# ================================================================ passes ===
def sp_blocks(xml):
    return list(re.finditer(r"<p:sp>(?:(?!</p:sp>).)*?</p:sp>", xml, flags=re.S))


def sp_y(sp):
    return int(re.search(r'<a:off x="-?\d+" y="(-?\d+)"', sp).group(1)) / bfs.EMU


def shift_down(xml, above, by):
    """Move every top-level drawing whose top edge is above `above` inches down
    by `by`, placeholders excepted.  A group moves as one: only its own offset
    changes, not its children's."""
    from lxml import etree
    ns = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
          "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    root = etree.fromstring(xml.encode("utf-8"))
    n = 0
    for el in root.find("p:cSld/p:spTree", ns):
        if el.find(".//p:ph", ns) is not None:
            continue
        off = el.find("./*/a:xfrm/a:off", ns)
        if off is None:
            off = el.find("./p:xfrm/a:off", ns)
        if off is not None and int(off.get("y")) < bfs.E(above):
            off.set("y", str(int(off.get("y")) + bfs.E(by)))
            n += 1
    assert n > 10, f"only {n} shapes moved"
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8",
                          standalone=True).decode("utf-8")


def edit_slide39(name):
    """Pure vs. Packetized becomes the pattern: before, control on a side path;
    after, control in the stream."""
    p = bfs.SLIDES / name
    t = p.read_text(encoding="utf-8")
    t = t.replace("<a:t>Pure vs. Packetized Streaming</a:t>",
                  "<a:t>The FIFO Command-Response Pattern</a:t>", 1)
    out, n_body, relabel = [], 0, []
    last = 0
    for m in sp_blocks(t):
        sp = m.group(0)
        out.append(t[last:m.start()])
        last = m.end()
        if '<p:ph idx="1"/>' in sp:          # the two bullet bodies, rewritten below
            n_body += 1
            continue
        if "<a:t>Control</a:t>" in sp and sp_y(sp) > 5.5:
            x = int(re.search(r'<a:off x="(-?\d+)"', sp).group(1)) / bfs.EMU
            new, shift = ("Command", 0.12) if x < 8 else ("Response", 0.3)
            relabel.append(new)
            sp = sp.replace("<a:t>Control</a:t>", f"<a:t>{new}</a:t>")
            sp = re.sub(r'<a:ext cx="\d+"', f'<a:ext cx="{bfs.E(1.2)}"', sp, count=1)
            sp = re.sub(r'<a:off x="(-?\d+)"',
                        lambda mm: f'<a:off x="{int(mm.group(1)) - bfs.E(shift)}"', sp, count=1)
        out.append(sp)
    out.append(t[last:])
    t = shift_down("".join(out), above=4.2, by=0.25)
    assert n_body == 2 and sorted(relabel) == ["Command", "Response"], (n_body, relabel)
    ids = Ids()
    ids.n = 900
    shapes = [
        heading(ids, 6.9, 1.68, 5.6, "BEFORE: CONTROL ON A SIDE PATH"),
        heading(ids, 6.9, 4.35, 5.6, "AFTER: CONTROL IN THE STREAM"),
        textbox(ids, L, 1.9, 5.7, 4.4, [
            bullet("A **command** and its data arrive on one stream", sz=17, spcBef=0),
            bullet("The **response** and the output data leave on another", sz=17,
                   spcBef=12),
            bullet("A command applies to the samples that follow it: no “apply at "
                   "sample k”", sz=17, spcBef=12),
            bullet("Nothing is written from the side, so the kernel can **run free**",
                   sz=17, spcBef=12)])]
    t = t.replace("</p:spTree>", "".join(shapes) + "</p:spTree>")
    p.write_text(t, encoding="utf-8")


def replace_shape(name, needle, new_shape):
    """Swap the one <p:sp> whose text contains `needle` for `new_shape`."""
    p = bfs.SLIDES / name
    t = p.read_text(encoding="utf-8")
    hits = [m for m in sp_blocks(t) if needle in m.group(0)]
    assert len(hits) == 1, f"{name}: {len(hits)} shapes contain {needle!r}"
    m = hits[0]
    p.write_text(t[:m.start()] + new_shape + t[m.end():], encoding="utf-8")


def text_edits(pos):
    s = pos
    for n in (3, 21, 29, 38):
        bfs.fix(s[n], "<a:t>Limitations of Pure Streaming with Vitis </a:t>",
                "<a:t>Command-Response Pattern with FIFOs</a:t>")
        bfs.fix(s[n], "<a:t>AXI4-Stream: Packets and Serialization</a:t>",
                "<a:t>Implementing Command-Response IPs in Vitis</a:t>")
    bfs.fix(s[28], "That empty-stream exit is the first sign of the next section's limitation.",
            "This kernel runs free: no start, no done.  Next: how to give it control.")

    ids = Ids()
    ids.n = 900
    bfs.add_shapes(s[32], [label(
        ids, 1.2, 5.95, 8.6, 0.4, "θ is **control**: it changes rarely.   x[k] and y[k] are "
        "**data**: a new value every cycle.", sz=15, color=TEXT)])
    replace_shape(s[55], "The timing diagram decodes each message off the wires", textbox(
        ids, 6.95, 2.76, 5.6, 2.2, [
            bullet("The messages are written once, in `poly_schema.py`; the headers that "
                   "pack them are generated", spcBef=0),
            bullet("Three kernels, one function: `poly32` and `poly64` pack by hand, "
                   "`general` uses the generated code"),
            bullet("Every TLAST is checked; a misplaced one is reported in the footer"),
            bullet("No start or done (`ap_ctrl_none`): coefficients arrive in a **command**")]))
    replace_shape(s[56], "<a:t>feed</a:t>", shape(
        ids, L, 5.85, W, 0.6, fill=TINT, line=VIOLET, lw=1.25, paras=[
            para("Registers for a **host-activated** job; streams for anything that "
                 "**runs free**.", sz=17, color=TEXT, align="ctr")]))


EXPECTED = {3: "Outline", 21: "Outline", 28: "The Demo: a Streaming Filter", 29: "Outline",
            30: "Limitations of Pure Streaming", 32: "Problem 2:  Control-Data Synchronization",
            34: "A Potential HLS Module Definition", 35: "Problem Mixing AXI4-Lite and AXI4-Stream",
            36: "Problem 3:  Vitis’ Flawed Execution Model", 37: "Vitis Execution Model Flaws",
            38: "Outline", 39: "Pure vs. Packetized Streaming",
            54: "Deserializing a Command Header", 55: "The Demo: a Command-Response IP",
            56: "Choosing an Interface"}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=Path, default=ROOT / "units/unit05_fifo/fifo.pptx")
    ap.add_argument("--out", type=Path, default=ROOT / "units/unit05_fifo/fifo_v6.pptx")
    ap.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()) / "fifo_cmdresp")
    ap.add_argument("--skill-scripts", type=Path, default=None)
    args = ap.parse_args()
    scripts = args.skill_scripts or bfs._find_skill_scripts()

    bfs.BUILD = (args.work / "unpacked").resolve()
    bfs.SLIDES = bfs.BUILD / "ppt" / "slides"
    bfs.FIGS = (ROOT / "units/unit05_fifo/figs").resolve()
    if bfs.BUILD.exists():
        shutil.rmtree(bfs.BUILD)
    zipfile.ZipFile(args.src).extractall(bfs.BUILD)

    order = bfs.slide_order()
    titles = [bfs.slide_title(n) for n in order]
    if MARKER in titles:
        raise SystemExit(f"{args.src.name} already has {MARKER!r}: this is a one-shot revision")
    for k, want in EXPECTED.items():
        if titles[k - 1].strip() != want.strip():
            raise SystemExit(f"expected {want!r} at position {k}, found {titles[k - 1]!r}")
    pos = {k + 1: n for k, n in enumerate(order)}

    # 1. structure first.  The donor has only its layout relationship, which
    # is the one every new slide keeps.
    donor = pos[4]
    rels = (bfs.SLIDES / "_rels" / f"{donor}.rels").read_text(encoding="utf-8")
    assert rels.count("<Relationship ") == 1 and "slideLayout2.xml" in rels, rels

    def new_slide():
        made = bfs.sh([sys.executable, "add_slide.py", str(bfs.BUILD), donor], cwd=scripts)
        return re.search(r"Created ppt/slides/(slide\d+\.xml)", made).group(1)

    built = {k: new_slide() for k in ("types", "host", "problem", "free", "fifos", "multi",
                                      "threads", "serial")}
    final = ([pos[k] for k in range(1, 35)]
             + [built["types"], built["host"], built["problem"], built["free"], pos[39],
                built["fifos"], built["multi"], built["threads"], pos[38]]
             + [pos[k] for k in range(40, 55)] + [built["serial"], pos[55], pos[56]])
    assert len(final) == len(set(final))
    bfs.set_order(final)

    # 2. content
    jobs = {pos[30]: s_limitations, built["host"]: s_host_activation,
            built["problem"]: s_host_problem, built["free"]: s_why_not_free,
            built["fifos"]: s_why_fifos, built["multi"]: s_multi_kernel,
            built["threads"]: s_threads, built["serial"]: s_serialization}
    for name, fn in jobs.items():
        bfs.write(name, fn(Ids()))
    (bfs.SLIDES / built["types"]).write_text(kernel_types_xml(), encoding="utf-8")
    edit_slide39(pos[39])
    text_edits(pos)

    # 3. pack: clean.py drops slides 35-37, now out of the slide list
    print(bfs.sh([sys.executable, "clean.py", str(bfs.BUILD)], cwd=scripts).strip())
    bfs.pack(args.out)
    print(f"{len(order)} slides in, {len(final)} out; wrote {args.out}")


if __name__ == "__main__":
    main()
