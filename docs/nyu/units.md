---
title: Course Units
parent: NYU class
nav_order: 1
has_children: true
---
# Course Units

The units for Fall 2026, in the order they are taught. Each unit has a lecture,
one or more demos you can run yourself, and problems on the
[AI Grader portal](../ai_tools/autograder.md), where you can submit them for
feedback. Most units also have a [lab](../labs/), built and graded on your own
machine and submitted to Gradescope. Units 10 and 11 are still being revised.

* Course Introduction
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit00_course_intro/course_intro.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit00_course_intro/course_intro.pptx)
  * [Software and hardware set-up](../support/)
* Unit 1:  Data Types and Combinational Logic
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit01_basic_logic/basic_logic.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit01_basic_logic/basic_logic.pptx)
  * [Review of number systems](https://github.com/sdrangan/hwdesign/tree/main/units/unit01_basic_logic/review_numbers.pdf), from a previous class
  * Demo:  [Integers, overflow and bit packing in SystemVerilog](../demos/datatypes/)
  * Lab:  [Pseudo-random number generator](../labs/prng/)
* Unit 2:  Sequential Logic and Finite State Machines
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit02_fsm/fsm.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit02_fsm/fsm.pptx)
  * Demo:  [Simple scalar functions in SystemVerilog](../demos/simp_fun/)
  * Lab:  [Division by conditional subtraction](../labs/subc/)
* Unit 3:  Floating and Fixed-Point Arithmetic
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit03_fixp/fixp.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit03_fixp/fixp.pptx)
  * [In-class exercise](https://github.com/sdrangan/hwdesign/tree/main/units/unit03_fixp/fixp_inclass.ipynb)
  * Demo:  [Fixed-point design in SystemVerilog](../demos/fixp/)
  * Lab:  [Fixed-point implementation of a cubic](../labs/cubic/)
* Unit 4:  Bus Basics and Memory-Mapped Interfaces
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit04_procif/procif.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit04_procif/procif.pptx)
  * Demo:  [A simple AXI4-Lite interface in Vitis HLS](../demos/procif/)
  * Lab:  [A root-solving accelerator in Vitis HLS](../labs/rootsolve/)
* Unit 5:  FIFOs and Streaming Interfaces
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit05_fifo/fifo.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit05_fifo/fifo.pptx)
  * Demo:  [A streaming filter with AXI4-Stream](../demos/stream/)
  * Demo:  [A command-response polynomial IP](../demos/fifoif/)
  * Mini-project:  [Command-response accelerator](../labs/cmdresp/), built with an AI agent
* Unit 6:  Timing and Critical Paths
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit06_timing/timing.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit06_timing/timing.pptx)
  * Demo:  [Timing and the clock](../demos/timing/)
  * In-class exercise:  [Beat the schedule](../demos/timing/synth_inclass.md)
* Unit 7:  Pipelining
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit07_loopopt/loopopt.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit07_loopopt/loopopt.pptx)
  * Demo:  [Pipelining a polynomial loop](../demos/loopopt/), part 1
  * In-class exercise:  [One read per iteration](../demos/loopopt/inclass.md)
* Unit 8:  Loop Unrolling and Memory
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit08_unroll/unroll.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit08_unroll/unroll.pptx)
  * Demo:  [Unrolling the polynomial loop](../demos/loopopt/unroll.md), and the memory bottleneck
  * Demo:  [Unrolling a sum](../demos/loopopt/reduction.md)
  * Demo:  [FIR: nested loops](../demos/fir/)
  * In-class exercise:  [Unrolling a dot product](../demos/loopopt/inclass_unroll.md)
  * Lab:  [Stereo depth](../labs/stereo/)
* Unit 9:  Kernels and Shared Memory
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit09_sharedmem/sharedmem.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit09_sharedmem/sharedmem.pptx)
  * Shared memory and interconnects; reaching memory through a data mover, with commands and
    completions; free-running kernels built from `hls::task`s; AXI4 under the hood; and
    memory-mapped queues, so a host can send a kernel its jobs
  * Demo:  [Crossbar or shared bus](../demos/xbar/), area and throughput of AMD's interconnect
  * Demo:  [Histogram](../demos/histogram/), a free-running kernel on Waveflow's data movers:
    [one job at a time](../demos/histogram/simple.md), and the same kernel
    [behind memory-mapped queues](../demos/histogram/mmqueue.md)
* Unit 10:  Task-Level Pipelining
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit10_taskpipelining/taskpipelining.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit10_taskpipelining/taskpipelining.pptx)
  * Load, compute and store as overlapping tasks, in four steps: the sequential kernel and
    its idle resources; three tasks on streams, joined by ping-pong and ring buffers, with
    task-level latency and II; memory behind the tasks, through data movers, with the job
    carried with its data; and deadlock, found by looking for cycles and counting tokens
  * Demo:  [Scatter](../demos/scatter/), y[ind[i]] = x[i], in three designs:
    [one phase at a time](../demos/scatter/seq.md),
    [three tasks on streams](https://github.com/sdrangan/hwdesign/tree/main/demos/scatter#designs),
    and [three tasks with memory behind them](../demos/scatter/pipe.md)
  * Demo (reference):  [Histogram, overlapped](../demos/histogram/pipeline.md), the unit 9
    histogram with consecutive jobs overlapping, one descriptor per job
* Unit 11:  Arrays and Matrix Multiplication
  * Lecture:  [[PDF]](https://github.com/sdrangan/hwdesign/tree/main/units/unit11_arrays/arrays.pdf) [[pptx]](https://github.com/sdrangan/hwdesign/tree/main/units/unit11_arrays/arrays.pptx)
  * The cost of a matrix product and its arithmetic intensity; broadcast, fanout and the delay
    line; systolic arrays, stepped cycle by cycle in both dataflows (weight-stationary, as in
    Google's TPU, and output-stationary, as in Waveflow), and how one tile is fed and timed;
    tiling in two stages: tiles the size of the array, their reads, writes and compute, and how
    they pipeline (read, compute, drain and write, with shadow registers), then two-level tiles
    held on chip, which cut the reads, and panels of K, which trade operand memory for the
    tile's sums; output- against weight-stationary, counted; the TPU v1 case study and its roofline, and an H100's
    Tensor Cores for contrast; Waveflow's
    systolic engine against its compute, input and output bounds, and why a 16 × 16 array misses
    timing; load, compute and store over tiles
  * [Animations](https://github.com/sdrangan/hwdesign/tree/main/units/unit11_arrays/figs) of the
    3 × 3 example: `sys_ws.gif` and `sys_os.gif`
  * Demo:  [Systolic](../demos/systolic/), the engine in pysim against its three bounds
  * Demo (reference):  [Scatter](../demos/scatter/), unit 10's load, compute and store tasks
* [Design project](../projects/)
