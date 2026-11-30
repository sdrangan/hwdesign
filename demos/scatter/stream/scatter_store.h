// scatter_store.h -- the store task: one job's result from a y block onto s_out.
#ifndef SCATTER_STORE_H
#define SCATTER_STORE_H

#include "scatter_types.h"

// s_out carries, per job: its ScatterJob header, with the final status and n set to the number
// of words that follow, then y in order.  A refused job, or one with a bad index, has n = 0.
static void scatter_store(hls::stream<word_t>& job_in, hls::stream_of_blocks<block_t>& y_blk,
                          hls::stream<word_t>& s_out) {
    ScatterJob job;
    job.read_stream<MEM_DW>(job_in);
    const int n = (job.status == ScatterStatus::OK) ? (int)job.n : 0;
    job.n = n;
    job.write_stream<MEM_DW>(s_out);            // the header: job_id, status, words to follow

    hls::read_lock<block_t> yb(y_blk);
STORE: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=N_MAX
        s_out.write(yb[i]);
    }
}

#endif  // SCATTER_STORE_H
