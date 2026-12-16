---
title: Hamming Decoder
parent: Example Projects
grand_parent: Project
nav_order: 1
---

# Bandwidth, compute and bit width: a Hamming decoder in six builds

The [Hamming decoder example](https://github.com/sdrangan/hwdesign-work-test/tree/main/example_projects/hamming_decoder)
is a complete final project, laid out in a GitHub repository the way yours will be. It is small
enough to read in an afternoon, and it shows how the pieces of a [final submission](../final.md)
fit together: a specification written as code, a design whose choices are explained, verification
at three levels, and every number traced to the report it comes from.

**The IP** decodes the extended (8,4) Hamming code, the code behind ECC memory, by maximum
likelihood. A host streams log-likelihood ratios (LLRs) in on a 64-bit bus; the IP correlates each
codeword's eight LLRs against all 16 codewords and returns the four data bits of the best. Three
free-running tasks do the work:

* **`load`** regroups the codewords from a bus word into the number the decoder takes a clock.
* **`corr`** computes the 16 metrics of each codeword, `U` codewords a clock; the ±1 multiplies become
  adds and subtracts.
* **`dec`** takes the argmax of each with a comparison tree and packs the decisions four to a word.

**The question** is how the LLR width `B` and the parallelism `U` trade error rate, throughput and
area. A 64-bit bus word carries one codeword at 8 bits, two at 4 and four at 2, so the width caps
the throughput: the *bandwidth* limit. The unroll `U`, the codewords the decoder handles a clock,
sets how much of that is used: the *compute* limit. The same source is built six ways, `B` and `U`
template parameters of the HLS and `HwParam`s of the Python model, and the project measures each:

| build | `b8u1` | `b4u1` | `b4u2` | `b2u1` | `b2u2` | `b2u4` |
|---|---|---|---|---|---|---|
| codewords a clock | 0.96 | 0.96 | 1.90 | 0.96 | 1.90 | 3.61 |
| loss at BLER 1e-3 | 0.00 dB | 0.06 dB | 0.06 dB | 0.84 dB | 0.84 dB | 0.84 dB |
| LUT | 1,674 | 1,308 | 2,044 | 1,089 | 1,557 | 2,437 |

* **Bit width**: at one codeword a clock, four bits save 22% of the LUTs for 0.06 dB, and two bits
  save 35% for 0.84 dB. Halving the width saves well under half, because the metrics are `B + 4`
  bits wide and the control does not shrink at all.
* **Bandwidth**: eight-bit LLRs cannot go past one codeword a clock however much logic is built;
  four a clock are possible only at two bits.
* **Compute**: lanes are cheap once the fixed logic is paid for. At two bits, four lanes give 3.8
  times the throughput for 2.2 times the LUTs.

It also shows two lessons worth knowing before your own project. **csynth's resource estimates can
mislead**: here they are about twice Vivado's and barely change with the width, so run Vivado
synthesis before you draw a conclusion about area. And **per-job overhead shows once nothing is
idle**: a few cycles a job cost 4% at one codeword a clock and 9% at four.

What to look at, by grading category:

| Category | Where to look |
|---|---|
| a. IP interface definition | `hd.py` (the golden model and every message, as code) and `docs/interfaces.md` (every port and field, bit by bit, at every width) |
| b. IP design | `docs/theory.md` (what an error-correcting code is, the mathematics, and why the width sets the error rate, the area and the bandwidth) and `docs/design.md` (the architecture, the unroll, where the area and the time go, and the alternatives considered and not built) |
| c. Verification and evaluation | `docs/python.md` (the pysim model and the BLER curves at each width), `docs/verification.md` and `tests/`: the RTL matches the Python model on every scenario of every build; `results/` has the synthesis reports and the throughput |
| d. Organization and documentation | `docs/index.md` (an overview, the six builds' results, and the goals) and `README.md` (one command to rebuild everything, and a map of the repo) |

## How the autograder scored it

The example was graded by the same AI grader and the same [final-project rubric](../final.md) your
submission will be, four times independently. Three runs gave it 20 of 20. The full grading of the
latest run is below, exactly as the grader wrote it, except that its links to the files it cites
are removed.

### Summary

The strongest feature is traceability: the interface contract, task implementation, output-count checks, and reported measurements reinforce one another. Your measured job period demonstrates actual stage overlap rather than relying only on task declarations. Preserve this evidence-to-source organization as the design evolves.

| Part | Points |
|---|---|
| a. IP interface definition | 4 / 4 |
| b. IP design | 6 / 6 |
| c. Verification and evaluation | 7 / 7 |
| d. Organization and documentation | 3 / 3 |
| **Total** | **20 / 20** |

### Rubric evaluation

| Criteria | Points | Evaluation |
| --- | --- | --- |
| a. Computation clearly defined | 2.0 / 2.0 | hd.py, lines 3–15, specifies sixteen signed correlations over eight LLRs, followed by argmax with lowest-index tie breaking. docs/interfaces.md defines signed 2-, 4-, and 8-bit inputs and four-bit decisions carried in uint8 lanes; src/hd_corr_task.h specifies B+4-bit metrics. This precisely defines the computation and its data types. |
| a. Interfaces and messages defined | 2.0 / 2.0 | docs/interfaces.md specifies the 64-bit input and two 32-bit output streams, command/response fields, payload packing, TLAST framing, and job ordering. gen/hamming_decoder_bits2_unroll4.cpp, lines 13–21, confirms the port widths, AXI4-Stream pragmas, and ap_ctrl_none interface. |
| b. Architecture described | 2.0 / 2.0 | docs/design.md, lines 26–42, maps load → corr → dec and explains regrouping, metric calculation, decision packing, and status generation. The three corresponding src/hd_*_task.h bodies implement those responsibilities, and gen/hamming_decoder_bits2_unroll4.cpp, lines 22–28, connects them through cw and met streams. |
| b. Task-level pipelining, or one task that suffices | 2.0 / 2.0 | The generated b2u4 top instantiates three concurrent hls::task objects connected by depth-four streams, rather than sequential whole-job calls. results/timing_b2u4.csv shows steady 71-cycle completion spacing for 256-codeword jobs, supporting overlap rather than serialization of three approximately 64-cycle data loops. |
| b. Efficiency inside each task | 2.0 / 2.0 | docs/design.md explains how U parallel lanes and bus packing determine throughput, and why partitioning, constant-sign arithmetic, and comparison trees support II=1. Source confirms PIPELINE II=1 in LOAD/CW/DEC, complete array partitioning, and unrolled lane/arithmetic loops; the opened b2u4 Pipeline_LOAD, Pipeline_CW, and Pipeline_DEC csynth reports each confirm achieved II=1. |
| c. Functional verification evidence | 4.0 / 4.0 | tests/test_hd.py, lines 39–43 and 224–232, checks output burst counts and exact array equality against the golden model on both RTL outputs. docs/verification.md covers noiseless/noisy inputs, ties, extreme LLRs, partial words, consecutive jobs, and malformed jobs. results/tables.md and results/summary.json report matching expected/received counts across all configurations; the opened results/reports/compare_b2u4_test.json and compare_b2u4_err_last.json both contain empty mismatch lists. |
| c. Performance and resources against the goals | 3.0 / 3.0 | docs/index.md explicitly compares results with throughput, 250 MHz clock, and resource goals. Cross-checks of results/timing_b2u4.csv and results/reports/synth_b2u4_util.rpt / synth_b2u4_timing.rpt confirm a 71-cycle period versus a 65-cycle floor (9.23% overhead), 2,437 LUTs, 1,242 FFs, zero DSP/BRAM, and +1.591 ns synthesis slack at 4 ns. The documentation identifies the substitute synthesis device and lack of place-and-route, appropriately limiting the evidence. |
| d. Reproducibility and automation | 3.0 / 3.0 | README.md, lines 22–35, documents prerequisites and commands for pytest, full rebuilding, and report generation. hd_build.py implements code generation and build dependencies for synthesis, RTL comparison, and analysis; tools/report.py collects measurements and copies their source reports into results/. Automation covers both testing and building. |
| d. Cluttered or incomplete repository (deduction, up to −1) | 0.0 | The inspected files are clearly separated into documentation, task sources, generated tops, tests, tools, and cited results. README.md identifies disposable build directories as uncommitted, and tools/report.py explains why the retained reports are evidence; no deduction is warranted from the material inspected. |

### Grader's notes

- **Difficulty and scope:** This is a compact computation—sixteen eight-input correlations and a sixteen-way decision per codeword—but a substantial parameterized hardware study across six width/parallelism configurations. Architectural decisions include three concurrent streaming tasks, width-dependent packing, exact metric widths, replicated arithmetic, and fatal-error propagation; the quantization/BLER-versus-area investigation extends the project beyond simply demonstrating pipelining and unrolling.
- **Where the time goes:** For b2u4 with 256 codewords, load, corr, and dec each process 256/4 = 64 data iterations at II=1; extrapolating the opened Pipeline_LOAD/CW/DEC csynth summaries gives approximately 66/67/67 cycles for their isolated pipeline modules, before surrounding protocol work or stalls. The decision task is the job-period bottleneck: results/timing_b2u4.csv shows steady status spacing of 71 cycles, including response/status handling. That period is close to one stage's service time, not the approximately 200-cycle sum, confirming overlap; exact full-task load/corr service times would require internal task-boundary timestamps. The most promising fixed-job-size improvement is to restructure src/hd_dec_task.h to overlap inter-job control handling with data processing, reducing the documented decision-stage overhead.
- **What to improve before the final submission:** No missing scored requirement was identified, so these are robustness improvements rather than necessary point-recovery changes. In tests/test_hd.py and hd_build.py, add randomized output backpressure and reset-after-error RTL scenarios, then commit their count-checked results; docs/verification.md explicitly identifies these coverage gaps. In docs/index.md, qualify the clock goal's 'met' entry as synthesis-only on the substitute device, keeping that limitation directly beside the result rather than relying on the later caveat.

### Overall

All four parts earn full credit under the rubric: (a) the computation and stream contracts are precise; (b) the documented concurrent architecture and efficiency choices are supported by source and synthesis schedules; (c) verification includes exact comparisons and output counts, with performance/resources traced to reports and compared against goals; and (d) documented automation covers rebuilding and testing. The inspected evidence supports these awards, while the project clearly discloses its remaining RTL coverage and physical-implementation limitations.

### What to learn from the grading

Every point the grader awarded cites a file, and often line numbers: a design choice or a result
earns credit only when the evidence is in the repository. The grader also checks the documents
against the code. One of the four runs gave 17, taking 2 points for an interface document that
"contradicts the hardware" and 1 for a reporting script "inconsistent with the current build code".
Both described the *previous* version of the repository: that run was graded seconds after a push,
while GitHub was still serving cached copies of the old files. So **push well before the
deadline**, and do not leave a document behind from an earlier design: it costs points even when
the code is right.

Take the structure and the level of evidence from this project, not the topic. A project of yours
should ask a question of its own and answer it with measurements, the way this one does.
