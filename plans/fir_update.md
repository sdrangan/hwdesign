## Overview

I would like to update the slides in `hwdesign/units/unit05_fifo/fifo.pptx`, specifically the last two sections:

- Limitations of Pure Streaming with Vitis (slides 29–37)
- AXI4-Stream: Packets and Serialization (slides 38–56)

Problems that I want to fix:

- Current flow does not emphasize the command-response structure
- Does not mention the general principle of using streams for free-running design
- There is an incorrect statement that Vitis' execution model is "flawed".  I wrote that at the time when I thought that host-activated was the only model Vitis permits.  Now I realize there is this free-running model.

The point of the new Section 3, in one sentence: a register written while a
free-running kernel runs makes the result depend on *when* the write lands;
if every input arrives on a FIFO, the kernel's results depend only on the
order and values of what it reads -- the same discipline as threads that share
no variables and talk only through message queues.

## Style rules for new and edited slides

- Every slide gets a figure.  Text-only slides are hard to read.
- At most 3–4 short bullets on a slide with a figure; let the figure carry
  the argument and put the detail in the speaker notes.
- Reuse existing figures where possible (slides 32–35, 39, 44; unit 4
  slides 48–49) so the visual language stays the same: purple kernel box,
  dark register square, striped FIFO.

## Current slides (as of 2026-10-09)

| # | Title | Disposition |
|---|---|---|
| 29 | Outline | Rename section 3 |
| 30 | Limitations of Pure Streaming | Edit: keep Problems 1 and 2, drop Problem 3; add figure |
| 31 | Problem 1: Block-Based Operations | Keep as is |
| 32 | Problem 2: Control-Data Synchronization | Keep; label θ as "control", x/y as "data" |
| 33 | Solution: Mix AXI4-Lite and AXI4-Stream? | Keep |
| 34 | A Potential HLS Module Definition | Keep; it is the host-activated kernel (`s_axilite port=return`) |
| 35 | Problem Mixing AXI4-Lite and AXI4-Stream | Split into two new slides (below) |
| 36 | Problem 3: Vitis' Flawed Execution Model | Delete: the claim is wrong |
| 37 | Vitis Execution Model Flaws | Delete; replaced by "Two Execution Models" |
| 38 | Outline | Rename section 4 |
| 39 | Pure vs. Packetized Streaming | Move into section 3 as the pattern picture |
| 40–43 | TLAST protocol, burst timing, practice | Keep |
| 44–46 | Command-response IP, messages, IDs and error codes | Keep: they match the demo (see error handling) |
| 47–54 | Serialization, packing, practice | Keep |
| 55 | The Demo: a Command-Response IP | Keep; add one line on `ap_ctrl_none`; add waveflow-schema slide before it |
| 56 | Choosing an Interface | Edit tagline (below) |

Slides elsewhere that reference this section:

- 3, 21: outline -- new section titles
- 28 (streaming-filter demo): "That empty-stream exit is the first sign of the
  next section's limitation" points at the deleted Problem 3. The kernel is
  already `ap_ctrl_none`, i.e. free-running, so reword to set up section 3
  instead, e.g. "This kernel runs free -- no start, no done.  The next section
  asks how to give it control values."
- 2 (learning objectives): no change needed; the new section is conceptual and
  no grader problem tests it. Optionally add a row if a problem is written later.

## Proposed new outline

Each slide lists its figure first, then its (few) bullets.

Section 3:  Command-Response Pattern with FIFOs

- **Limitations of Pure Streaming** (slide 30, edited)
    - Figure: two thumbnails side by side -- slide 31's "blocks of elements"
      box, and slide 32's register + FIFO feeding the kernel -- each under its
      problem title
    - Problem 1:  Many operations fundamentally operate in blocks
    - Problem 2:  Hard to synchronize control and data
- **Problem 1:  Block-based operation** (slide 31, unchanged)
- **Problem 2:  Control-data synchronization** (slide 32)
    - Figure: as is, with the register labeled "control" and the streams
      labeled "data"
    - Same polynomial example; emphasize the two words
- **Possible Solution:  Mix Registers and FIFOs?** (slides 33–34, unchanged)
    - Slide 34's HLS signature is the concrete kernel: coefficients and
      `return` on AXI4-Lite, samples on AXI4-Stream
- **Two Execution Models** (new; replaces slides 36–37)
    - Copy unit 4 slide 48, "Vitis Kernel Types": the two cards,
      host-activated (`ap_ctrl_hs`) and free-running (`ap_ctrl_none`)
    - Title it "Recall: Vitis Kernel Types" so students see it is the same slide
    - Edit the free-running card's last line, "Examined in the advanced course
      -- and glimpsed next lecture, with AXI4-Stream", to "The streaming filter
      (slide 28) is one.  Now: how do we give it control?"
    - Neither model is "flawed"; they suit different uses
- **Operation Requires Host Activation** (new)
    - Figure: a sequence diagram in the style of unit 4 slide 49 -- processor
      lane and IP lane, arrows down the page:
      load x into the stream → write a₀, a₁, a₂ → write ap_start → kernel
      reads registers once, processes all samples → ap_done → read result
    - One bullet: control is read once at start and applies to the whole job
    - One bullet: safe because every write happens before start
- **Problem with Host Activation** (new; first half of old slide 35)
    - Figure: a timeline of two jobs, job 1 | stop · write registers · restart |
      job 2, with the gap between them shaded as idle kernel time
    - Control can change only between jobs, never within one
    - Every change costs a stop, a register write and a restart: slide 4's
      handshake and polling overhead come back
- **Why Not Free-Running?** (new; second half of old slide 35)
    - Figure: the same input stream x[998], x[999], x[1000], ... drawn twice,
      with the register write landing at a different sample in each run, and
      the two output streams differing from that sample onward. Caption:
      "Same inputs, same write -- different outputs."
    - A register write to a running kernel lands "around now"
    - The result depends on which sample is in flight when it lands
    - "Apply at sample k = 1000" needs extra logic to line the two paths up
- **The FIFO Command-Response Pattern** (new; moved slide 39's lower figure)
    - Figure: slide 39's packetized figure -- control | data in, HW module,
      control | data out -- relabeled command | data and response | data
    - Control arrives on the stream, in order with the data it applies to
    - "This command applies to the samples that follow" replaces "apply at
      sample k"
    - Works for a free-running kernel: nothing is written from the side
- **Why FIFOs Only?** (new)
    - Figure: two timelines of the same kernel, one with stalls and a deep
      FIFO, one with none; outputs land on different cycles, but the output
      sequence underneath is identical
    - Outputs depend only on the order and values of the inputs
    - Stalls, FIFO depths and latency change *when*, not *what*
    - Timing re-enters only where you put it deliberately (next slide)
- **Multiple Kernels** (new, pointing to later in the class)
    - Figure: three kernels chained by FIFOs, plus a two-input merge in front
      of one of them, the merge highlighted as "timing enters here"
    - This unit uses one kernel; there, registers would also have worked
    - With several free-running kernels there is no single "start" to hide
      behind: prefer the stream-only pattern
    - Timing-dependent blocks -- a first-come merge, a shared memory port -- are
      fine when latency allows; they are chosen, not a back door
- **Analogy to Multi-Threading** (new)
    - Figure: left, two threads both writing one shared variable, with a red
      cross; right, two threads each with a private box and a mailbox, with a
      green check. Caption: the Go proverb, "Don't communicate by sharing
      memory; share memory by communicating."
    - Mapping table, if it fits (otherwise put it in the notes):

      | Hardware | Multi-threaded software |
      |---|---|
      | Free-running kernel | Thread (actor) |
      | Kernel's internal state | Private variables |
      | AXI4-Lite register written mid-run | Shared variable written without a lock |
      | Host-activated kernel with registers | Set config, start thread, join |
      | Command / response FIFO | Message queue / reply |
      | Queue merge, shared memory port | Shared mailbox, shared resource |

    - Name it the Actor model. Do not frame it as KPN or as HLS DATAFLOW; the
      course does not teach DATAFLOW.

Section 4:  Implementing Command-Response IPs in Vitis

- AXI4-Stream details and TLAST:  keep slides 40–43
- Command-response example:  keep slides 44–46
- Serialization:  keep slides 47–54
- **Hand-Written vs. Schema-Generated Serialization** (new, before the demo)
    - Figure: left, `poly32.cpp`'s packing and unpacking of one field, the same
      bit range written twice; right, the `PolyRespFtr` class from
      `poly_schema.py` with an arrow to the generated header, the testbench and
      the Python model
    - Hand-written: every field's layout lives in two places, kept in step by hand
    - Schema: defined once; kernel, testbench and model cannot disagree
- Demo:  slide 55; add one line under "What to watch for": the kernel is
  `ap_ctrl_none` -- no start or done -- so coefficients can change only by
  sending a new command
- Choosing an Interface:  slide 56, with the tagline changed from "Registers to
  configure an IP; streams to feed it" (which contradicts section 3) to
  something like "Registers for a host-activated job; streams for anything that
  runs free." Check the table's "Control" row says the same.

## Error handling: match the demo

The slides already match the demo, so slides 44–46 and 50 stay as they are:

- Every response ends with a `PolyRespFtr`: `nsamp_read` (16 bits) and a
  3-bit `error` (`poly_schema.py`: `NO_ERROR`, `TLAST_EARLY_CMD_HDR`,
  `NO_TLAST_CMD_HDR`, `TLAST_EARLY_SAMP_IN`, `NO_TLAST_SAMP_IN`, `WRONG_NSAMP`)
- The hand-written kernels (`poly32.cpp`, `poly64.cpp`) report the error only
- The general kernel (`poly.cpp`) also drains the input to the next TLAST so
  the next command starts aligned -- slide 46's "the general kernel also
  recovers"

New slides in section 3 should not contradict this: no slide should say the
kernel halts on error, or that status is read over AXI4-Lite.

## Open questions

None.  Ready to edit the slides.
