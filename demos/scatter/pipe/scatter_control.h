// scatter_control.h -- the control task: one command in, two framed read requests out.
//
// It builds the job's descriptor, ScatterDesc, with everything a later task needs, and frames it
// between the two reads:
//
//   [MemRCmd(ind_addr, n, fwd_bursts = 1) | ScatterDesc | MemRCmd(x_addr, n, fwd_bursts = 0)]
//
// The read mover relays the descriptor, unread, ahead of ind, then reads x: the load task sees
// [ScatterDesc | ind | x].  The control task owns no memory port, and it is the only task that
// sees the ScatterCmd.  It is free again as soon as the commands are queued, so the next job's
// reads wait only for the read mover, not for this job's compute or store.
#ifndef SCATTER_CONTROL_H
#define SCATTER_CONTROL_H
#include "scatter_types.h"

static void scatter_control(hls::stream<word_t>& cmd_in, hls::stream<frame_t>& rd_cmd) {
    ScatterCmd cmd;
    cmd.read_stream<MEM_DW>(cmd_in);
    const bool ok = (cmd.n <= N_MAX);

    ScatterDesc d;                              // the job, as every later task needs it
    d.job_id = cmd.job_id;
    d.status = ok ? ScatterStatus::OK : ScatterStatus::N_TOO_LARGE;
    d.n = ok ? (int)cmd.n : 0;                  // a refused job reads and stores nothing
    d.y_addr = cmd.y_addr;

    MemRCmd rc;
    rc.addr = cmd.ind_addr;                     // read ind, after relaying the descriptor
    rc.len = d.n;
    rc.fwd_bursts = 1;
    rc.write_framed_stream<MEM_DW>(rd_cmd);
    d.write_framed_stream<MEM_DW>(rd_cmd);
    rc.addr = cmd.x_addr;                       // then x, relaying nothing
    rc.fwd_bursts = 0;
    rc.write_framed_stream<MEM_DW>(rd_cmd);
}

#endif  // SCATTER_CONTROL_H
