// scatter_pipe.cpp -- the unit 10 scatter, pipelined: load, compute and store as separate tasks,
// so consecutive jobs overlap.
//
// Free-running (ap_ctrl_none): seven hls::tasks, each re-fired whenever its input arrives,
// joined by FIFOs and by ping-pong blocks.  Memory is reached only through Waveflow's framed
// movers.  One descriptor per job (ScatterDesc) is built by the control task and rides in front
// of the job's data:
//
//   s_cmd -> control -[MemRCmd|desc|MemRCmd]-> mem_r_stream_framed -[desc|ind|x]-> load
//                                                  (m_rd)                           |
//                         ind_blk, x_blk (ping-pong)  +-----------------------------+
//                                                     v
//                                                  compute --desc--> store
//                         y_blk (ping-pong)  ----------------------->  |
//                                                                      | [MemWCmd|desc|y]
//   s_done <- response <---desc--- mem_w_stream_framed_done <----------+
//                                          (m_wr)
//
// While the compute task scatters job k, the load task fills the other ind and x blocks with job
// k+1, and the store task writes the other y block, job k-1.  The same structure as Waveflow's
// interleaver (a gather), with the random access moved from the read of x to the write of y.
// The task bodies are in scatter_*.h; the movers in include/mem_*_framed*_task.h.
#include "scatter_types.h"
#include "scatter_control.h"
#include "scatter_load.h"
#include "scatter_compute.h"
#include "scatter_store.h"
#include "scatter_response.h"
#include "mem_r_stream_framed_task.h"
#include "mem_w_stream_framed_done_task.h"
#include <hls_task.h>

void scatter_pipe(hls::stream<word_t>& s_cmd, const word_t* m_rd, word_t* m_wr,
                  hls::stream<word_t>& s_done) {
#pragma HLS INTERFACE axis port=s_cmd
#pragma HLS INTERFACE m_axi port=m_rd offset=off bundle=gmem0 depth=65536
#pragma HLS stable variable=m_rd
#pragma HLS INTERFACE m_axi port=m_wr offset=off bundle=gmem1 depth=65536
#pragma HLS stable variable=m_wr
#pragma HLS INTERFACE axis port=s_done
#pragma HLS INTERFACE ap_ctrl_none port=return
    // Every framed FIFO holds a whole header with room to spare, so a task can pass the next
    // job's header on while the task after it is still busy with this one.  rd_cmd holds two
    // jobs' commands: the control task queues job k+1's reads while the mover is still on job k.
    static const int DESC = ScatterDesc::nwords<MEM_DW>();
    static const int RD_HDR = 2 * MemRCmd::nwords<MEM_DW>() + DESC;
    static const int WR_HDR = MemWCmd::nwords<MEM_DW>() + DESC;
    hls_thread_local hls::stream<frame_t, 2 * RD_HDR> rd_cmd;
    hls_thread_local hls::stream<frame_t, 2 * WR_HDR> rd_data, wr_data;
    hls_thread_local hls::stream<frame_t, 2 * DESC> desc_lc, desc_cs;
    hls_thread_local hls::stream<word_t> wr_done;
    hls_thread_local hls::stream_of_blocks<block_t> ind_blk, x_blk, y_blk;

    hls_thread_local hls::task t_ctrl(scatter_control, s_cmd, rd_cmd);
    hls_thread_local hls::task t_rd(mem_r_stream_framed_task<MEM_DW>, rd_cmd, m_rd, rd_data);
    hls_thread_local hls::task t_load(scatter_load, rd_data, desc_lc, ind_blk, x_blk);
    hls_thread_local hls::task t_comp(scatter_compute, desc_lc, desc_cs, ind_blk, x_blk, y_blk);
    hls_thread_local hls::task t_store(scatter_store, desc_cs, y_blk, wr_data);
    hls_thread_local hls::task t_wr(mem_w_stream_framed_done_task<MEM_DW, ScatterDesc::nwords<MEM_DW>()>,
                                    wr_data, m_wr, wr_done);
    hls_thread_local hls::task t_resp(scatter_response, wr_done, s_done);
}
