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

1. **The sequential kernel** (motivation; detailed below)
2. **Load, compute, store as tasks**: local blocks, `hls::stream_of_blocks`
3. **Overlapping jobs**: ping-pong, throughput = the slowest stage (unit 9's
   crossbar rule, `max(B1, B2, B3)`), latency vs. period
4. **The descriptor travels with the data**: the framed reader and writer,
   completion that names its job
5. **Balancing and deadlock**: the stage that bounds the period, a second read
   bundle, FIFO depth, why a hang is not a wrong answer
6. **Scatter-add**: pipelining a read-modify-write (II, forwarding, banked
   accumulators); the histogram was one all along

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
      - the practice adds "10 jobs pipelined" (first job + 9 periods, 1.82×);
      - slide 18, "Where We Are Going", shows `compare.png` as the section's close.
- [x] `docs/demos/scatter/` (2026-11-29): `index.md`, `seq.md`, `pipe.md`, `pipe_tasks.md`,
      linked from unit 10 in `docs/nyu/units.md`. Still to do: add the deck's PDF/pptx links to
      `units.md` when it is published, and a scatter-add page with section 6.
- [ ] Sections 2–6 of the deck.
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
