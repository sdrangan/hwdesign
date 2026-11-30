"""The scatter demo's build steps, shared by every design.

A design's own script (``scatter_seq.py``, and later the pipelined one) names its kernel with a
:class:`Design` and calls :func:`run`; everything else lives here.  Each design builds into its
own directories -- ``proj_<design>/``, ``csim_proj_<design>/``, ``xsi_<design>/`` and
``results/<design>/`` -- so building one never touches another's output.  ``include/`` is
shared.  The steps:

    gen_include -> vectors -> csim -> verify_csim -> synth -> xsi -> verify_xsi -> timing

``gen_include`` writes ``include/``: ScatterCmd / ScatterResp from ``scatter_schema.py``, the
plain movers' MRCmd / MWCmd / MemComplete from Waveflow's schemas, and Waveflow's mover bodies
verbatim, the way its own generator copies them.  ``csim`` runs Vitis C simulation; ``synth``
runs C synthesis; ``xsi`` drives the synthesized RTL with Waveflow's AXI bus models and dumps a
waveform; ``timing`` measures each job's phases from it.  Every word of memory and every
response is checked against the NumPy golden after both simulations.

Requires the ``hwdesign-venv`` environment (the one with ``waveflow``) and Vitis/Vivado 2025.1.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import numpy as np

from waveflow.build.build import BuildConfig, BuildDag, BuildStep, SourceStep
from waveflow.build.cli import run_dag_cli
from waveflow.toolchain import toolchain

SOURCE_DIR = Path(__file__).resolve().parent
if str(SOURCE_DIR) not in sys.path:      # running from another directory
    sys.path.insert(0, str(SOURCE_DIR))

import scatter_golden as golden  # noqa: E402
import scatter_schema as schema  # noqa: E402


@dataclass(frozen=True)
class Design:
    """What a design's script selects.

    name    the design's short name: its directories are proj_<name>/, results/<name>/, ...
    kernel  the HLS top that is synthesized and driven under XSI, and the stem of its source
    src     the directory holding <kernel>.cpp, its headers and both testbenches
    loops   the synthesis loop labels to print the II of
    probes  which timing analysis reads its waveform: "seq", "pipe" or "stream"
            (scatter_timing.py).  "stream" also means the design has no memory: its jobs go in
            on s_in and come out on s_out, and that is what is checked
    """
    name: str
    kernel: str
    src: str
    probes: str
    loops: tuple[str, ...] = ()

    @property
    def stream(self) -> bool:
        return self.probes == "stream"


# ---------------------------------------------------------------- headers --
@dataclass(kw_only=True)
class GenIncludeStep(BuildStep):
    """Generate include/: the kernel's message headers and Waveflow's mover headers."""

    description = ("Generate include/: ScatterCmd/Desc/Resp, MRCmd/MWCmd/MemComplete, "
                   "MemRCmd/MemWCmd, the movers.")
    consumes = ["schema_py"]
    produces = {"include_dir": Path(schema.INCLUDE_DIR)}
    params: ClassVar[dict] = {}

    def run(self, config: BuildConfig, **_) -> dict:
        from waveflow.build.streamutils import MemStreamStep, StreamUtilsStep
        from waveflow.hw.dataschema import DataSchemaStep
        from waveflow.hw.mem_stream import MemRCmd, MemWCmd
        from waveflow.hw.mem_stream import SCHEMA_CLASSES as PLAIN_MOVER_SCHEMAS
        from waveflow.hw.mem_stream import WORD_BW_SUPPORTED as MEM_WORD_BW

        include_dir = config.root_dir / schema.INCLUDE_DIR
        shutil.rmtree(include_dir, ignore_errors=True)   # no stale header survives a rename
        inner = BuildDag()
        inner.add(StreamUtilsStep(output_dir=schema.INCLUDE_DIR))
        inner.add(MemStreamStep(output_dir=schema.INCLUDE_DIR))      # the mover task bodies
        # seq: the plain movers' MRCmd, MWCmd and MemComplete.
        for cls in PLAIN_MOVER_SCHEMAS:
            inner.add(DataSchemaStep(cls, word_bw_supported=MEM_WORD_BW,
                                     include_dir=schema.INCLUDE_DIR))
        # pipe: the framed movers' commands.  framed=True adds read_framed_stream /
        # write_framed_stream: a message on an internal stream with a `last` bit on its final word.
        for cls in (MemRCmd, MemWCmd):
            inner.add(DataSchemaStep(cls, word_bw_supported=MEM_WORD_BW,
                                     include_dir=schema.INCLUDE_DIR, framed=True))
        for cls in schema.SCHEMA_CLASSES:                 # ScatterCmd, ScatterDesc, ScatterResp
            inner.add(DataSchemaStep(cls, word_bw_supported=schema.WORD_BW_SUPPORTED,
                                     include_dir=schema.INCLUDE_DIR, framed=True))
        results = inner.run(config, force=True)
        failed = [name for name, r in results.items() if not r.success]
        if failed:
            raise RuntimeError(f"Header generation failed: {failed}")
        print(f"Generated {len(list(include_dir.glob('*.h')))} headers in {schema.INCLUDE_DIR}/")
        return {"include_dir": include_dir}


# ---------------------------------------------------------------- vectors --
@dataclass(kw_only=True)
class VectorsStep(BuildStep):
    """The jobs' memory image and commands, for both simulations."""

    d: Design
    description = "Write results/<design>/vectors: the memory image and the commands."
    consumes = ["golden_py", "schema_py"]
    params: ClassVar[dict] = {}

    @property
    def produces(self) -> dict:  # type: ignore[override]
        return {"vectors": Path("results") / self.d.name / "vectors"}

    def run(self, config: BuildConfig, **_) -> dict:
        from waveflow.utils.burst_io import write_burst_bundle

        jobs = golden.test_jobs()
        d = config.root_dir / "results" / self.d.name / "vectors"
        shutil.rmtree(d, ignore_errors=True)
        if self.d.stream:                       # no memory: each job's words on s_in
            bursts = golden.in_bursts(jobs)
            golden.write_raw(d / "s_in.bin", np.concatenate(bursts))       # C simulation
            write_burst_bundle([b.astype(np.uint64) for b in bursts], d / "s_in")  # XSI: a job each
            print(golden.summary(jobs))
            return {"vectors": d}
        mem, cmds = golden.memory_image(jobs), golden.cmd_words(jobs)
        golden.write_raw(d / "mem_in.bin", mem)              # C simulation
        golden.write_raw(d / "cmds.bin", cmds)
        write_burst_bundle([mem.astype(np.uint64)], d / "mem_in")   # XSI: one burst per command
        write_burst_bundle([c.astype(np.uint64) for c in golden.cmd_bursts(jobs)], d / "s_cmd")
        print(golden.summary(jobs))
        return {"vectors": d}


def verify_stream(design: str, stage: str, words: np.ndarray, root: Path) -> Path:
    """scatter_stream: check every word of s_out; write the report; fail on a mismatch."""
    jobs = golden.test_jobs()
    fails = golden.check_stream(jobs, words)
    report = root / "results" / design / f"verify_{stage}.json"
    report.write_text(json.dumps({
        "stage": stage, "jobs": len(jobs), "results": golden.stream_results(jobs, words),
        "passed": not fails, "failures": fails}, indent=2) + "\n", encoding="utf-8")
    if fails:
        raise RuntimeError(f"{stage}: " + "; ".join(fails))
    print(f"{stage}: every word of all {len(jobs)} jobs' results matches the golden")
    return report


def verify(design: str, stage: str, mem_out: np.ndarray, resp: np.ndarray, root: Path) -> Path:
    """Check every word of memory and every response; write the report; fail on a mismatch."""
    jobs = golden.test_jobs()
    fails = golden.check(jobs, mem_out, resp)
    report = root / "results" / design / f"verify_{stage}.json"
    report.write_text(json.dumps({
        "stage": stage, "jobs": len(jobs), "responses": golden.parse_responses(resp),
        "passed": not fails, "failures": fails}, indent=2) + "\n", encoding="utf-8")
    if fails:
        raise RuntimeError(f"{stage}: " + "; ".join(fails))
    print(f"{stage}: all {len(jobs)} jobs' outputs, the rest of memory, and the responses "
          f"match the golden")
    return report


# ------------------------------------------------------------------ Vitis --
def _run_vitis(config: BuildConfig, stage: str, d: Design, live_output: bool,
               **env_extra) -> str:
    env = {"SCAT_STAGE": stage, "SCAT_TOP": d.kernel, "SCAT_SRC_DIR": d.src,
           "SCAT_PROJ": f"proj_{d.name}", **env_extra}
    try:
        r = toolchain.run_vitis_hls(SOURCE_DIR / "run.tcl", work_dir=config.root_dir,
                                    capture_output=not live_output, env=env)
    except Exception as exc:
        for s in (getattr(exc, "stdout", None), getattr(exc, "stderr", None)):
            if s:
                print(s if isinstance(s, str) else s.decode(errors="replace"))
        raise RuntimeError(f"Vitis HLS stage '{stage}' failed: {exc}") from exc
    return "".join(s if isinstance(s, str) else s.decode(errors="replace")
                   for s in (r.stdout, r.stderr) if s)


@dataclass(kw_only=True)
class CSimStep(BuildStep):
    d: Design
    description = "Vitis C simulation: the hls::task kernel, its tasks run as threads."
    consumes = ["include_dir", "vectors", "run_tcl", "kernel_src"]
    params = {"live_output": False}

    @property
    def produces(self) -> dict:  # type: ignore[override]
        return {"csim_dir": Path("results") / self.d.name / "csim"}

    def run(self, config: BuildConfig, vectors, live_output, **_) -> dict:
        out = config.root_dir / "results" / self.d.name / "csim"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        log = _run_vitis(config, "csim", self.d, live_output,
                         SCAT_IN_DIR=Path(vectors).as_posix(), SCAT_OUT_DIR=out.as_posix())
        (out / "vitis.log").write_text(log, encoding="utf-8")
        want = "s_out.bin" if self.d.stream else "resp.bin"
        if not (out / want).exists():
            raise RuntimeError(f"C simulation wrote no {want}:\n{log[-3000:]}")
        return {"csim_dir": out}


@dataclass(kw_only=True)
class VerifyCSimStep(BuildStep):
    d: Design
    description = "Check the C simulation's memory and responses against the NumPy golden."
    consumes = ["csim_dir"]
    params: ClassVar[dict] = {}

    @property
    def produces(self) -> dict:  # type: ignore[override]
        return {"verify_csim": Path("results") / self.d.name / "verify_csim.json"}

    def run(self, config: BuildConfig, csim_dir, **_) -> dict:
        c = Path(csim_dir)
        if self.d.stream:
            return {"verify_csim": verify_stream(self.d.name, "csim",
                                                 golden.read_raw(c / "s_out.bin"), config.root_dir)}
        return {"verify_csim": verify(self.d.name, "csim", golden.read_raw(c / "mem_out.bin"),
                                      golden.read_raw(c / "resp.bin"), config.root_dir)}


def _loops(rdir: Path) -> list[dict]:
    """Every loop's row of the synthesis loop tables."""
    loops, seen = [], set()
    for rpt in sorted(rdir.glob("*_csynth.rpt")):
        for line in rpt.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*\|\s*[-+o]\s+(\S+)\s*\|(.*)\|\s*$", line)
            if not m or m.group(1) in seen:
                continue
            cells = [c.strip() for c in m.group(2).split("|")]
            if len(cells) == 7:
                seen.add(m.group(1))
                loops.append({"loop": m.group(1), "function": rpt.stem.replace("_csynth", ""),
                              "iteration_latency": cells[2], "ii": cells[3],
                              "trip_count": cells[5], "pipelined": cells[6]})
    return loops


@dataclass(kw_only=True)
class SynthStep(BuildStep):
    d: Design
    description = "Vitis C synthesis; results/<design>/synth.json: the loops' II and the resources."
    consumes = ["include_dir", "run_tcl", "kernel_src", "verify_csim"]
    params = {"live_output": False}

    @property
    def produces(self) -> dict:  # type: ignore[override]
        return {"synth": Path("results") / self.d.name / "synth.json"}

    def run(self, config: BuildConfig, live_output, **_) -> dict:
        top = self.d.kernel
        log = _run_vitis(config, "synth", self.d, live_output)
        out = config.root_dir / "results" / self.d.name
        out.mkdir(parents=True, exist_ok=True)
        (out / "synth.log").write_text(log, encoding="utf-8")
        rdir = config.root_dir / f"proj_{self.d.name}" / "sol" / "syn" / "report"
        text = (rdir / f"{top}_csynth.rpt").read_text(encoding="utf-8", errors="replace")
        tot = re.search(r"^\|Total\s*\|\s*(\d+)\|\s*(\d+)\|\s*(\d+)\|\s*(\d+)\|", text, re.M)
        fmax = re.search(r"Estimated Fmax: ([\d.]+) MHz", log)
        res = {"top": top, "loops": _loops(rdir),
               "fmax_mhz": float(fmax.group(1)) if fmax else None,
               "bram": int(tot.group(1)) if tot else None, "dsp": int(tot.group(2)) if tot else None,
               "ff": int(tot.group(3)) if tot else None, "lut": int(tot.group(4)) if tot else None}
        (out / "synth.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        for lp in res["loops"]:
            if lp["loop"] in self.d.loops:
                print(f"  {lp['function']:<40} {lp['loop']:<9} II={lp['ii']}  "
                      f"iteration latency={lp['iteration_latency']}")
        print(f"  FF {res['ff']}, LUT {res['lut']}, BRAM {res['bram']}, DSP {res['dsp']}, "
              f"estimated Fmax {res['fmax_mhz']} MHz")
        return {"synth": out / "synth.json"}


# -------------------------------------------------------------------- XSI --
#: The XSI runs: name -> idle cycles between commands.  back_to_back queues every command at
#: once; isolated leaves each job alone in the kernel, so its phases are measured from an idle
#: start.  The gap is longer than the largest job (n = N_MAX: about 4,200 cycles).
SCENARIOS = {"back_to_back": 0, "isolated": 6000}
N_CYCLES = 80_000


@dataclass(kw_only=True)
class XsiStep(BuildStep):
    """Drive the synthesized RTL with Waveflow's bus models, through XSI, with a waveform.

    Vitis co-simulation of an ap_ctrl_none design is unreliable, so this is the RTL check: an
    AXI4-Stream master on s_cmd, an AXI4 read slave on m_axi_gmem0 and a write slave on
    m_axi_gmem1 over one shared memory, and an AXI4-Stream slave on s_done.
    """

    d: Design
    description = "Run the RTL under XSI (Waveflow's bus models), once per scenario, with waveforms."
    consumes = ["synth", "vectors", "xsi_tb_cpp"]
    params: ClassVar[dict] = {}

    @property
    def produces(self) -> dict:  # type: ignore[override]
        return {"xsi_dir": Path("results") / self.d.name / "xsi"}

    def run(self, config: BuildConfig, vectors, **_) -> dict:
        from waveflow.build.trace_steps import render_vcd_dumper
        from waveflow.build.xsi_workspace import XsiWorkspace
        from waveflow.utils.burst_io import write_run_params

        root = config.root_dir
        top = self.d.kernel
        ws_dir = root / f"xsi_{self.d.name}"
        vdir = root / f"proj_{self.d.name}" / "sol" / "syn" / "verilog"
        tb = f"tb_xsi_{top}"
        ws = XsiWorkspace(ws_dir, top=top)
        ws.prepare(rtl_files=sorted(vdir.glob("*.v")), tb_name=tb,
                   tb_cpp=(SOURCE_DIR / self.d.src / f"{tb}.cpp").read_text(encoding="utf-8"),
                   init_files=sorted(vdir.glob("*.dat")), trace=True,
                   extra_files={f"vcd_dumper_{top}.v": render_vcd_dumper(top)})
        out = root / "results" / self.d.name / "xsi"
        shutil.rmtree(out, ignore_errors=True)
        jobs = golden.test_jobs()
        vcd = ws_dir / f"{top}_trace.vcd"
        for scenario, gap in SCENARIOS.items():
            vec = ws_dir / scenario                 # the run's vectors/ (WF_VECTORS_DIR)
            shutil.rmtree(vec, ignore_errors=True)
            for name in (("s_in",) if self.d.stream else ("mem_in", "s_cmd")):
                shutil.copytree(Path(vectors) / name, vec / name)
            out_words = (sum(len(b) for b in golden.out_bursts(jobs)) if self.d.stream
                         else len(jobs) * golden.resp_nwords())
            write_run_params(vec, mem_words=golden.MEM_WORDS, cmd_gap=gap, n_cycles=N_CYCLES,
                             resp_words=out_words, njobs=len(jobs))
            vcd.unlink(missing_ok=True)             # never measure a previous run's waveform
            log = ws.run(vectors_dir=vec)           # builds the RTL and testbench once
            line = re.search(r"SCATTER_XSI: .*", log)
            print(f"{scenario}: " + (line.group(0) if line else log[-2000:]))
            if not vcd.exists():
                raise RuntimeError(f"XSI ran but wrote no {vcd.name}")
            d = out / scenario
            d.mkdir(parents=True)
            for name in (("s_out",) if self.d.stream else ("mem_out", "s_done")):
                if not (vec / name).exists():
                    raise RuntimeError(f"XSI wrote no vectors/{name}:\n{log[-3000:]}")
                shutil.copytree(vec / name, d / name)
            shutil.copyfile(vcd, d / vcd.name)
            (d / "xsi.log").write_text(log, encoding="utf-8")
        return {"xsi_dir": out}


@dataclass(kw_only=True)
class VerifyXsiStep(BuildStep):
    d: Design
    description = "Check the RTL's memory and responses, in every scenario, against the golden."
    consumes = ["xsi_dir"]
    params: ClassVar[dict] = {}

    @property
    def produces(self) -> dict:  # type: ignore[override]
        return {"verify_xsi": Path("results") / self.d.name / "verify_xsi_isolated.json"}

    def run(self, config: BuildConfig, xsi_dir, **_) -> dict:
        from waveflow.utils.burst_io import read_burst_bundle

        reports = {}
        for scenario in SCENARIOS:
            d = Path(xsi_dir) / scenario
            if self.d.stream:
                words = np.concatenate(read_burst_bundle(d / "s_out")).astype(np.uint32)
                reports[scenario] = verify_stream(self.d.name, f"xsi_{scenario}", words,
                                                  config.root_dir)
                continue
            mem = np.concatenate(read_burst_bundle(d / "mem_out")).astype(np.uint32)
            resp = np.concatenate(read_burst_bundle(d / "s_done")).astype(np.uint32)
            reports[scenario] = verify(self.d.name, f"xsi_{scenario}", mem, resp,
                                       config.root_dir)
        return {"verify_xsi": reports["isolated"]}


@dataclass(kw_only=True)
class TimingStep(BuildStep):
    d: Design
    description = "Measure each job's phases from the waveforms: timing_*.md/.json, timeline.png."
    consumes = ["verify_xsi", "xsi_dir", "timing_py"]
    params: ClassVar[dict] = {}

    @property
    def produces(self) -> dict:  # type: ignore[override]
        return {"timing": Path("results") / self.d.name / "timing_isolated.json"}

    def run(self, config: BuildConfig, xsi_dir, **_) -> dict:
        import scatter_timing

        out = config.root_dir / "results" / self.d.name
        jobs = golden.test_jobs()
        rows = {}
        for scenario in SCENARIOS:
            d = Path(xsi_dir) / scenario
            measure = {"seq": scatter_timing.measure_seq, "pipe": scatter_timing.measure_pipe,
                       "stream": scatter_timing.measure_stream}[self.d.probes]
            res = measure(
                d / f"{self.d.kernel}_trace.vcd", self.d.kernel, jobs, golden.N_MAX,
                len(golden.cmd_bursts(jobs)[0]), golden.resp_nwords(), out,
                name=scenario, figure=(scenario == "back_to_back"))
            rows[scenario] = res["rows"]
            print(f"{scenario}:")
            print(res["table"])
            if res["png"]:
                print(f"Figure: {Path(res['png']).relative_to(config.root_dir).as_posix()}")
        print(scatter_timing.totals(rows, out))
        return {"timing": out / "timing_isolated.json"}


# -------------------------------------------------------------------- DAG --
def build_dag(d: Design) -> BuildDag:
    dag = BuildDag()
    for artifact, path in [("schema_py", "scatter_schema.py"), ("golden_py", "scatter_golden.py"),
                           ("timing_py", "scatter_timing.py"), ("run_tcl", "run.tcl"),
                           ("xsi_tb_cpp", f"{d.src}/tb_xsi_{d.kernel}.cpp")]:
        dag.add(SourceStep(artifact=artifact, path=SOURCE_DIR / path))
    # The kernel's directory, whole: its top, its headers and its C simulation testbench.
    dag.add(SourceStep(artifact="kernel_src", path=SOURCE_DIR / d.src))
    dag.add(GenIncludeStep(name="gen_include"))
    dag.add(VectorsStep(name="vectors", d=d))
    dag.add(CSimStep(name="csim", d=d))
    dag.add(VerifyCSimStep(name="verify_csim", d=d))
    dag.add(SynthStep(name="synth", d=d))
    dag.add(XsiStep(name="xsi", d=d))
    dag.add(VerifyXsiStep(name="verify_xsi", d=d))
    dag.add(TimingStep(name="timing", d=d))
    return dag


def run(d: Design, description: str) -> None:
    """The command line for one design."""
    run_dag_cli(
        lambda args: build_dag(d),
        description=description,
        default_through="timing",
        root_dir=SOURCE_DIR,
        extra_args=[(("--live-output",), {"action": "store_true",
                                          "help": "Stream Vitis output instead of capturing it."})],
        params_from_args=lambda a: {"live_output": a.live_output},
    )
