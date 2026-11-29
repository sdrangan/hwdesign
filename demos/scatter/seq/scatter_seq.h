// scatter_seq.h -- the constants and messages of the sequential scatter kernel (unit 10).
//
// Every message is a generated struct (include/, written by the build):
//   ScatterCmd, ScatterResp      this kernel's command and response             (scatter_schema.py)
//   MRCmd, MWCmd, MemComplete    the plain data movers' commands and completion  (waveflow)
#ifndef SCATTER_SEQ_H
#define SCATTER_SEQ_H

#include <ap_int.h>
#include <hls_stream.h>
#include "scatter_cmd.h"
#include "scatter_resp.h"
#include "m_r_cmd.h"
#include "m_w_cmd.h"
#include "mem_complete.h"

static const int MEM_DW = 32;       // memory and stream word: one index, sample or output
static const int N_MAX = 1024;      // the largest job: the size of each on-chip buffer

typedef ap_uint<MEM_DW> word_t;

void scatter_seq(hls::stream<word_t>& s_cmd, const word_t* m_rd, word_t* m_wr,
                 hls::stream<word_t>& s_done);

#endif  // SCATTER_SEQ_H
