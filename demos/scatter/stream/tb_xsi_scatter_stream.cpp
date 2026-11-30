// tb_xsi_scatter_stream.cpp -- the RTL testbench for scatter_stream, run through XSI.
//
// Drives the synthesized Verilog cycle by cycle with Waveflow's bus models (xsi_bfm.h):
//   s_in    an AXI4-Stream master playing every job: its header, indices and samples
//   s_out   an always-ready AXI4-Stream slave recording each output word and its cycle
//
// The vectors are written by the build (from scatter_golden.py) into vectors/ as burst
// bundles: s_in in, one burst per job; s_out out.  Nothing is checked here; Python checks the
// output words against the NumPy golden.  The run parameter cmd_gap holds s_in idle between
// jobs: 0 sends them back to back, a large gap runs each job alone.
//
// It runs until every output word has arrived and then DRAIN more cycles -- or to n_cycles,
// when some never arrive: a deadlock reads as missing words, not as a hang.
#include <cstdio>
#include "xsi_bfm.h"

using namespace wfbfm;

#ifdef _WIN32
static const char* const DESIGN_DLL = "xsim.dir/scatter_stream/xsimk.dll";
#else
static const char* const DESIGN_DLL = "xsim.dir/scatter_stream/xsimk.so";
#endif

int main() {
    const long out_words = run_param("resp_words", 12);
    const long n_cycles = run_param("n_cycles", 60000);
    const long drain = 50;

    XsiSim sim(DESIGN_DLL, "scatter_stream.wdb");
    AxisMaster s_in(sim.dut(), "s_in", {});
    AxisSlave s_out(sim.dut(), "s_out");

    s_in.in_bundle = "vectors/s_in";                    // one burst per job
    s_in.burst_gap_cycles = (int)run_param("cmd_gap", 0);   // idle cycles between jobs
    s_out.out_bundle = "vectors/s_out";

    XsiSimObj* models[] = {&s_in, &s_out};
    for (auto* m : models) m->pre_sim();
    sim.reset([&] { for (auto* m : models) m->drive(); });
    long c = 0, done_at = -1;
    for (; c < n_cycles; ++c) {
        sim.clock_low();
        for (auto* m : models) m->sample();
        sim.clock_high();
        for (auto* m : models) m->update();
        for (auto* m : models) m->drive();
        if (done_at < 0 && (long)s_out.count() >= out_words) done_at = c;
        if (done_at >= 0 && c >= done_at + drain) break;
    }
    for (auto* m : models) m->post_sim();
    std::printf("SCATTER_XSI: %ld cycles, %zu of %ld output words\n", c, s_out.count(),
                out_words);
    sim.close();
    return 0;
}
