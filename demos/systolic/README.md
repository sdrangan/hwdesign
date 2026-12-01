# The `systolic` demo: an engine against its bounds

Waveflow's `SystolicEngine` (an output-stationary array of `4 × 8` complex fixed-point MACs), run in
pysim for several product shapes and compared with the three bounds of unit 11: compute, input and
output.  The walkthrough is the docs page *Demos › Systolic* (`docs/demos/systolic/index.md`).

| File | What it is |
| --- | --- |
| `systolic_bounds.py` | runs the engine's harness in pysim (a Waveflow checkout is needed, by default `../waveflow` next to this repository), computes the bounds, and writes `results/bounds.json` and `results/bounds.png` |

```bash
python systolic_bounds.py                   # about two seconds; no Vitis needed
```

The RTL numbers it prints are Waveflow's own measurements (`examples/systolic/measured.json`,
Vitis HLS / Vivado xsim 2025.1, `xczu48dr` at 4 ns).
