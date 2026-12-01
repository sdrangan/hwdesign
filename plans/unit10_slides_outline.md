# Unit 10 slides: outline (draft)

Deck: `units/unit10_pipelining/pipelining.pptx` (new; systolic arrays move to
unit 11). Same conventions as unit 9's `sharedmem.pptx`: short titles, bullets
with one level of sub-bullets, a one-line takeaway box at the bottom of each
slide, PRACTICE / SOLUTION pairs with a "Common error" box, a "Measured: ..."
footer on every slide that quotes cycles, and "Homework in the LLM grader:
Unit 10 > ..." lines where a problem exists.

Running example: **scatter**, `y[ind[i]] = x[i]`, then **scatter-add**,
`y[ind[i]] += x[i]`, in the last section. See `unit9_10_memory_pipelining.md`
for the wider plan.

## Deck sections

Restructured 2026-11-29: four sections, scatter-add dropped (the lecture is long enough; the
blocks-or-streams practice still raises the read-modify-write).

1. **The sequential kernel** (motivation; detailed below)
2. **Load, compute, store as tasks**, on streams, no memory: `demos/scatter`'s
   `scatter_stream` (three tasks, `s_in` -> load -> compute -> store -> `s_out`).
   Ping-pong and ring buffers, the task code, task-level latency and II, the
   job header as descriptor. Built: slides 21-47.
3. **Memory in the pipeline**: the same three tasks with memory behind them,
   `scatter_pipe`. Built 2026-11-30: slides 48-65. Option A (load and store own
   `m_axi` directly: Section 2's pattern, explained as a sketch, not built) vs
   Option B (movers); why movers anyway (unit 9's reasons); the pattern is
   general (decoupled access/execute, AXI DataMover's command/data/status with
   TAG, NVMe command IDs); the five-task graph; side-band vs in-band descriptor;
   the job's path; done means in memory; the control task; what changed from
   Section 2; measured stream vs pipe (II 1,035 vs 1,123, latency 2,072 vs
   2,241). Practice pairs (hands-on, replacing the first draft's "A second read
   port" and "In-band or side-band"): "Commands for a histogram pipeline"
   (HistCmd -> HistDesc, MemRCmd, MemWCmd; byte addresses -> word offsets) and
   "Timing a job through the movers" (two jobs, 20-cycle read latency: II 120,
   100 with outstanding requests). Homework Q8-Q9.
4. **Deadlock**. Built 2026-11-30: slides 66-78. Concrete first: subtract the
   mean as split/mean/subtract with a depth-2 bypass (N <= 3 works, N = 512
   hangs, C sim passes since its streams are unbounded); two fixes (a bypass of
   depth N, or Q2(b)'s block design, a chain). Then the rule: a circular wait
   needs a cycle in the undirected multigraph of channels (one channel can't be
   both empty and full); three shapes (reconvergence, feedback, parallel
   channels); the scatter's load-compute pair is parallel channels, safe only
   because a block holds a whole job (x as a FIFO deadlocks unless the job goes
   first); starvation (token counts, the refused job); a checklist; practice
   "A host and a server" (slides 76-78: a host that sends every command
   before reading any response, walked through for njobs = 3 and 8; deadlock
   for njobs > depth(cmd) + depth(resp) + 1), homework Q10; a unit summary
   slide. The earlier four-case practice, "Finding deadlocks", stays in the
   homework only, as Q11.

Unit 9 makes promises this deck has to keep:
- two buffers (slide 20, "Block 2 holds A while it receives B");
- sizing streams and avoiding deadlock (slide 52);
- the descriptor sent with the data (slides 39–40);
- "Unit 10 builds (c)" (slide 61);
- credit between kernels (slide 76): section 5, or say plainly it moves to
  unit 11.

## Section 1: The sequential kernel

Goal: the students see load, compute and store as three separate periods in
one job, measure how idle each resource is, and find that only overlapping
jobs fixes it. There is no scatter-add yet and no new Vitis mechanism: the
kernel has the same three-task shape as `hist_simple`.

### 1. Title
Unit 10: Task-Level Pipelining. ECE-GY 6463, same subtitle as unit 9.

### 2. Learning objectives
- Identify the load, compute and store phases of a block kernel and why each
  needs a local buffer
- Compute each resource's utilization and a job's time from a timing model
- Build a task pipeline whose jobs overlap, with ping-pong buffers
- Predict its period from the busiest port or stage, and balance it
- Pipeline a read-modify-write loop (scatter-add) to II = 1
- Recognise and avoid deadlock in free-running task pipelines

Footer line, like unit 9's: "Unit 9's data movers, transactions and
`hls::task` are used throughout."

### 3. Outline
The six sections above, section 1 highlighted.

### 4. Where Unit 9 Left Off
- `hist_simple`: one kernel task between two data movers
- One job at a time: read, bin, write, wait, respond
- The read port sat idle 92 cycles a job while the counts were written
- Figure: reuse `unit09_sharedmem/figs/hist_timeline_simple.png`

Takeaway: *The adaptors ran at once; the jobs never did.*

Note: the histogram's store is only 32 words, so overlap bought it just 1.13×
at n = 512 (unit 9 slide 61). We need a kernel whose store is as big as its
load.

### 5. A New Running Example: Scatter
- `y[ind[i]] = x[i]` for i = 0 … n−1
- Figure: n = 8, arrows from `x` to `y` labelled by `ind`
- Side by side with **gather**, `y[i] = x[ind[i]]`:
  - a gather reads at random;
  - a scatter writes at random.
- Where they show up:
  - channel interleavers and de-interleavers;
  - FFT bit reversal;
  - matrix transpose;
  - packet reordering;
  - sparse matrices;
  - GPU scatter/gather.
- For now `ind` is a **permutation**: every `y[j]` is written exactly once

Takeaway: *Cheap arithmetic, hard memory: every write lands somewhere
unpredictable.*

Aside (small box): on a CPU, every `y[ind[i]]` can miss the cache. In fabric,
`y` lives in block RAM and each write takes one cycle.

### 6. Why Scatter Needs a Block
- `x` and `ind` arrive in order: they can stream
- `y` is written at random, so it must be held on chip (unit 9 slide 7: "share
  when … out of order")
- The store cannot start until the last write: any `y[j]` might be the last
  one written
- So the job has three periods: load, compute, store
- n is bounded by the block: n ≤ N_MAX words (say 1024; 4 KB of BRAM)

Takeaway: *The block is why LCS has an L: a stream cannot be written
backwards.*

### 7. Scatter: Command and Response
- `ScatterCmd`:
  - `ind_addr`, `x_addr`, `y_addr` (word offsets, as in unit 9);
  - `n`;
  - `job_id`.
- Response, as in the histogram: `job_id`, `status`
- n > N_MAX is refused: nothing is read or written, but it still gets a
  response
- One element per 32-bit word, `ind` and `x` in separate arrays

Takeaway: *Same pattern as the histogram: a command in, three buffers in
memory, a response out.*

### 8. The Kernel: One Task
- Diagram: `t_rd` → `scatter_simple` → `t_wr`, colour-mapped like unit 9
  slide 51
- One task runs the whole job, step by step:
  - load `ind` into `ind_buf`;
  - load `x` into `x_buf`;
  - scatter into `y_buf`;
  - store `y_buf`;
  - wait for `MemComplete`;
  - respond.
- Two read commands on one read port: `ind`, then `x`

Takeaway: *Nothing new in Vitis: unit 9's shape with a different kernel.*

### 9. The Kernel: Load and Scatter (code)
- Two `MRCmd`s, then two `II = 1` loops into the buffers
- The scatter loop: `y_buf[ind_buf[i]] = x_buf[i]`, II = 1. It is a plain
  write with no read-modify-write, so there is no carried dependence (contrast
  this with section 6)
- Side note: the compute could be fused into the `x` load (scatter as each `x`
  arrives). That saves n cycles, but the store still waits. It returns as a
  practice part.

### 10. The Kernel: Store, Wait, Respond (code)
- An `MWCmd`, then n words of `y_buf` on `wr_data`
- Wait for `MemComplete`, then respond (the same reason as unit 9 slide 54)
- Only after the response does the task read the next command

Takeaway: *Every word of the job passes through one task, one phase at a
time.*

### 11. One Job, Phase by Phase
- Timeline, one row per resource (read port, kernel, write port):
  - load `ind`: L + n;
  - load `x`: L + n;
  - scatter: n;
  - store: n, then the write's B latency and the response.
- Job ≈ 2(L + n) + n + n + tail ≈ 4n + 2L + tail
- Measured figure: from `demos/scatter` `scatter_simple` under XSI (to be
  built), in the style of unit 9 slide 55

Takeaway: *Three periods, one after another: each resource works in only one
of them.*

### 12. Who Is Busy, and When
- Utilization = busy cycles / job cycles, for each resource:
  - read port ≈ 2n / 4n = 50%;
  - kernel compute ≈ n / 4n = 25%;
  - write port ≈ n / 4n = 25%.
- A Gantt figure with the idle stretches hatched, as in unit 9 slide 59
- The read port is the busiest, and it is still idle half the time

Takeaway: *Every resource is idle most of the job.*

### 13. Back to Back: One Job at a Time
- Job 2's load waits for job 1's response
- Period = the whole job time, ≈ 4n
- If the phases could overlap across jobs, the rule from unit 9's flow slides
  applies: add up each port's transfers, and the largest sets the rate
  - read port 2n, compute n, write port n, so the period is ≈ 2n: about 2×
- Figure: the same three rows, three jobs, serial against overlapped (sketch)

Takeaway: *The read port could take a new job every 2n cycles; the kernel
lets it take one every 4n.*

### 14. Why Not Just Speed Up the Compute?
- Unroll the scatter by 4 (units 7–8): compute n → n/4
- The job goes from 4n to 3.25n, only 1.23×
- Fusing the compute into the load: 4n → 3n, 1.33×
- Neither touches the read port's 2n, which is the real floor
- Amdahl: the phase you speed up is a quarter of the job

Takeaway: *Making one phase faster shortens the job a little; overlapping
jobs moves the period to the bottleneck.*

### 15. PRACTICE: Where the Time Goes
A scatter kernel as on slide 8. The first word of each read comes L = 20
cycles after its command, then one a cycle. After the scatter, the store takes
n cycles, the write's last B comes 30 cycles later, and the response 10 after
that. Take n = 512.

- (a) The time for one job, and for 10 jobs back to back
- (b) The utilization of the read port, the compute and the write port
- (c) The period if load, compute and store overlapped across jobs. What sets
  it?
- (d) The job time if the scatter is fused into the `x` load. Does it change
  (c)?
- (e) The job time with the scatter unrolled by 4. Compare the speedup with
  (c)'s

### 16. SOLUTION
Check these numbers before they go on a slide.

- (a) Load `ind` 532, load `x` 532, scatter 512, store 512 + 30 + 10 = 552:
  2,128 per job, 21,280 for 10 jobs
- (b) Read 1,064 / 2,128 = 50%. Compute 512 / 2,128 = 24%. Write 552 / 2,128
  = 26%
- (c) max(1,064, 512, 552) = 1,064 cycles, about 2.0×. The read port sets it:
  two loads over one bus
- (d) 532 + 532 + 552 = 1,616, 1.32×. (c) is unchanged: the read port still
  carries 1,064
- (e) 2,128 − 384 = 1,744, 1.22×, against 2.0× for overlapping

Common error box: *Adding the overlapped phases' times instead of taking the
largest. Overlap gives the max, not the sum.*

Possible second box, on (c): *Forgetting that both loads share one read port.
The two loads overlap with the compute, not with each other.* This sets up
section 5's second read bundle.

### 17. The Demo: Scatter, One Task
- `cd demos/scatter`
- `python scatter_build.py --design simple`
- Under XSI: a measured three-job timeline like slide 59 of unit 9
- `--design pipeline` shows sections 2–4's version; the slide points ahead to
  it

Takeaway: *Next: give load, compute and store their own tasks.*

## Section 2: Load, compute, store as tasks (draft, 2026-11-29)

Slide numbers continue from section 1 (20 slides). Section 2 is the structure: the tasks, what
crosses between them, and the buffer that joins them. Section 3 is the timing of the whole
pipeline (measured period 1,123), section 4 the descriptor and framed movers in depth.

The task graph starts as **three tasks** (load, compute, store); control, the movers and
response are added only on the task-graph slide.

### 21. One Task per Phase
Section 1's single task beside three: load, compute, store. Each phase can work on a different
job. Takeaway: *to overlap jobs, the phases must be separate hardware that runs at once.*

### 22. What Crosses Between the Tasks?
The local arrays of the sequential kernel become channels between tasks. A stream (FIFO) or a
block?

### 23. Stream or Block?
- `y` must be a block: the compute writes `y[ind[i]]` in any order, the store reads in order.
- `ind` must be a block: all of `ind` arrives before any `x` (homework Q2(c)).
- `x`: a block in the demo; whether it must be is the practice question.
- Takeaway: *a block when the reader's order differs from the writer's.*

### 24. The Ping-Pong Buffer
The general idea, before any Vitis: two buffers, the writer fills one while the reader empties
the other, then they swap. Used everywhere: double-buffered displays (front/back frame buffer),
DMA into a buffer pair, audio I/O, GPU shared-memory tiles, a NIC's descriptor rings. One
buffer would serialise writer and reader, which is section 1's kernel.

### 25. Ownership: Acquire and Release
Each buffer is owned by exactly one side at a time. The protocol, in general terms:
- writer: **acquire** an empty buffer (wait if none), fill it, **release** it as full;
- reader: **acquire** a full buffer (wait if none), use it, **release** it as empty.
Vitis spells these `hls::write_lock` / `hls::read_lock`; the lock's scope is the acquire to the
release.

### 26. In Hardware: One Two-Port BRAM
Taken from the RTL Vitis generated for `ind_blk`
(`proj_pipe/sol/syn/verilog/scatter_pipe_ind_blk_RAM_AUTO_1R1W.v`, ~100 lines, quotable):
- One two-port memory of 2N words (`..._memcore`). Writer (initiator) on port 0 at
  `{i_address0, iptr}`, reader (target) on port 1 at `{t_address0, tptr}`. The buffer index is
  the address **LSB** in Vitis (either bit works; the MSB is easier to draw, so draw the MSB and
  footnote what Vitis does). No copying: a swap moves a pointer.
- Control is three registers: `iptr` (the buffer the writer owns), `tptr` (the reader's),
  `count` (full buffers). Writer side: `i_full_n` out, `i_write` in (release = push, advances
  `iptr`, `count++`). Reader side: `t_empty_n` out, `t_read` in (release = pop, advances
  `tptr`, `count--`). Acquire is simply waiting on `i_full_n` / `t_empty_n`.
- The two ports never address the same buffer at once, so there is nothing to arbitrate:
  ownership *is* the arbitration.
- Figure: the memory split in two, the two ports, `iptr`/`tptr`, `count`, the four handshake
  signals.

### 27. The Signals Over Time
A waveform for four jobs with load time L and compute time C (L > C, as in the scatter):
`iptr`, `tptr`, `count`, `i_full_n`, `t_empty_n`, `i_write`, `t_read`, the writer's and reader's busy intervals, and where each
waits. Ideally measured: the PIPO handshake signals of `ind_blk`/`x_blk` from the XSI VCD of
`scatter_pipe`, with a "Measured:" footer. Shows: the reader starts one block behind the writer;
the slower side sets the pace; the faster side waits on its flag.

### 28. PRACTICE: Ping-Pong Timing
Writer takes L cycles per block, reader C. (a) With one buffer, cycles for J jobs? (b) With
two? (c) When does the writer stall, and on which signal? (d) A case where L and C alternate
(e.g. 100/300 jobs): does two buffers still reach the average rate? Candidate third homework
question.

### 29. SOLUTION
(a) J(L + C). (b) about L + C + (J−1)·max(L, C). (c) when C > L, on `full_n`: both buffers full.
(d) no: with alternating times, two buffers lose cycles each switch, which motivates slide 30.
Common error: assuming two buffers make the pair run at the *faster* side's rate.

### 30. The Ring Buffer: K Buffers
- K > 2 buffers in a ring: write and read pointers mod K, a count of full buffers. Ping-pong is
  K = 2; a FIFO is the ring with blocks of one word.
- The punchline from slide 26's RTL: it already *is* a ring. `iptr`/`tptr` wrap at a
  `BufferCount` parameter; ping-pong is that module with `BufferCount = 2`.
- More buffers do **not** raise the average rate (still the slower side); they absorb
  *variation* in job times, as a deeper FIFO does.
- Cost: K·N words of BRAM, and K jobs of latency in flight.
- Vitis: `hls::stream_of_blocks<block_t, K>`; the depth defaults to 2
  (`template<typename T, int DEPTH=2>` in Vitis 2025.1's `hls_streamofblocks.h`).

### 31. `hls::stream_of_blocks`
The Vitis spelling of slides 24–26: declaration, `write_lock` in the load task, `read_lock` in
the compute task, the lock released at the end of its scope. Three pairs in the scatter: `ind`,
`x`, `y`.

### 32. The Task Graph
Now the full graph: control, read mover, load, compute, store, write mover, response; FIFOs and
the three block pairs. Phase tasks in the section 1 colours, the rest grey.

### 33–35. The Load, Compute and Store Tasks (code)
One slide each, from `demos/scatter/pipe/scatter_*.h`.

### 36. Every Task Needs the Job
`n`, `y_addr`, `status`: a small header in front of each job's data (section 4 does it
properly). Refused and bad-index jobs pass every task with `n = 0`, keeping the block pairs in
step.

### 37. A C-Simulation Trap
The C model hands a block over at the writer's *acquire* (slide 25's terms make this easy to
say). Send the header after the blocks are full. C sim and RTL can disagree both ways.

### 38. PRACTICE: Blocks or Streams?
(a) Could `x` be a FIFO? What would that tie together? (b) If `ind` and `x` arrived interleaved,
which blocks could go? (c) For scatter-add, does anything change?

### 39. SOLUTION

### 40. Where We Are Going
The tasks exist; section 3 measures how much they overlap.

Open question: section 2 is now ~20 slides. Slides 24–31 could be their own section ("Ping-pong
and ring buffers") between the current sections 2 and 3.

## Open items

- [x] `demos/scatter` `seq` design (`scatter_seq.py`, 2026-11-29): passes C
      sim and XSI. Measured at n = 512: a job takes 2,240 cycles (load 1,116,
      compute 515, store 607); busy: read port 49%, compute 23%, write port
      26%; overlapped bound 1,101, about 2.03×. Table in
      `demos/scatter/README.md`, figure in `results/seq/timeline.png`. Slide
      17's command is `python scatter_seq.py`.
- [x] The pipelined design, `scatter_pipe.py` (2026-11-29): five task bodies plus the two framed
      movers, ping-pong `stream_of_blocks`, and one `ScatterDesc` per job. Passes C sim and XSI.
      n = 512 back to back: a job every 1,123 cycles against 2,240 (1.99×). Read-port bound:
      1,104 busy. Latency of one job: 2,267 against 2,240. Figure:
      `results/pipe/compare.png`, the same three jobs through both designs.
- [ ] Section 2 slide: in C simulation, `stream_of_blocks` hands a block over at the writer's
      *acquire*. Send the descriptor after the block is filled (see `demos/scatter/README.md`).
      This is a good "C sim passes ≠ hardware correct, and vice versa" point.
- [ ] Scatter-add (section 6).
- [x] Section 1 built (2026-11-29): `tools/build_taskpipelining_slides.py` →
      `units/unit10_taskpipelining/taskpipelining.pptx` (+ `.pdf`), 18 slides, every number read
      from `demos/scatter/results`. Changes from the outline above:
      - slide 14 uses "a scatter that takes no time at all" (1.30×), not "unroll by 4": an
        unrolled scatter needs banked y, which comes later;
      - the practice pair is now the homework's questions (2026-11-29), replacing "Where the
        Time Goes": "Overlapping load, compute and store" (avg2), practice and full solution;
        and "Which phases can overlap", with only part (a), Reverse, solved on the slide;
        parts (b)–(d) are left to the homework in hwdesign-soln
        `units/unit10_taskpipelining/prob/taskpipelining.xml`;
      - slide 18, "Where We Are Going", shows `compare.png` as the section's close.
- [x] `docs/demos/scatter/` (2026-11-29): `index.md`, `seq.md`, `pipe.md`, `pipe_tasks.md`,
      linked from unit 10 in `docs/nyu/units.md`. Still to do: add the deck's PDF/pptx links to
      `units.md` when it is published, and a scatter-add page with section 6.
- [x] Section 2 built (2026-11-29): slides 21–41, as drafted above, with the ping-pong material
      in the middle (24–31).  Changes from the draft:
      - slide 27 is **measured**, not drawn: `results/pipe/pingpong_steady.png` (ind_blk, jobs
        7–9) from the back-to-back VCD, which already dumps every PIPO handshake signal;
      - a new slide 28, "A Stall Travels Backwards" (`pingpong_stall.png`, jobs 2–4): job 2's
        1,024-word store holds the compute's y release, the compute holds x, the load waits on
        x_blk's i_full_n for 741 cycles;
      - both figures come from `scatter_timing.pingpong_figures`, called by the pipe timing step;
        events in `results/pipe/pingpong.json`;
      - found in the RTL and the trace: i_full_n gates the *release* and drops once one block
        waits (count = K − 1); Vitis releases a task's blocks together at the end of its job (the
        load releases ind_blk one cycle before x_blk), not at each lock's scope end. Both are on
        the slides (26, 32);
      - the practice timing numbers (slides 29–31) come from a model of that control: 2 blocks
        reach max(L, C); alternating 200/600 against 400 needs 3 blocks.
- [ ] Sections 3–6 of the deck.
- [ ] N_MAX and the word layout: one element per 32-bit word (as in unit 9),
      not the interleaver's two per 64-bit word.
- [ ] Slide 9: show the three explicit loops (recommended: it matches the LCS
      split to come) and keep fusion as a practice part.
- [ ] Decide whether slide 14 stays in section 1 or moves to section 3 as
      "why overlap and not unrolling".
- [ ] Credit between kernels (unit 9 slide 76's promise): section 5 or unit 11.
- [ ] Optionally cross-check against the Waveflow interleaver (a gather, the
      same cost shape): ≈151 cycles per read firing, ≈302 cycles/job
      reader-bound (`pysilicon/docs/examples/interleaver/rtltiming.md`).
