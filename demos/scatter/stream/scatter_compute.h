// scatter_compute.h -- the compute task: the scatter, block to block.
#ifndef SCATTER_COMPUTE_H
#define SCATTER_COMPUTE_H

#include "scatter_types.h"

// Two full blocks in, one empty block out.  The job goes on only after the loop: it tells the
// store task the y block is complete, and it carries whether every index was in range.
static void scatter_compute(hls::stream<word_t>& job_in, hls::stream<word_t>& job_out,
                            hls::stream_of_blocks<block_t>& ind_blk,
                            hls::stream_of_blocks<block_t>& x_blk,
                            hls::stream_of_blocks<block_t>& y_blk) {
    ScatterJob job;
    job.read_stream<MEM_DW>(job_in);
    const int n = (int)job.n;
    bool bad = false;
    {
        hls::read_lock<block_t> ib(ind_blk);
        hls::read_lock<block_t> xb(x_blk);
        hls::write_lock<block_t> yb(y_blk);
    SCATTER: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=N_MAX
            const word_t k = ib[i];
            if (k < (word_t)n) {
                yb[k] = xb[i];
            } else {
                bad = true;
            }
        }
    }
    if (bad) {
        job.status = ScatterStatus::BAD_INDEX;
    }
    job.write_stream<MEM_DW>(job_out);
}

#endif  // SCATTER_COMPUTE_H
