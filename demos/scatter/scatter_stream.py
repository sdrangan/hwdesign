"""Build the streaming scatter, ``scatter_stream`` (unit 10, section 2).

The same job as ``scatter_seq`` -- ``y[ind[i]] = x[i]`` -- with load, compute and store as
separate ``hls::task``s joined by ping-pong blocks (``hls::stream_of_blocks``), and no memory:
each job's header, indices and samples arrive on one stream, ``s_in``, and its header and
outputs leave on another, ``s_out``.  Consecutive jobs overlap: while job k is scattered, job k+1
is loaded and job k-1 is stored.  The timing step measures each task's busy time, the II and the
latency from the RTL, and draws the ping-pong handshake.

``scatter_pipe`` is the same three tasks with memory behind them (section 3).

    python scatter_stream.py                         # everything: C sim, synthesis, XSI, timing
    python scatter_stream.py --through verify_csim   # C simulation only
    python scatter_stream.py --list-steps

Outputs land in results/stream/.  Steps are skipped when their inputs have not changed.  See
scatter_build.py for the steps, and stream/scatter_stream.cpp for the tasks.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scatter_build import Design, run  # noqa: E402

STREAM = Design(name="stream", kernel="scatter_stream", src="stream", probes="stream",
                loops=("DRAIN", "LOAD_IND", "LOAD_X", "SCATTER", "STORE"))

if __name__ == "__main__":
    run(STREAM, "The streaming scatter: load, compute and store as tasks, on streams.")
