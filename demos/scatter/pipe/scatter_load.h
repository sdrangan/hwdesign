// scatter_load.h -- the load task: [ScatterDesc | ind | x] in; ind and x into two blocks, then
// the descriptor on.
//
// It fills one block of each ping-pong pair.  A write_lock holds a block for the length of its
// scope; when the scope ends, the block goes to the compute task, and the next job's load takes
// the other block of the pair.  So the load of job k+1 runs while the compute task still works
// on job k.
//
// The descriptor goes on only after both blocks are full: it is the compute task's signal that
// they are ready.  In hardware the block's own handshake would be enough, but Vitis's C model of
// stream_of_blocks hands a block to the reader as soon as the writer *acquires* it (its
// write_release does nothing): it assumes the writer finishes before the reader runs, which
// free-running tasks break.  Sending the descriptor last makes C simulation correct and costs
// the hardware nothing, since the compute task could not start before the blocks were full.
#ifndef SCATTER_LOAD_H
#define SCATTER_LOAD_H
#include "scatter_types.h"

static void scatter_load(hls::stream<frame_t>& rd_data, hls::stream<frame_t>& desc_out,
                         hls::stream_of_blocks<block_t>& ind_blk,
                         hls::stream_of_blocks<block_t>& x_blk) {
    ScatterDesc d;
    d.read_framed_stream<MEM_DW>(rd_data);      // the header the read mover relayed
    const int n = (int)d.n;
    bool last;
    {
        hls::write_lock<block_t> ib(ind_blk);
    LOAD_IND: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=N_MAX
            ib[i] = streamutils::read_boundary_word<frame_t, MEM_DW>(rd_data, last);
        }
    }
    {
        hls::write_lock<block_t> xb(x_blk);
    LOAD_X: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=N_MAX
            xb[i] = streamutils::read_boundary_word<frame_t, MEM_DW>(rd_data, last);
        }
    }
    d.write_framed_stream<MEM_DW>(desc_out);    // the blocks are full: compute may start
}

#endif  // SCATTER_LOAD_H
