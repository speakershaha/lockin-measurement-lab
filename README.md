# Lock-in measurement lab

[中文说明](README.zh-CN.md) · [Offline demo in Chinese](demo.html) · [Experiment and sources](VALIDATION.md)

**A missing sample can turn a blank readout into a convincing 0°.** Two windows have the same projection, I = 16,776,704 and Q = 0. Only one is complete. Clear a single gap bit during transfer and a receiver that checks numeric plausibility alone displays zero for both.

This experiment runs a fixed-point lock-in core and a memory-mapped peripheral in RTL simulation, then passes the observed transactions through a host C receiver. A separate record of the source handshakes lets the display reject the damaged batch.

| Window 3 of the same test | Legacy display | Checked display |
|---|---|---|
| Missing slot correctly flagged | Blank | Blank |
| Flag erased after capture | 0° | Entire batch suppressed |
| Zero inserted before capture, gap never reported | 0° | 0° — undetectable here |

The last two cases produce **identical receiver bytes**. The point at which the error occurs changes what the source can attest to.

## Quick start

Use Python 3.10+ with its standard library. Put GCC with C11 atomics, Icarus Verilog (`iverilog`) and `vvp` on PATH. Run from the repository root with a fresh output directory outside the checkout.

```sh
python run.py "../new run"
```

Look for `PASS` and open `../new run/demo.html` locally. The [saved page](demo.html) is a record of an actual run. Opening it does no computation. For an English text walkthrough, compare the three commands below.

**Trust boundary.** The receiver needs the expected batch identity and digest through a trusted channel. The demo models that channel with local files. The digest is unsigned. Replaying a trusted bundle, exchanging identical payloads and failing to flag analog overload can all escape detection. An error suppresses all 16 frames, including the good ones.

## Three checks to try

The final argument is the file bridge's exit status. All three transfers below completed successfully. The second command deliberately returns **2**.

```sh
python display.py EXTRA001 13 "../new run/extra.proof" "../new run/extra_13.rx" 0
python display.py EXTRA001 13 "../new run/extra.proof" "../new run/erase_gap_13.rx" 0
python display.py EXTRA001 13 "../new run/upstream.proof" "../new run/upstream_13.rx" 0
```

1. Clean capture. Window 3 is `WITHHELD` and window 5 reads `0.0,UNCALIBRATED`.
2. Corrupted transfer. Only `SUPPRESSED MISMATCH` appears. Even window 5 stays blank.
3. Upstream substitution. A fresh RTL capture records the substituted zero as valid. Both windows read 0°. The test reuses one identity across alternative histories to isolate the evidence difference.

## What ran

- Four RTL runs compare 16 frames each in two C encodings against a scalar C projection and a Python integer reference. The 128 comparisons include repeated inputs. A fifth RTL run tests the upstream substitution separately.
- The regression checks byte order, swapped frames, clipped samples, missing transactions and evidence failures. It also flips every payload bit after dequeue in both encodings, for 3,072 additional rejection checks.
- The output directory contains raw traces, `guarded.csv`, the deliberately unsafe control `UNPROTECTED.csv` and `regression.log`. [Validation notes](VALIDATION.md) explain the assertions, numerical limits and historical core mapping.

All inputs are synthetic. A testbench drives MMIO and a file bridge feeds the host. No board, processor firmware, physical calibration or real-time guarantee is involved.

## Optional core checks

Can a wrong internal value leave a correct frame? In the [formal checks](formal/README.md), a deliberately injected Q error lasts one clock and disappears before delivery. The edge checks flag both the error and its recovery. With Yosys, Icarus and Python on PATH, run

```sh
python -ISB -u formal/check.py "../new formal run"
```

The solver checks ten one-step properties and one four-edge slot calculation. A reset-started simulation reaches all ten cover points. The [window argument](VALIDATION.md#checking-the-shared-rom-core) combines these results with integer bounds. This scope ends at the core interface.

## Optional FPGA layout comparison

Run `python -ISB pnr/audit.py` to check the saved UP5K SG48 reports and four negative controls. The [rebuild instructions](pnr/README.md) cover mapping, gate simulation and routing with separately supplied tools.

The shared ROM reduced bare-core LUT4s from 338 to 286. With the same serial fixture, the two layouts used 593 and 534 packed logic cells. Both passed the 12 MHz check on modeled paths and failed at 60 MHz. **The timing report omits the combinational DSP path.** These results cannot establish a safe board clock.

## Authorship and use

AI assisted with the RTL, software, synthetic fixtures, test design, execution, review and documentation. The repository includes project-generated material only. External tools are separate. No open-source license has been selected or granted.
