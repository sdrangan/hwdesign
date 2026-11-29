// scatter_compute.h -- the compute task: the scatter, block to block.
//
//     y_blk[ind_blk[i]] = x_blk[i]
//
// It reads the job's descriptor -- the load task sends it once the ind and x blocks are full --
// takes those blocks (read_lock) and an empty y block (write_lock), and scatters.  The
// descriptor goes on to the store task only after the loop: it tells the store task the y block
// is complete (see scatter_load.h for why that matters in C simulation), and it can say whether
// every index was in range: an index past the end is dropped -- it
// would write outside the block -- and the job is marked BAD_INDEX, which the store task reads
// as "store nothing".  When the locks go out of scope, ind and x return to the load task and y
// goes to the store task.
//
// A plain write per element, no read-modify-write, so nothing is carried from one iteration to
// the next: II = 1.  (Section 6's scatter-add, y[ind[i]] += x[i], is where that changes.)
#ifndef SCATTER_COMPUTE_H
#define SCATTER_COMPUTE_H
#include "scatter_types.h"

static void scatter_compute(hls::stream<frame_t>& desc_in, hls::stream<frame_t>& desc_out,
                            hls::stream_of_blocks<block_t>& ind_blk,
                            hls::stream_of_blocks<block_t>& x_blk,
                            hls::stream_of_blocks<block_t>& y_blk) {
    ScatterDesc d;
    d.read_framed_stream<MEM_DW>(desc_in);
    const int n = (int)d.n;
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
        d.status = ScatterStatus::BAD_INDEX;
    }
    d.write_framed_stream<MEM_DW>(desc_out);
}

#endif  // SCATTER_COMPUTE_H
