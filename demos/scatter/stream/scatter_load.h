// scatter_load.h -- the load task: one job from s_in into an ind block and an x block.
#ifndef SCATTER_LOAD_H
#define SCATTER_LOAD_H

#include "scatter_types.h"

// s_in carries, per job: its ScatterJob header, then n indices, then n samples.  A job too large
// for a block is refused: its 2n words are read and dropped, and it goes on with n = 0, so every
// task still sees it and the ping-pong pairs stay in step.  The header goes on to the compute
// task last, once both blocks are full: it is the compute task's "your blocks are ready".
static void scatter_load(hls::stream<word_t>& s_in, hls::stream<word_t>& job_out,
                         hls::stream_of_blocks<block_t>& ind_blk,
                         hls::stream_of_blocks<block_t>& x_blk) {
    ScatterJob job;
    job.read_stream<MEM_DW>(s_in);              // the job's header: job_id, n
    int n = (int)job.n;
    if (n > N_MAX) {                            // refused: drop its data, load nothing
        job.status = ScatterStatus::N_TOO_LARGE;
    DRAIN: for (int i = 0; i < 2 * n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=4096
            s_in.read();
        }
        n = 0;
        job.n = 0;
    }
    {
        hls::write_lock<block_t> ib(ind_blk);
    LOAD_IND: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=N_MAX
            ib[i] = s_in.read();
        }
    }
    {
        hls::write_lock<block_t> xb(x_blk);
    LOAD_X: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=N_MAX
            xb[i] = s_in.read();
        }
    }
    job.write_stream<MEM_DW>(job_out);          // the blocks are full: compute may start
}

#endif  // SCATTER_LOAD_H
