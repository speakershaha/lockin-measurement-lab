# Lock-in measurement lab

[中文说明](README.zh-CN.md) · [Offline demo in Chinese](demo.html) · [Experiment and sources](VALIDATION.md) · [Project site](https://speakershaha.github.io/lockin/) · [Video](https://speakershaha.github.io/assets/lockin/demo.mp4)

**A missing sample can turn a blank readout into a convincing 0°.** Two windows have the same projection, I = 16,776,704 and Q = 0. Only one is complete. Clear a single gap bit during transfer and a receiver that checks numeric plausibility alone displays zero for both.

This experiment runs a fixed-point lock-in core and a memory-mapped peripheral in RTL simulation, then passes the observed transactions through a host C receiver. A separate record of the source handshakes lets the display reject the damaged batch.

| Window 3 of the same test | Legacy display | Checked display |
|---|---|---|
| Missing slot correctly flagged | Blank | Blank |
| Flag erased after capture | 0° | Entire batch suppressed |
| Zero inserted before capture, gap never reported | 0° | 0° — undetectable here |

The last two cases produce **identical receiver bytes**. The point at which the error occurs changes what the source can attest to.

![Synthetic samples, RTL, transaction capture and checked host output](figures/chain.svg)

> **Software experiment and design review only.** The FPGA fixture and Pico H carrier are separate studies. There is no integrated hardware system. Do not fabricate, assemble or power the design.

## Quick start

Use Python 3.10+ with its standard library. Put GCC with C11 atomics, Icarus Verilog (`iverilog`) and `vvp` on PATH. Run from the repository root with a fresh output directory outside the checkout.

```sh
python run.py "../new run"
```

Look for `PASS` and open `../new run/demo.html` locally. The [saved page](demo.html) is a record of an actual run. Opening it does no computation. For an English text walkthrough, compare the three commands below.

**Trust boundary.** The receiver needs the expected batch identity and digest through a trusted channel. The demo models that channel with local files. The digest is unsigned. Replaying a trusted bundle, exchanging identical payloads and failing to flag analog overload can all escape detection. An error suppresses all 16 frames, including the good ones.

## From a circuit model to the host

Use Python 3.12 with the tools above. The first command runs the original experiment, then sends 16 synthetic windows through the RTL and both host encodings. The second is an independent standard-library entry point. Use fresh destinations each time.

~~~sh
python -ISB -X utf8 run.py --extended ../extended
python -ISB -X utf8 run.py --review ../review
~~~

Require **EXTENDED PASS** and exit status 0 for the first command. Inspect `analog.slots`, `analog.bus` and `analog.csv` against the [16 expected rows](figures/bridge.csv). Review alone recomputes 1,007 model windows, checks 15 passive values and 30 terminals, verifies the figures and reads the saved board and FPGA reports. It does not run RTL, KiCad or routing tools.

![Two identical ADC windows and a third waveform with the same zero projection](figures/adc.svg)

A 20 nV change in synthetic 4 kHz input peak changes the sign of first-stage headroom. Every byte of the first two ADC windows remains identical. The third window is heavily overloaded. A raw-sample check flags its distortion, yet all three yield zero I and Q at 1 kHz. Frame 3 gives an uncalibrated phase. Frames 4 and 5 are withheld for a gap and a clip flag. Indices start at zero. **Analog state stays unknown in every frame.**

The [standalone model](overload/README.md) retains its original scope. The new bridge passes only samples and flags. Internal margins are scoring data. The 4 kHz stress case is outside the assumed operating envelope. See [model boundaries](VALIDATION.md#model-to-slot-bridge).

## Three checks to try

![Correct gap, erased flag and unreported upstream substitution](figures/failure.svg)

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

### What a traceable multiplier costs

The [DSP-free comparison](pnr/soft/README.md) keeps device, fixture and seed fixed. The shared ROM uses 1,286 logic cells, an increase of 752. The reported multiplier path takes 38.567 ns including 23.140 ns of routing. Both LUT implementations fail at 60 MHz. The hard-DSP timing gap remains open.

![Resource and timing trade-off](figures/timing.svg)
![Tile occupancy and timing endpoints from the routed design](figures/placement.svg)

The map uses actual placement. Orange links join timing endpoints. Same-tile steps overlap. After rebuilding, run `python -ISB placement.py NEW_DIR/exact` to compare occupancy across 1,286 cells and all 55 timing records.

## Why check assembly separately?

The [carrier checks](carrier/README.md) cover fill, reopening, netlists, holes and fault injection. The underside is mirrored and ground fill omitted. Marking R91 unpopulated can leave ERC clean. The independent assembly check rejects that variant. The power diagram shows connectivity only. No power consumption measurement or manufacturing bundle is included.

![KiCad front and underside](figures/layout.svg)
![Rail connectivity and two failing controls](figures/power.svg)

## Authorship and use

The repository includes project-generated material only. External tools are separate. No open-source license has been selected or granted.

AI assisted with writing the RTL and software, generating synthetic fixtures, designing and running tests, implementing and rerunning the extensions, reviewing the work and preparing documentation. Independently reviewed and verified by the project author. This statement does not imply third-party review.

## Related projects

[robust-psd-bench](https://github.com/speakershaha/robust-psd-bench) + [robust-psd-c](https://github.com/speakershaha/robust-psd-c) · [ofdm-receiver-lab](https://github.com/speakershaha/ofdm-receiver-lab) · [streaming-dsp-rtl](https://github.com/speakershaha/streaming-dsp-rtl) · [silverbox-system-identification](https://github.com/speakershaha/silverbox-system-identification) · [digital-trace-analysis](https://github.com/speakershaha/digital-trace-analysis)
