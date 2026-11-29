"""Build the pipelined scatter, ``scatter_pipe`` (unit 10, sections 2-4).

The same job as ``scatter_seq`` -- ``y[ind[i]] = x[i]`` -- with load, compute and store as
separate ``hls::task``s joined by ping-pong blocks (``hls::stream_of_blocks``), and one
descriptor per job riding in front of its data through Waveflow's framed movers.  Consecutive
jobs overlap: while job k is scattered, job k+1 is loaded and job k-1 is stored.  The timing
step measures each task's busy time from the RTL and the steady-state period, which the read
port bounds.

    python scatter_pipe.py                         # everything: C sim, synthesis, XSI, timing
    python scatter_pipe.py --through verify_csim   # C simulation only
    python scatter_pipe.py --list-steps

Outputs land in results/pipe/.  Steps are skipped when their inputs have not changed.  See
scatter_build.py for the steps, and pipe/scatter_pipe.cpp for the tasks.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scatter_build import Design, run  # noqa: E402

PIPE = Design(name="pipe", kernel="scatter_pipe", src="pipe", probes="pipe",
              loops=("LOAD_IND", "LOAD_X", "SCATTER", "STORE", "A2S", "S2A"))

if __name__ == "__main__":
    run(PIPE, "The pipelined scatter: load, compute and store as tasks, jobs overlapping.")
