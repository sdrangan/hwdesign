# Vitis HLS script for the scatter demo -- written by hand, not generated.
#
# One stage of one design per invocation, from environment variables:
#
#   SCAT_STAGE    csim   compile tb_<top>.cpp against <top>.cpp and run it
#                 synth  synthesize <top>, the RTL the XSI testbench drives
#   SCAT_TOP      the top function, and the stem of its source: scatter_seq, ...
#   SCAT_SRC_DIR  the design's directory, which holds <top>.cpp and tb_<top>.cpp: seq/, ...
#   SCAT_PROJ     the Vitis project directory, one per design: proj_seq, ...
#   SCAT_IN_DIR   csim: where the testbench reads mem_in.bin and cmds.bin
#   SCAT_OUT_DIR  csim: where it writes mem_out.bin and resp.bin
#
# The projects are created in the directory Vitis runs in, which the build sets to this one.
# The sources are read from SCAT_SRC_DIR; the generated headers from include/.
#
# Run a stage by hand, from this directory (after `python scatter_seq.py --through gen_include`):
#
#   $env:SCAT_STAGE="synth"; $env:SCAT_TOP="scatter_seq"; $env:SCAT_SRC_DIR="seq"
#   $env:SCAT_PROJ="proj_seq"; vitis-run --mode hls --tcl run.tcl

set script_dir [file dirname [file normalize [info script]]]

proc env_or {name default} {
    if {[info exists ::env($name)]} {
        return $::env($name)
    }
    return $default
}

set stage   [env_or SCAT_STAGE   "csim"]
set top     [env_or SCAT_TOP     "scatter_seq"]
set src_dir [file normalize [file join $script_dir [env_or SCAT_SRC_DIR "seq"]]]
set proj    [env_or SCAT_PROJ    "proj_seq"]
set in_dir  [env_or SCAT_IN_DIR  [file join $script_dir results seq vectors]]
set out_dir [env_or SCAT_OUT_DIR [file join $script_dir results seq csim]]
set period  [env_or SCAT_PERIOD  "10"]
set part    [env_or SCAT_PART    "xc7z020clg484-1"]

if {$stage ni {csim synth}} {
    puts "SCAT_ERROR: unknown stage '$stage' (expected csim or synth)."
    exit 1
}

# Absolute paths: Vitis rewrites a relative path in the project file relative to wherever it
# last ran.
set cflags "-I$src_dir -I[file join $script_dir include] -std=c++14"
# C simulation gets a project of its own, so it never resets the synthesized one.
if {$stage eq "csim"} {
    set proj "csim_$proj"
}
open_project -reset $proj
set_top $top
add_files [file join $src_dir $top.cpp] -cflags $cflags
add_files -tb [file join $src_dir tb_$top.cpp] -cflags $cflags
open_solution -reset -flow_target vivado sol
set_part $part
create_clock -period $period

switch -- $stage {
    csim {
        file mkdir $out_dir
        puts "SCAT_CSIM: $top"
        if {[catch {csim_design -argv "$in_dir $out_dir"} res]} {
            puts "SCAT_ERROR: C simulation of $top failed."
            puts $res
            exit 1
        }
    }
    synth {
        puts "SCAT_SYNTH: $top"
        if {[catch {csynth_design} res]} {
            puts "SCAT_ERROR: C synthesis of $top failed."
            puts $res
            exit 1
        }
    }
}

close_project
puts "SCAT_SUCCESS: stage '$stage' of $top completed."
exit 0
