// scatter_response.h -- the response task: the job's descriptor back from the write mover, one
// ScatterResp out.
//
// The write mover echoes the descriptor only after the memory acknowledges the job's last write
// (B), so the response means y is in memory.  The response is the same ScatterResp scatter_seq
// sends: both designs look the same from outside.
#ifndef SCATTER_RESPONSE_H
#define SCATTER_RESPONSE_H
#include "scatter_types.h"

static void scatter_response(hls::stream<word_t>& wr_done, hls::stream<word_t>& resp_out) {
    ScatterDesc d;
    d.read_stream<MEM_DW>(wr_done);
    ScatterResp resp;
    resp.job_id = d.job_id;
    resp.status = d.status;
    resp.write_stream<MEM_DW>(resp_out);
}

#endif  // SCATTER_RESPONSE_H
