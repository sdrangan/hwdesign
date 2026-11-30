"""The scatter kernel's command and response, as waveflow data schemas.

This file is the single source of their layout.  The build's ``gen_include`` step generates a
C++ header from each schema (``scatter_cmd.h``, ``scatter_resp.h``): a struct with the same
fields and ``read_stream`` / ``write_stream`` methods that pack it into 32-bit words.  The
Python side packs the commands and unpacks the responses with the same schemas, so the kernel,
the testbenches and the golden model cannot disagree about the bits.

A job computes the scatter ``y[ind[i]] = x[i]`` for ``i = 0 .. n-1``.  The command names three
buffers in memory -- the indices, the data and the output -- by **word offset**, not byte
address: the memory adaptors take word offsets (``MRCmd.addr``, ``MWCmd.addr``), and the
kernel's ``m_axi`` ports start at address 0 (``offset=off``).
"""
from __future__ import annotations

from enum import IntEnum

from waveflow.hw.dataschema import DataList, EnumField, IntField

#: Where the generated headers go, relative to this directory.
INCLUDE_DIR = "include"

#: The memory and stream word width, in bits.  One index, one sample or one output per word.
MEM_DW = 32

#: Word widths the generated headers support.  The adaptor headers need 32 and 64.
WORD_BW_SUPPORTED = [32, 64]

Word32 = IntField.specialize(bitwidth=32, signed=False, include_dir=INCLUDE_DIR)


class ScatterStatus(IntEnum):
    """What the response reports."""

    OK = 0
    N_TOO_LARGE = 1      # n > N_MAX: refused, nothing read and nothing written
    BAD_INDEX = 2        # some ind[i] >= n: read, but nothing written


ScatterStatusField = EnumField.specialize(enum_type=ScatterStatus, include_dir=INCLUDE_DIR)


class ScatterCmd(DataList):
    """One job: ``y[ind[i]] = x[i]`` for ``i < n``, every buffer a run of ``n`` words."""

    elements = {
        "job_id":   {"schema": Word32, "description": "Job ID, echoed in the response"},
        "ind_addr": {"schema": Word32, "description": "Word offset of the n indices"},
        "x_addr":   {"schema": Word32, "description": "Word offset of the n samples"},
        "y_addr":   {"schema": Word32, "description": "Word offset of the n outputs"},
        "n":        {"schema": Word32, "description": "Number of elements"},
    }
    include_dir = INCLUDE_DIR


class ScatterDesc(DataList):
    """scatter_pipe only.  The job descriptor: built once by the control task, then carried
    through the kernel in front of the job's data.

    It travels as a framed header ahead of ind (the read mover relays it), from the load task to
    the compute task to the store task, ahead of y (the write mover buffers it across the write),
    and comes back on the write mover's done stream once y is in memory.  Every task reads what
    it needs from it; only the compute task changes it, to mark a bad index.  A refused job
    carries ``n = 0`` and flows through every task anyway, so the blocks stay in step.
    """

    elements = {
        "job_id": {"schema": Word32, "description": "The command's job ID"},
        "status": {"schema": ScatterStatusField, "description": "OK, or why nothing is stored"},
        "n":      {"schema": Word32, "description": "Elements: 0 for a job refused for its size"},
        "y_addr": {"schema": Word32, "description": "Word offset of the n outputs"},
    }
    include_dir = INCLUDE_DIR


class ScatterResp(DataList):
    """Sent once per job, after its outputs are written (or once it is refused)."""

    elements = {
        "job_id": {"schema": Word32, "description": "The command's job ID"},
        "status": {"schema": ScatterStatusField, "description": "OK, or why nothing was written"},
    }
    include_dir = INCLUDE_DIR


class ScatterJob(DataList):
    """scatter_stream only.  A job's header on the streams, and its descriptor between tasks.

    On ``s_in`` it heads the job: ``n`` indices then ``n`` samples follow, and ``status`` is OK.
    The load task passes it to the compute task, which passes it to the store task, each after
    the blocks it hands over are full.  On ``s_out`` it heads the job's result, with the final
    ``status`` and ``n`` set to the number of output words that follow: ``n`` for a good job,
    0 for a refused one or one with a bad index.
    """

    elements = {
        "job_id": {"schema": Word32, "description": "Chosen by the host; echoed on s_out"},
        "status": {"schema": ScatterStatusField, "description": "OK in; the outcome out"},
        "n":      {"schema": Word32, "description": "In: elements.  Out: words that follow"},
    }
    include_dir = INCLUDE_DIR


#: The kernel's own messages.  The memory commands (MRCmd, MWCmd) come from waveflow.
SCHEMA_CLASSES = [ScatterStatusField, ScatterCmd, ScatterDesc, ScatterResp, ScatterJob]
