// scatter_seq.cpp -- the unit 10 scatter, sequential: one kernel task and two plain data movers.
//
//   s_cmd -> +---------+ -MRCmd x2-> mem_r_stream (m_rd) -ind, x-+
//            |         | <-------------------------------------+
//            | scatter |
//            |         | -MWCmd + y-> mem_w_stream_done (m_wr) --+
//   s_done <-+---------+ <-------------- MemComplete -----------+
//
// A job computes y[ind[i]] = x[i] for i < n.  The kernel task runs one job per firing, in
// three separate phases:
//
//   load     ind and x from memory into two on-chip buffers
//   compute  the scatter, buffer to buffer: y_buf[ind_buf[i]] = x_buf[i]
//   store    y_buf to memory, then wait for the write to be acknowledged, then respond
//
// y must be held on chip: any y[j] may be the last one written, so nothing can be stored
// until the scatter is done.  Each phase uses one resource -- the read port, the compute, the
// write port -- and the other two sit idle.  Jobs never overlap: the next command is read only
// after this job's response.  Unit 10 splits the phases into tasks so that they do.
#include "scatter_seq.h"
#include "mem_r_stream_task.h"
#include "mem_w_stream_done_task.h"
#include <hls_task.h>

static void scatter_compute(hls::stream<word_t>& s_cmd, hls::stream<word_t>& s_done,
                            hls::stream<word_t>& rd_cmd, hls::stream<word_t>& rd_data,
                            hls::stream<word_t>& wr_cmd, hls::stream<word_t>& wr_data,
                            hls::stream<word_t>& wr_done) {
    ScatterCmd cmd;
    cmd.read_stream<MEM_DW>(s_cmd);
    ScatterResp resp;
    resp.job_id = cmd.job_id;
    resp.status = (cmd.n <= N_MAX) ? ScatterStatus::OK : ScatterStatus::N_TOO_LARGE;

    if (resp.status == ScatterStatus::OK) {     // a refused job touches no memory
        const int n = (int)cmd.n;
        word_t ind_buf[N_MAX], x_buf[N_MAX], y_buf[N_MAX];

        // ---- load: two reads, one after the other, over the one read port
        MRCmd rc;
        rc.addr = cmd.ind_addr;
        rc.len = cmd.n;
        rc.write_stream<MEM_DW>(rd_cmd);
        rc.addr = cmd.x_addr;                   // queued: the mover starts it after the first
        rc.write_stream<MEM_DW>(rd_cmd);
    LOAD_IND: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            ind_buf[i] = rd_data.read();
        }
    LOAD_X: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            x_buf[i] = rd_data.read();
        }

        // ---- compute: the scatter.  A plain write per element, no read-modify-write, so
        // nothing is carried from one iteration to the next: II = 1.  An index past the end is
        // dropped (it would write outside the buffer) and the job is reported, not stored.
        bool bad = false;
    SCATTER: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
            const word_t k = ind_buf[i];
            if (k < (word_t)n) {
                y_buf[k] = x_buf[i];
            } else {
                bad = true;
            }
        }

        if (bad) {
            resp.status = ScatterStatus::BAD_INDEX;
        } else {
            // ---- store: n outputs to y_addr, then wait until they are in memory
            MWCmd wc;
            wc.addr = cmd.y_addr;
            wc.len = cmd.n;
            wc.write_stream<MEM_DW>(wr_cmd);
        STORE: for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
                wr_data.write(y_buf[i]);
            }
            MemComplete done;
            done.read_stream<MEM_DW>(wr_done);
        }
    }
    resp.write_stream<MEM_DW>(s_done);
}

void scatter_seq(hls::stream<word_t>& s_cmd, const word_t* m_rd, word_t* m_wr,
                 hls::stream<word_t>& s_done) {
#pragma HLS INTERFACE axis port=s_cmd
#pragma HLS INTERFACE m_axi port=m_rd offset=off bundle=gmem0 depth=65536
#pragma HLS stable variable=m_rd
#pragma HLS INTERFACE m_axi port=m_wr offset=off bundle=gmem1 depth=65536
#pragma HLS stable variable=m_wr
#pragma HLS INTERFACE axis port=s_done
#pragma HLS INTERFACE ap_ctrl_none port=return
    hls_thread_local hls::stream<word_t> rd_cmd, rd_data, wr_cmd, wr_data, wr_done;

    hls_thread_local hls::task t_rd(mem_r_stream_task<MEM_DW>, rd_cmd, m_rd, rd_data);
    hls_thread_local hls::task t_comp(scatter_compute, s_cmd, s_done,
                                      rd_cmd, rd_data, wr_cmd, wr_data, wr_done);
    hls_thread_local hls::task t_wr(mem_w_stream_done_task<MEM_DW>, wr_cmd, wr_data, m_wr, wr_done);
}
