// tb_scatter_stream.cpp -- the C simulation testbench for scatter_stream.
//
//   tb_scatter_stream <in_dir> <out_dir>
//
// Reads <in_dir>/s_in.bin: every job's words as they go on s_in (its ScatterJob header, its
// indices, its samples), written by the build from scatter_golden.py.  Pushes them all, calls
// the kernel once -- its tasks then run as threads -- and reads each job's result from s_out:
// a header, then as many words as its n says.  Writes the words to <out_dir>/s_out.bin; the build
// checks them against the NumPy golden.
#include <cstdio>
#include <cstdint>
#include <string>
#include <vector>
#include "scatter_types.h"

static std::vector<uint32_t> read_raw(const std::string& path) {
    std::vector<uint32_t> v;
    FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) { std::fprintf(stderr, "cannot open %s\n", path.c_str()); return v; }
    uint32_t w;
    while (std::fread(&w, 4, 1, f) == 1) v.push_back(w);
    std::fclose(f);
    return v;
}

static void write_raw(const std::string& path, const std::vector<uint32_t>& v) {
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return; }
    std::fwrite(v.data(), 4, v.size(), f);
    std::fclose(f);
}

int main(int argc, char** argv) {
    const std::string in_dir = argc > 1 ? argv[1] : "vectors";
    const std::string out_dir = argc > 2 ? argv[2] : ".";
    std::vector<uint32_t> in = read_raw(in_dir + "/s_in.bin");
    const int hdr = ScatterJob::nwords<MEM_DW>();
    // Count the jobs: each is a header, then 2n words.  n is the header's last word.
    int njobs = 0;
    for (size_t k = 0; k + hdr <= in.size(); njobs++) k += hdr + 2 * (size_t)in[k + hdr - 1];
    if (in.empty() || njobs == 0) {
        std::fprintf(stderr, "bad vectors in %s\n", in_dir.c_str());
        return 1;
    }

    hls::stream<word_t> s_in, s_out;
    for (uint32_t w : in) s_in.write(w);
    scatter_stream(s_in, s_out);

    std::vector<uint32_t> out;
    for (int j = 0; j < njobs; j++) {
        for (int i = 0; i < hdr; i++) out.push_back((uint32_t)s_out.read());
        const uint32_t n = out[out.size() - 1];
        std::printf("job %u: status %u, %u words\n", out[out.size() - hdr],
                    out[out.size() - hdr + 1], n);
        for (uint32_t i = 0; i < n; i++) out.push_back((uint32_t)s_out.read());
    }
    write_raw(out_dir + "/s_out.bin", out);
    std::printf("csim: %d jobs, %d words out\n", njobs, (int)out.size());
    return 0;
}
