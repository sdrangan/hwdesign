---
title: Example Projects
parent: Project
nav_order: 6
has_children: true
---

# Example Projects

## Bandwidth, compute and bit width: a Hamming decoder in six builds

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

### How the autograder scored it

The example was graded by the same AI grader and the same [final-project rubric](../final.md) your
submission will be, three times independently. Two runs gave it full marks:

| Rubric item | Points |
|---|---|
| a. Computation clearly defined | 2 / 2 |
| a. Interfaces and messages defined | 2 / 2 |
| b. Architecture described | 2 / 2 |
| b. Task-level pipelining | 2 / 2 |
| b. Efficiency inside each task | 2 / 2 |
| c. Functional verification evidence | 4 / 4 |
| c. Performance and resources against the goals | 3 / 3 |
| d. Reproducibility and automation | 3 / 3 |
| d. Cluttered or incomplete repository (deduction) | 0 |
| **Total** | **20 / 20** |

From the grader's feedback: *"The submission connects its specification, implementation and
measured results convincingly. Particularly strong are the explicit RTL output-count checks and the
use of measured job periods, not just requested loop II, to evaluate throughput."* Every point it
awarded cites a file and often line numbers, which is why the evidence has to be in the repository
and not only in your head.

The third run gave 17: it took 2 points for an interface document that "contradicts the hardware"
and 1 for a reporting script "inconsistent with the current build code". Both describe the
*previous* version of the repository. That run was graded seconds after the push, and GitHub's
raw-file cache was still serving the old files. Two lessons follow. **Push well before the
deadline**, not in its last minutes. And the grader really does compare your documents with your
code: a document left over from an earlier design costs points even when the code is right.

Take the structure and the level of evidence from it, not the topic. A project of yours should ask
a question of its own and answer it with measurements, the way this one does.
