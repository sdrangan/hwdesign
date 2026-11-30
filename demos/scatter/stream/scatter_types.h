// scatter_types.h -- what every task of the streaming scatter kernel shares.
//
// The job header comes from a generated header (include/, written by the build):
//   ScatterJob   job_id, status, n: a job's header on s_in and s_out, and its descriptor
//                between the tasks                                       (scatter_schema.py)
#ifndef SCATTER_TYPES_H
#define SCATTER_TYPES_H

#include <ap_int.h>
#include <hls_stream.h>
#include <hls_streamofblocks.h>
#include "scatter_job.h"

static const int MEM_DW = 32;       // stream word: one index, sample or output
static const int N_MAX = 1024;      // the largest job: the size of each block

typedef ap_uint<MEM_DW> word_t;

// One job's buffer.  A stream_of_blocks of these is a ping-pong pair: the task before it fills
// one block while the task after it reads the other.
typedef word_t block_t[N_MAX];

void scatter_stream(hls::stream<word_t>& s_in, hls::stream<word_t>& s_out);

#endif  // SCATTER_TYPES_H
