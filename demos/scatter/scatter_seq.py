"""Build the sequential scatter, ``scatter_seq`` (unit 10, section 1).

A job computes ``y[ind[i]] = x[i]``.  One kernel task runs each job in three phases, one after
another -- load ind and x into on-chip buffers, scatter buffer to buffer, store y and wait for
the write's completion -- between Waveflow's two plain data movers.  Jobs never overlap.  The
timing step measures each phase from the RTL and reports how idle each resource is: the
motivation for the rest of unit 10.

    python scatter_seq.py                         # everything: C sim, synthesis, XSI, timing
    python scatter_seq.py --through verify_csim   # C simulation only
    python scatter_seq.py --list-steps

Outputs land in results/seq/: verify_*.json, synth.json, timing_*.md/.json, timeline.png.
Steps are skipped when their inputs have not changed.  See scatter_build.py for the steps.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scatter_build import Design, run  # noqa: E402

SEQ = Design(name="seq", kernel="scatter_seq", src="seq", probes="seq",
             loops=("LOAD_IND", "LOAD_X", "SCATTER", "STORE"))

if __name__ == "__main__":
    run(SEQ, "The sequential scatter: one task, load, compute and store in turn.")
