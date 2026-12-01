# Units reorganization: reaching HLS sooner

Status: planned, to start after the Fall 2026 semester ends.

## Motivation

The course covers one unit a week. The units are built bottom-up: logic → FSMs
→ fixed point → processor interfaces → FIFOs → timing → loop pipelining →
unrolling → shared memory → task pipelining → arrays. In one semester that
order barely reaches unit 11. Several topics a student needs before designing
a real accelerator are still left over, such as software control, arbiters,
concurrent modules, and systolic arrays beyond an introduction.

HLS only starts paying off at unit 7. Units 1–6 have about 340 slides, and much
of that material is either repeated or not needed for HLS:

- **The two-cycle / pipelined quadratic is taught twice:** in unit 2 (slides
  28–31) and again in unit 6 (slides 57–64).
- **Number representation is taught twice:** in `review_numbers.pptx` and in
  unit 1 (slides 10–36).
- **IEEE-754 internals** (unit 3, slides 10–23) are not used later. HLS students
  need to know why floating point is expensive, not how subnormals work.
- **Unit 4 is three topics in one:** memory addressing (needed in unit 9), the
  AXI4-Lite handshake (AXI-Stream uses the same valid/ready handshake), and the
  first HLS material (needed early).

The goal is **not** to skip the hardware underneath. Students cannot understand
HLS pipelining without knowing that the tool builds an FSM, that registers mark
off cycles, and that combinational delay sets the clock. The goal is to teach
exactly that model, all in one place, and reach the first HLS kernel by week 3
instead of week 7. The three units this frees go to the topics listed above.

### What students need underneath HLS

1. **Registers mark off cycles.** Logic between registers settles within one
   clock period.
2. **Combinational delay sets the clock.** A long chain misses timing or needs a
   slower clock.
3. **An FSM sequences work across cycles.** This is what HLS builds from a loop.
4. **Adding registers splits a path into stages that can overlap.** That overlap
   is pipelining; latency and II (initiation interval) follow from it.

New units 1–2 teach these ideas; every later unit builds on them.

### Target student

Someone from a signal-processing or wireless background with no hardware
experience. By the end they should be able to design a well-structured
accelerator: a streaming filter or channelizer, an FFT, beamforming or MIMO
matrix operations, a systolic matrix multiply. Each should be pipelined,
unrolled, fixed-point sized, tiled through memory, driven from software, and
measured against a throughput bound. Timing closure on large designs,
control-heavy kernels (LDPC or polar decoders), multi-clock systems and
verification at scale are left for a second course.

## Proposed order

Ten units at one a week, leaving the rest of the semester for exams and
project presentations. The course intro (old 0) shares week 1 with new unit 1.

| New | Topic | Built from (old units) |
|---|---|---|
| 1 | Numbers in hardware | 0 + 1, plus fixed point from 3 |
| 2 | Cycles, registers and the critical path | 2 + 6 |
| 3 | Streaming interfaces and the first HLS kernel | 5, plus the HLS introduction from 4 |
| 4 | Pipelining | 7 |
| 5 | Unrolling, memory and precision | 8, plus precision from 3 |
| 6 | Kernels and shared memory | 9, plus memory addressing from 4 |
| 7 | Task-level pipelining | 10 |
| 8 | Threads, DMA and software control | new; some material from 9–10 |
| 9 | Arbiters and multiple modules | new; the interconnect section from 9 |
| 10 | Systolic arrays | 11, expanded |

**The project starts at unit 8.** By then students have the whole single-kernel
toolkit. Units 8–10 add the system pieces (software control, several modules
sharing resources, a systolic compute stage), and each one can go straight
into the project.

## Contents per unit

### New 1 — Numbers in hardware (old 0 + old 1 + fixed point from old 3)

Fixed point belongs here, not later. It is an integer with an implied scale
factor, so it reuses the two's-complement, truncation, saturation and shift
rules just taught. The middle of the course also depends on it: `ap_fixed`
or the `fixp` helpers appear in the `timing`, `stream`, `pipeline`,
`loopopt_inclass`, `unroll_inclass`, `fir`, `conv2d`, `histogram` and `scatter`
demos and in the `cubic` lab.

- **Course intro (old 0)** shares the week, shortened.
- **Keep:** logic vectors and bitwise operations (old 1: 6–9); two's complement
  as modulo arithmetic (10–15, trimmed); truncation, saturation and overflow
  rules for add and multiply (17–27); logical and arithmetic shifts (30–36,
  trimmed); a combinational module, ReLU + Linear (38–42), with SystemVerilog
  taught as a language to read rather than write fluently.
- **Add from old 3:** why integers aren't enough and why floating point is
  expensive in hardware (8–9, 24; 2–3 slides); fixed point, Q notation, add and
  multiply widths, casting (26–37).
- **Cut:** `review_numbers.pptx`; IEEE-754 internals (old 3: 10–23), or make
  them optional reading.
- **Moves later:** choosing precision, MSE and the piecewise-function example
  (old 3: 39–51) go to new unit 5.

This is the densest week. It fits only if `review_numbers.pptx` and the IEEE
detail are cut.

### New 2 — Cycles, registers and the critical path (old 2 + old 6)

This one unit covers the four ideas above and leads straight into pipelining.

- **From old 2:** limits of combinational logic, the clock, the counter (4–7);
  state, the register model, the FSM view (9–16); the synchronous ReLU + Linear
  and its FSM description (23–27); the more complex example and the two-cycle
  design (28–31), taught **once**.
- **From old 6:** propagation delay and series timing (4–21, trimmed); critical
  path (33–35); setup time, clock-to-Q, register-to-register paths, maximum
  clock frequency (37–46); synchronous STA of ReLU + Linear (49–56); the
  quadratic in one, two and three stages, ending with latency vs. throughput
  (57–64). This replaces the old 2 version of the same example.
- **Keep for the end:** timing diagrams from Vitis VCD (old 6: 66–71). Tie it to
  a Vitis schedule report and a co-simulation waveform, so students see the
  same ideas in HLS's own output before they write HLS.
- **Cut:** blocking vs. non-blocking (old 2: 17); multi-path timing detail,
  typical delay tables and hold time (old 6: 22–32, 47), trimmed to the
  minimum.
- **Moves to a lab handout:** testbenches (old 2: 36–41).

### New 3 — Streaming interfaces and the first HLS kernel (old 5 + HLS intro from old 4)

Streaming is the more natural first interface: data arrives continuously, as
from an ADC, a camera or a network. The first HLS kernel should be a stream.

- **Open with the HLS introduction from old 4 (41–52):** HLS vs. RTL, the Vitis
  flow, the board and target architecture, kernel types, the host-activated
  execution model, Waveflow's Python model first.
- **Then old 5:** FIFOs, ordering and timing, write stalls (6–15); AXI4-Stream
  and backpressure (22–27); **the streaming filter as the first HLS kernel**
  (28), replacing the scalar-function demo.
- **Add a short AXI4-Lite section (3–4 slides)** for control and status: a
  register map, one handshake timing diagram, and what `s_axilite` generates.
  It is still needed for start/status in the command-response pattern, in the
  `cmdresp` and `rootsolve` labs, and in the `fifoif` and `vector_mult` demos.
- **Then old 5:** limits of pure streaming and the command-response pattern
  (30–42); packetization with TLAST (44–47); command and response messages and
  serialization (48–60); choosing an interface (61).
- **Rewrite the motivation:** old 5 opens with "The Cost of a Register
  Interface" and "Where the Time Goes" (4–5), which recap unit 4. Motivate from
  continuous data instead; the AXI-Lite comparison becomes a short aside.
- **Shrink or move:** FIFO sizing, producer/consumer rates and queueing theory
  (old 5: 9–10, 16–20). Keep the intuition here; FIFO depth becomes a real
  design decision in new unit 7.
- **Cut:** most of the AXI4-Lite protocol detail (old 4: 28–39); stalls and
  throughput analysis move to the AXI-Stream handshake.

Unit 5 is already 61 slides, so this week is full. If it runs over, the
serialization material (old 5: 51–59) is the part to trim.

### New 4 — Pipelining (old 7)

Mostly unchanged. It already opens from the pipelined quadratic, which now ends
new unit 2.

- **Trim:** "Why Use Vitis HLS?" (24), now covered in new unit 3.
- **Check:** the recap slides (4–10) against the end of new unit 2, so the
  quadratic is not taught a third time.

### New 5 — Unrolling, memory and precision (old 8 + precision from old 3)

- **Unchanged:** unrolling, the memory bottleneck, array partitioning, the float
  sum, the FIR loop nest, the stereo lab.
- **Add from old 3 (39–51):** choosing precision, MSE, the piecewise-function
  example, framed as an optimization: fewer bits means less area and more
  parallel lanes per DSP budget.

### New 6 — Kernels and shared memory (old 9 + memory addressing from old 4)

Old 9 already opens with addressable memory, so unit 4's memory material joins
it there.

- **Add from old 4 (4–26):** byte vs. word addressing, RAM architecture, address
  maps, global vs. local addresses, internal vs. external memory, register maps.
  Merge with old 9's own "Addressable Memory" (4) rather than stacking them.
- **Move out to new 9:** the interconnect section (old 9: 11–29: masters and
  slaves, bus vs. crossbar topologies, the crossbar-or-bus demo). That makes
  room for the memory-addressing material, and new 9 is where several modules
  sharing an interconnect becomes the topic. Keep a short "masters, slaves and
  transactions" summary here (13–16), since the histogram kernel needs it.
- **Check:** old 9's "Review: AXI4-Lite Write Protocol" (65) is no longer a
  review. Either teach it there or drop it in favor of AXI4-Full alone.
- The rest is unchanged; see `unit9_10_memory_pipelining.md`.

### New 7 — Task-level pipelining (old 10)

Unchanged. Pick up the FIFO-depth and producer/consumer-rate material that new
unit 3 deferred, where it applies to ping-pong and ring buffers.

### New 8 — Threads, DMA and software control (new)

Units 6–7 already teach the hardware half: `hls::task` (old 9: 49–52), data
movers, the slave adaptor, a job from the host's side, several jobs in flight
(old 9: 70–78), and the control task (old 10). This unit adds the **software
half** and should build on that material, not repeat it.

- **Threads.** Free-running tasks vs. host-activated kernels, revisited now that
  students have built both. Several kernels running at once; the host as one
  more concurrent agent. Analogy to software threads (old 5: 42 started this).
- **DMA.** Data movers seen from software: descriptors, scatter-gather, buffer
  allocation and alignment, cache coherence and why the host must flush or
  invalidate. Compare with the Waveflow data movers from units 6–7.
- **Software control.** A host driver: writing the register map, launching a
  job, polling vs. interrupts, queuing jobs from software, error handling with
  the IDs and error codes from new unit 3 (old 5: 50).
- **End to end.** Measure the speedup including software overhead: launch
  latency, data transfer, and when the accelerator stops being worth it for
  small jobs. This is the measurement every project needs.
- **Lab / project start.** Drive an existing kernel (histogram or scatter) from
  software, end to end.

Students should see the **PYNQ interface**: `Overlay`, MMIO register access,
`allocate` for DMA buffers, and the DMA driver. Whether the lab runs in
simulation, on a board, or both depends on what Waveflow supports when the
work starts; see Open decisions.

### New 9 — Arbiters and multiple modules (new + interconnect from old 9)

- **From old 9 (11–29):** interconnects, masters and slaves, bus vs. crossbar,
  half-duplex blocks, the crossbar-or-bus demo, "parallelism, not latency".
- **Arbiters.** Several masters, one resource: fixed priority, round robin,
  fairness and starvation, arbitration latency. An arbiter as a small FSM,
  using new unit 2's model. Merging several streams into one in HLS.
- **Sharing resources inside a kernel.** Several tasks contending for one
  memory port or one compute unit, and what HLS does when two loops want the
  same BRAM.
- **Multiple modules as a system.** Composing kernels into a chain or graph,
  balancing their rates, and the deadlock rules from new unit 7 applied across
  modules.
- **Running example: a signal-processing chain**, for example an FFT feeding a
  channel estimator, or a channelizer feeding per-channel filters. This is
  where the signal-processing engines fit (FFT butterflies and stages, CORDIC,
  complex fixed point): they make the multi-module example concrete, and they
  are good project starters for students from a wireless background.

### New 10 — Systolic arrays (old 11, expanded)

- **From old 11:** matrices and row-major storage, the naive implementation and
  its two problems, partitioning and row buffers, fan-out, the reduced-fan-out
  design, systolic arrays, tiling (all 36 slides).
- **Expand:** dataflow choices (weight-, output- and input-stationary), sizing
  an array against DSP and memory bandwidth, and a systolic array as the
  compute stage of a tiled load-compute-store pipeline from new unit 7.
- **Close with the application:** the transformer-accelerator lecture
  (`Lecture 11_ Transformer LLM Accelerators Spring 2026.pdf`) as motivation
  and as a source of project ideas.
- **Fix:** the title slide says "Unit 10 Arrays and Matrix Multiplications".

### Project

Starts at new unit 8 and ends with presentations. Students build an accelerator
on the template they've used since new unit 3: a streaming or load-compute-store
kernel, driven from software, with its speedup measured against a throughput
bound. Starters: `fir`, `conv2d`, `stereo`, matrix multiplication, an FFT, and
the signal-processing chain from new unit 9.

## Knock-on work

- **Problem sets.** Each old unit's `prob/` set and its LLM Grader unit has to
  follow its slides. Problems on IEEE-754 internals, blocking assignments and
  AXI4-Lite timing drop out; fixed-point problems move into new unit 1. New
  units 8–9 need problem sets; old 9's interconnect problems move to new 9.
- **`cubic` lab.** It is built on the old 4 register-map example ("Example: The
  Cubic IP", 22–25). Either convert it to a streaming kernel or move it after
  new unit 3's AXI-Lite section. The cubic is also the demo kernel in old 7 and
  old 8, so check those still read correctly.
- **Demos.** `scalar_fun` stops being the first HLS demo. Keep it as the
  AXI-Lite example, or retire it. The `xbar` demo moves with the interconnect
  section to new 9. New 8–10 need demos.
- **Recaps and cross-references.** Every "Recall", "Review" and "Recap" slide
  that points at a moved unit has to be checked: old 5: 4–5, 35; old 7: 4;
  old 9: 65.

## Decisions

- **Renumber everything.** Unit folders, LLM Grader units, `materials.xml` and
  every cross-reference follow the new numbering. Do it as one pass before
  editing slides, so slide edits happen in the folders they will end up in.
- **New unit 9 uses a signal-processing example.** The specific chain is still
  open (below).
- **New unit 8 should show students the PYNQ interface.** That means the
  Python-side `Overlay`, register access, DMA and buffer allocation.

## Open decisions

- **Unit 8: simulation, board or both?** Check what Waveflow supports when the
  work starts: whether a host-side driver can run against the XSI simulation,
  and how close that can look to PYNQ. If simulation can't show it, students
  run the unit 8 lab on a board. One option is to simulate first and then run
  the same Python driver on PYNQ, if Waveflow's host API can mirror PYNQ's.
- **Unit 9's signal-processing chain.** The FFT is the obvious choice, but its
  data access is hard: the stride changes at every stage and the output is in
  bit-reversed order. That difficulty could itself be the lesson (several
  modules sharing banked memory, with arbitration). If it's too much for one
  week, a channelizer (polyphase filter bank followed by a small FFT, or
  per-channel filters) or a CORDIC-based chain keeps the signal-processing
  flavor with simpler access patterns. Also decide whether the engines are
  built in lecture or left for projects.
