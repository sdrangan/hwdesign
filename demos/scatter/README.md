# The `scatter` demo: task-level pipelining

A scatter accelerator: given `n` indices and `n` samples in memory, compute
`y[ind[i]] = x[i]` and write `y` back to memory. The output is written at random, so `y` has
to be held on chip until the last element lands. Each job therefore has three phases:
**load** `ind` and `x`, **compute** the scatter, **store** `y`. Unit 10 uses it to show why
those phases should run as separate, overlapping tasks.

Every kernel is free-running (`ap_ctrl_none`) and built from `hls::task`s. `seq` and `pipe`
reach memory only through Waveflow's data movers, as in unit 9's `histogram` demo; `stream` has
no memory at all, so the three tasks can be taught on their own (unit 10, section 2) before the
movers come back (section 3).

## Designs

| Design | Script | Directory | What it is |
| --- | --- | --- | --- |
| `seq` | `scatter_seq.py` | `seq/` | `scatter_seq`: one kernel task and the two plain movers. One job at a time, one phase at a time: load `ind` and `x` into buffers, scatter, store `y`, wait for the `MemComplete`, respond. |
| `stream` | `scatter_stream.py` | `stream/` | `scatter_stream`: load, compute and store tasks with ping-pong blocks between them, one stream in and one stream out, no memory. Each job's `ScatterJob` header heads its data on `s_in`, rides from task to task, and heads its result on `s_out`. Consecutive jobs overlap. |
| `pipe` | `scatter_pipe.py` | `pipe/` | `scatter_pipe`: the same three tasks with memory behind them: control, load, compute, store and response tasks on the framed movers, and one `ScatterDesc` per job. |

```
scatter_stream:
s_in -[job|ind|x]-> load ==ind_blk, x_blk==> compute ==y_blk==> store -[job|y]-> s_out
                       \---job_lc--->/            \---job_cs--->/
```

```
scatter_seq:
s_cmd -> +---------+ -MRCmd x2-> mem_r_stream (m_rd) -ind, x-+
         |         | <-------------------------------------+
         | scatter |
         |         | -MWCmd + y-> mem_w_stream_done (m_wr) --+
s_done <-+---------+ <-------------- MemComplete -----------+
```

```
scatter_pipe:
s_cmd -> control -[MemRCmd|desc|MemRCmd]-> mem_r_stream_framed -[desc|ind|x]-> load
                                               (m_rd)                           |
                        ind_blk, x_blk (ping-pong)  +---------------------------+
                                                    v
                                                 compute --desc--> store
                        y_blk (ping-pong)  ---------------------->   | [MemWCmd|desc|y]
s_done <- response <---desc--- mem_w_stream_framed_done <------------+
                                       (m_wr)
```

`scatter_pipe` has the structure of Waveflow's interleaver (`interleaver_inband`). The
interleaver is a gather, `Y[i] = X[P[i]]`, so its random access is a read of the `x` block.
Here it is a write into the `y` block. Both designs take the same `ScatterCmd` and send the
same `ScatterResp` on the same four ports, so they share the testbenches, the golden and the
jobs.

A job with `n > N_MAX` (1024) is refused before any read. A job with an index `>= n` is read
and scattered, but nothing is stored: it gets status `BAD_INDEX`. `ind` should be a
permutation. With a repeated index the last `x` wins, and a `y` word that no index names keeps
whatever the buffer held.

## Files

| File | What it is |
| --- | --- |
| `scatter_schema.py` | `ScatterCmd` and `ScatterResp`, as Waveflow data schemas |
| `scatter_golden.py` | the test jobs, the memory image, and the NumPy golden |
| `scatter_timing.py` | measures each job's phases and each resource's utilization from the waveform, and draws them |
| `scatter_build.py` | the build steps, shared by every design |
| `scatter_seq.py`, `scatter_stream.py`, `scatter_pipe.py` | the build for each design |
| `run.tcl` | the Vitis HLS script: `csim` or `synth` of one design per invocation |
| `seq/scatter_seq.cpp`, `seq/scatter_seq.h` | the sequential kernel |
| `stream/scatter_stream.cpp` | the streaming kernel's top: three `hls::task`s |
| `stream/scatter_types.h`, `scatter_load.h`, `scatter_compute.h`, `scatter_store.h` | its shared types and three task bodies |
| `pipe/scatter_pipe.cpp` | the pipelined kernel's top: seven `hls::task`s |
| `pipe/scatter_types.h`, `scatter_control.h`, `scatter_load.h`, `scatter_compute.h`, `scatter_store.h`, `scatter_response.h` | its shared types and five task bodies |
| `<design>/tb_scatter_<design>.cpp`, `<design>/tb_xsi_scatter_<design>.cpp` | each design's C simulation and XSI testbenches |

## Running it

In `hwdesign-venv`, with Vitis and Vivado 2025.1 installed:

```bash
python scatter_seq.py                          # everything, about 2 minutes
python scatter_seq.py --through verify_csim    # C simulation only, about 30 s
python scatter_stream.py                       # the three tasks on streams, about 2 minutes
python scatter_pipe.py                         # build seq first: its figure compares the two
```

`stream` is checked differently: it has no memory, so every word of `s_out` -- each job's
header and its `y` -- is checked against the golden. Its figures are `pingpong_steady.png` and
`pingpong_stall.png`, the measured ping-pong handshake (`pipe` draws the same pair).

The steps are `gen_include`, `vectors`, `csim`, `verify_csim`, `synth`, `xsi`, `verify_xsi`
and `timing`. After both simulations, every word of memory and every response is checked
against the golden. XSI runs twice: `back_to_back` (all commands queued at once) and
`isolated` (each job alone). The results land in `results/<design>/`: `timing_*.md`,
`synth.json`, and a figure, `timeline.png` for `seq` and `compare.png` for `pipe`.

There are nine test jobs:
- random permutations of 256, 512 and 1024 elements;
- the FFT's bit reversal;
- one job with an index past the end;
- one refused for its size;
- four of n = 512 in a row at the end, for the steady state.

## What it measures

`scatter_seq` under XSI, 100 MHz. The testbench memory answers in one cycle. Cycles are counted
from the command's last word.

| n | job | load | compute | store | read port busy | compute busy | write port busy | overlapped bound |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 256 | 1,152 | 572 | 259 | 319 | 48% | 22% | 25% | 557 (2.07×) |
| 512 | 2,240 | 1,116 | 515 | 607 | 49% | 23% | 26% | 1,101 (2.03×) |
| 1024 | 4,416 | 2,204 | 1,027 | 1,183 | 50% | 23% | 26% | 2,189 (2.02×) |

- **Load** runs from the first read command to the last `x` read; the kernel's two reads take
  turns on the one read port.
- **Store** runs from the write command to the `MemComplete`.
- **Overlapped bound** is the busiest resource, here always the read port. It is the period a
  pipeline that overlapped load, compute and store across jobs could reach.
- **Back to back** takes 17,239 cycles for the nine jobs, against 17,207 for the same jobs
  run one at a time: nothing overlaps.

Synthesis gives II = 1 for all four loops, 8 BRAM (the three buffers), and an estimated Fmax
of 137 MHz.

`scatter_stream`, the same jobs, n = 512 back to back:

| | `scatter_stream` |
| --- | --- |
| II: a job every | **1,035**: the load, 2n + 3 words of `s_in` at one a cycle |
| latency, first word in to last word out | 2,075 |
| per job, busy: load / compute / store | 1,035 / 517 / 518 |
| all nine jobs, back to back, against one at a time | 13,833 against 19,941 |
| BRAM, FF, LUT, est. Fmax | 12, 0.8k, 1.5k, 154 MHz |

A refused job's 2n words still cross `s_in`: a stream cannot skip them, so the load reads and
drops them.

`scatter_pipe`, the same jobs:

| | `scatter_seq` | `scatter_pipe` |
| --- | --- | --- |
| one job of n = 512, alone | 2,240 | 2,267 |
| a job every, n = 512 back to back | 2,240 | **1,123** (1.99×) |
| all nine jobs, back to back | 17,239 | 11,162 |
| per job, n = 512, busy: read port / load / compute / store / write port | | 1,104 / 1,103 / 516 / 557 / 576 |
| BRAM, FF, LUT, est. Fmax | 8, 2.4k, 3.3k, 137 MHz | 14, 4.2k, 5.5k, 111 MHz |

- **Latency.** A single job takes the same time as in `scatter_seq`, plus 27 cycles for the
  hand-offs between tasks. Pipelining buys throughput, not latency.
- **Throughput.** The period is set by the busiest resource, the read port. It carries both
  `ind` and `x`, so it is 1,104 busy cycles out of every 1,123. That is unit 9's rule (the
  largest sets the rate), and it is what `scatter_seq`'s overlapped bound predicted (1,101).
- **What would help next.** Unrolling the compute would not: it is already idle half of every
  period. A second read bundle, so `ind` and `x` arrive at once, would, and so would wider
  words.

### C simulation and `stream_of_blocks`

The load task forwards the descriptor *after* filling its blocks, and the compute task after
scattering. This matters for C simulation. Vitis's C model of `hls::stream_of_blocks`
(`hls_streamofblocks.h`) hands a block to the reader as soon as the writer *acquires* it, and
its `write_release` does nothing. That model assumes the writer finishes before the reader
runs, which free-running tasks break.

With the descriptor sent first, C simulation passed job 1 and then read half-filled `x` blocks.
The RTL was correct either way. Sending the descriptor last makes the descriptor the "blocks
are full" signal. It costs the hardware nothing, because the reader would wait for the block
anyway.
