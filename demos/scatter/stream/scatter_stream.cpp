// scatter_stream.cpp -- the unit 10 scatter as three tasks on streams: load, compute, store.
//
// Free-running (ap_ctrl_none): three hls::tasks joined by ping-pong blocks, with one stream in
// and one stream out and no memory.  Each job's ScatterJob header heads its data on s_in, rides
// from task to task as the job's descriptor, and heads its result on s_out:
//
//   s_in -[job|ind|x]-> load ==ind_blk, x_blk==> compute ==y_blk==> store -[job|y]-> s_out
//                          \---job_lc--->/            \---job_cs--->/
//
// While the compute task scatters job k, the load task fills the other ind and x blocks with job
// k+1, and the store task writes the other y block, job k-1.  scatter_pipe is this kernel with
// memory behind it: a read mover in front of the load, a write mover after the store.
#include "scatter_types.h"
#include "scatter_load.h"
#include "scatter_compute.h"
#include "scatter_store.h"
#include <hls_task.h>

void scatter_stream(hls::stream<word_t>& s_in, hls::stream<word_t>& s_out) {
#pragma HLS INTERFACE axis port=s_in
#pragma HLS INTERFACE axis port=s_out
#pragma HLS INTERFACE ap_ctrl_none port=return
    // Each job FIFO holds two headers, so a task can pass the next job on while the task after
    // it is still busy with this one.
    static const int JOB = ScatterJob::nwords<MEM_DW>();
    hls_thread_local hls::stream<word_t, 2 * JOB> job_lc, job_cs;
    hls_thread_local hls::stream_of_blocks<block_t> ind_blk, x_blk, y_blk;

    hls_thread_local hls::task t_load(scatter_load, s_in, job_lc, ind_blk, x_blk);
    hls_thread_local hls::task t_comp(scatter_compute, job_lc, job_cs, ind_blk, x_blk, y_blk);
    hls_thread_local hls::task t_store(scatter_store, job_cs, y_blk, s_out);
}
