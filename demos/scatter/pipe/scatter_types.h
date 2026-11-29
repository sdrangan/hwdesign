// scatter_types.h -- what every task of the pipelined scatter kernel shares.
//
// The messages come from generated headers (include/, written by the build):
//   ScatterCmd, ScatterDesc, ScatterResp   the command, job descriptor and response  (scatter_schema.py)
//   MemRCmd, MemWCmd                       the framed memory adaptors' commands        (waveflow)
#ifndef SCATTER_TYPES_H
#define SCATTER_TYPES_H

#include <ap_int.h>
#include <hls_stream.h>
#include <hls_streamofblocks.h>
#include "streamutils_hls.h"
#include "scatter_cmd.h"
#include "scatter_desc.h"
#include "scatter_resp.h"
#include "mem_r_cmd.h"
#include "mem_w_cmd.h"

static const int MEM_DW = 32;       // memory and stream word: one index, sample or output
static const int N_MAX = 1024;      // the largest job: the size of each block

typedef ap_uint<MEM_DW> word_t;

// A word on an internal framed stream: the data and a `last` bit that ends a burst.  The
// framed adaptors count bursts by `last`, which is how they relay a header they do not read.
typedef streamutils::framed_word<MEM_DW> frame_t;

// One job's buffer.  A stream_of_blocks of these is a ping-pong pair: the task before it fills
// one block while the task after it reads the other.
typedef word_t block_t[N_MAX];

void scatter_pipe(hls::stream<word_t>& s_cmd, const word_t* m_rd, word_t* m_wr,
                  hls::stream<word_t>& s_done);

#endif  // SCATTER_TYPES_H
