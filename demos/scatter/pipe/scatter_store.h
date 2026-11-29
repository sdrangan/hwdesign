// scatter_store.h -- the store task: the descriptor and a full y block in; one framed write out.
//
//   [MemWCmd(y_addr, n or 0, fwd_bursts = 1) | ScatterDesc | y]
//
// The write mover writes y, then echoes the one burst behind its command -- the descriptor --
// once the memory has acknowledged the write.  A job that is not OK writes no words but is still
// framed, so its descriptor still comes back and the job still gets its response.  The y block
// is released either way, which keeps the ping-pong pair in step.
#ifndef SCATTER_STORE_H
#define SCATTER_STORE_H
#include "scatter_types.h"

static void scatter_store(hls::stream<frame_t>& desc_in, hls::stream_of_blocks<block_t>& y_blk,
                          hls::stream<frame_t>& wr_data) {
    ScatterDesc d;
    d.read_framed_stream<MEM_DW>(desc_in);
    const int n = (d.status == ScatterStatus::OK) ? (int)d.n : 0;

    MemWCmd wc;
    wc.addr = d.y_addr;
    wc.len = n;
    wc.fwd_bursts = 1;
    wc.write_framed_stream<MEM_DW>(wr_data);
    d.write_framed_stream<MEM_DW>(wr_data);     // echoed on the done stream after the write

    hls::read_lock<block_t> yb(y_blk);
STORE: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT max=N_MAX
        streamutils::write_boundary_word<frame_t, MEM_DW>(wr_data, yb[i], i == n - 1);
    }
}

#endif  // SCATTER_STORE_H
