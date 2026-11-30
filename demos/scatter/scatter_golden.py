"""The test jobs, the memory they run in, and the NumPy golden they are checked against.

Every design runs the same jobs over the same memory image and is checked against the same
golden.  The memory is one array of 32-bit words.  Each job owns three consecutive runs of n
words -- its indices, its samples, its outputs -- and the outputs are pre-filled with a
sentinel, so a word the kernel never wrote is caught, not read as zero:

    words [a, a+n)        ind     the job's indices
    words [a+n, a+2n)     x       its samples
    words [a+2n, a+3n)    y       its outputs, sentinel-filled

The check compares the **whole** memory against the expected image -- the inputs unchanged,
each good job's y equal to the scatter, every other word untouched -- so a stray write anywhere
fails, not only a wrong output.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from scatter_schema import MEM_DW, ScatterCmd, ScatterResp, ScatterStatus

#: Must match seq/scatter_seq.h: the largest job, which is the size of each on-chip buffer.
N_MAX = 1024

MEM_WORDS = 16384
SENTINEL = 0xDEADBEEF


@dataclass
class Job:
    job_id: int
    n: int
    base: int                                   # word offset of ind; x and y follow
    ind: np.ndarray = field(repr=False)         # empty for a refused job
    x: np.ndarray = field(repr=False)
    note: str = ""

    @property
    def ind_addr(self) -> int:
        return self.base

    @property
    def x_addr(self) -> int:
        return self.base + len(self.ind)

    @property
    def y_addr(self) -> int:
        return self.base + 2 * len(self.ind)

    def status(self) -> ScatterStatus:
        if self.n > N_MAX:
            return ScatterStatus.N_TOO_LARGE
        if np.any(self.ind >= self.n):
            return ScatterStatus.BAD_INDEX
        return ScatterStatus.OK

    @property
    def ok(self) -> bool:
        return self.status() == ScatterStatus.OK

    def y(self) -> np.ndarray:
        """The golden: y[ind[i]] = x[i], in order of i, so a repeated index keeps its last x.
        A word no index names keeps the sentinel."""
        y = np.full(self.n, SENTINEL, dtype=np.uint32)
        for i, k in enumerate(self.ind):
            y[k] = self.x[i]
        return y

    def cmd(self) -> ScatterCmd:
        n_mem = len(self.ind)       # a refused job has no buffers: point them all at its base
        return ScatterCmd(job_id=self.job_id, ind_addr=self.ind_addr, x_addr=self.x_addr,
                          y_addr=self.y_addr if n_mem else self.base, n=self.n)


def bit_reverse(nbits: int) -> np.ndarray:
    """The FFT's bit-reversal permutation of 2**nbits elements."""
    k = np.arange(1 << nbits)
    r = np.zeros_like(k)
    for b in range(nbits):
        r |= ((k >> b) & 1) << (nbits - 1 - b)
    return r


def test_jobs(seed: int = 11) -> list[Job]:
    """Nine jobs back to back: three sizes of random permutation, a bit reversal, one with an
    out-of-range index, one refused for its size, and four of n = 512 in a row at the end."""
    rng = np.random.default_rng(seed)

    def bad_perm(n: int) -> np.ndarray:
        p = rng.permutation(n)
        p[37] = n                   # one index just past the end
        return p

    specs = [  # (n, the indices, what the job tests)
        (256, lambda n: rng.permutation(n), "a random permutation"),
        (1024, lambda n: rng.permutation(n), "the largest job: N_MAX"),
        (512, lambda n: bit_reverse(9), "the FFT's bit reversal"),
        (128, bad_perm, "ind[37] = n: refused after the read, nothing written"),
        (2000, None, "n > N_MAX: refused before any read"),
        (512, lambda n: rng.permutation(n), "a random permutation"),
        # Three more of the same size: with job 6, four equal jobs in a row, so a pipelined
        # design's steady-state period can be read off its responses.
        (512, lambda n: rng.permutation(n), "steady state"),
        (512, lambda n: rng.permutation(n), "steady state"),
        (512, lambda n: rng.permutation(n), "steady state"),
    ]
    jobs, addr = [], 0
    for k, (n, gen, note) in enumerate(specs):
        if gen is None:
            ind = x = np.zeros(0, dtype=np.uint32)
        else:
            ind = gen(n).astype(np.uint32)
            x = rng.integers(0, 1 << 32, n, dtype=np.uint64).astype(np.uint32)
        jobs.append(Job(job_id=k + 1, n=n, base=addr, ind=ind, x=x, note=note))
        addr += 3 * len(ind)
    assert addr <= MEM_WORDS
    return jobs


def memory_image(jobs: list[Job]) -> np.ndarray:
    """What the host writes before the first command: every job's ind and x, sentinel y."""
    mem = np.zeros(MEM_WORDS, dtype=np.uint32)
    for j in jobs:
        n = len(j.ind)
        mem[j.ind_addr:j.ind_addr + n] = j.ind
        mem[j.x_addr:j.x_addr + n] = j.x
        mem[j.y_addr:j.y_addr + n] = SENTINEL
    return mem


def expected_memory(jobs: list[Job]) -> np.ndarray:
    """The memory after every job: each good job's y written, nothing else changed."""
    mem = memory_image(jobs)
    for j in jobs:
        if j.ok:
            mem[j.y_addr:j.y_addr + j.n] = j.y()
    return mem


def cmd_bursts(jobs: list[Job]) -> list[np.ndarray]:
    """Each job's ScatterCmd, as the words that go on the command stream."""
    return [np.asarray(j.cmd().serialize(word_bw=MEM_DW), dtype=np.uint32) for j in jobs]


def cmd_words(jobs: list[Job]) -> np.ndarray:
    return np.concatenate(cmd_bursts(jobs))


def resp_nwords() -> int:
    return len(ScatterResp(job_id=0, status=ScatterStatus.OK).serialize(word_bw=MEM_DW))


def parse_responses(words: np.ndarray) -> list[tuple[int, int]]:
    k = resp_nwords()
    out = []
    for i in range(len(words) // k):
        r = ScatterResp().deserialize(np.asarray(words[i * k:(i + 1) * k]), word_bw=MEM_DW)
        out.append((int(r.job_id), int(r.status)))
    return out


def check(jobs: list[Job], mem_out: np.ndarray, resp_words: np.ndarray) -> list[str]:
    """Every word of memory and every response, in command order.  Returns the failures."""
    fails = []
    exp = expected_memory(jobs)
    mem_out = np.asarray(mem_out[:MEM_WORDS], dtype=np.uint32)
    if len(mem_out) != MEM_WORDS:
        fails.append(f"{len(mem_out)} memory words dumped, expected {MEM_WORDS}")
        return fails
    for j in jobs:
        n = len(j.ind)
        got, want = mem_out[j.y_addr:j.y_addr + n], exp[j.y_addr:j.y_addr + n]
        if not np.array_equal(got, want):
            bad = np.flatnonzero(got != want)
            what = "wrote its outputs, though refused" if not j.ok else "wrong outputs"
            fails.append(f"job {j.job_id}: {what}: {len(bad)} words differ, first y[{bad[0]}]: "
                         f"got {got[bad[0]]:#x}, expected {want[bad[0]]:#x}")
    stray = np.flatnonzero(mem_out != exp)
    in_y = np.zeros(MEM_WORDS, dtype=bool)
    for j in jobs:
        in_y[j.y_addr:j.y_addr + len(j.ind)] = True
    stray = stray[~in_y[stray]]
    if len(stray):
        fails.append(f"{len(stray)} words outside every y changed, first at {stray[0]}")
    if len(resp_words) != len(jobs) * resp_nwords():
        fails.append(f"{len(resp_words)} response words, expected {len(jobs) * resp_nwords()} "
                     f"({len(jobs)} responses)")
    resps = parse_responses(resp_words)
    exp_resps = [(j.job_id, int(j.status())) for j in jobs]
    if resps != exp_resps:
        fails.append(f"responses {resps}, expected {exp_resps}")
    return fails


# ------------------------------------------------------------ scatter_stream --
# The streaming design has no memory: each job goes in on s_in and its result comes out on s_out,
# each headed by a ScatterJob.  The same jobs, the same golden y.

def _job_words(job_id: int, status: ScatterStatus, n: int) -> np.ndarray:
    from scatter_schema import ScatterJob
    return np.asarray(ScatterJob(job_id=job_id, status=status, n=n).serialize(word_bw=MEM_DW),
                      dtype=np.uint32)


def job_nwords() -> int:
    return len(_job_words(0, ScatterStatus.OK, 0))


def in_bursts(jobs: list[Job]) -> list[np.ndarray]:
    """Each job as it goes on s_in: its header (status OK, its n), then n indices, then n
    samples.  A refused job's 2n words are there too -- a stream cannot skip them -- as zeros."""
    out = []
    for j in jobs:
        data = (np.concatenate([j.ind, j.x]) if len(j.ind)
                else np.zeros(2 * j.n, dtype=np.uint32))
        out.append(np.concatenate([_job_words(j.job_id, ScatterStatus.OK, j.n), data]))
    return out


def out_bursts(jobs: list[Job]) -> list[np.ndarray]:
    """Each job's result as it should come out on s_out: its header (the final status, and n set
    to the words that follow), then y for a good job, nothing otherwise."""
    out = []
    for j in jobs:
        y = j.y() if j.ok else np.zeros(0, dtype=np.uint32)
        out.append(np.concatenate([_job_words(j.job_id, j.status(), len(y)), y]))
    return out


def check_stream(jobs: list[Job], words: np.ndarray) -> list[str]:
    """Every word of s_out, job by job.  Returns the failures."""
    fails, k, h = [], 0, job_nwords()
    words = np.asarray(words, dtype=np.uint32)
    for j, want in zip(jobs, out_bursts(jobs)):
        got = words[k:k + len(want)]
        if len(got) < len(want):
            fails.append(f"job {j.job_id}: {len(got)} of {len(want)} words out")
            return fails
        if not np.array_equal(got[:h], want[:h]):
            fails.append(f"job {j.job_id}: header {got[:h].tolist()}, expected {want[:h].tolist()}")
            return fails                        # the rest cannot be aligned
        bad = np.flatnonzero(got[h:] != want[h:])
        if len(bad):
            fails.append(f"job {j.job_id}: {len(bad)} of {j.n} outputs differ, first y[{bad[0]}]: "
                         f"got {got[h + bad[0]]:#x}, expected {want[h + bad[0]]:#x}")
        k += len(want)
    if len(words) != k:
        fails.append(f"{len(words) - k} words after the last job")
    return fails


def stream_results(jobs: list[Job], words: np.ndarray) -> list[tuple[int, int, int]]:
    """(job_id, status, n) from each header on s_out, as far as the words go."""
    out, k, h = [], 0, job_nwords()
    while k + h <= len(words):
        jid, st, n = (int(w) for w in words[k:k + h])
        out.append((jid, st, n))
        k += h + n
    return out


def write_raw(path: Path, words: np.ndarray) -> Path:
    """Raw little-endian uint32: what the C simulation testbench reads."""
    path.parent.mkdir(parents=True, exist_ok=True)
    np.asarray(words, dtype="<u4").tofile(path)
    return path


def read_raw(path: Path) -> np.ndarray:
    return np.fromfile(path, dtype="<u4")


def summary(jobs: list[Job]) -> str:
    rows = ["  job  n     ind_addr  x_addr  y_addr  status       note"]
    for j in jobs:
        c = j.cmd()
        rows.append(f"  {j.job_id:<4} {j.n:<5} {c.ind_addr:<9} {c.x_addr:<7} {c.y_addr:<7} "
                    f"{j.status().name:<12} {j.note}")
    return "\n".join(rows)
