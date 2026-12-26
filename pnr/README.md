# UP5K SG48 placement and routing

The shared ROM saves **52 bare LUT4s** and **59 packed logic cells including the same fixture** in this run. Both layouts pass the 12 MHz check on the paths nextpnr times. **The multiplier path is missing from that check.** Neither result establishes a safe system clock.

| Metric | [Original](../src/original.v) | [Shared ROM](../src/exact.v) |
|---|---:|---:|
| Bare LUT4 / FF / CARRY / MAC16 | 338 / 303 / 100 / 1 | 286 / 267 / 98 / 1 |
| LUT4 / FF including fixture | 436 / 417 | 384 / 381 |
| Packed LC including fixture, out of 5280 | 593 | 534 |
| DSP / global buffers / IO | 1 / 6 / 10 | 1 / 6 / 10 |
| Longest reported same-clock setup path, ns | 28.246 | 26.313 |
| Logic including clock-to-Q and setup, ns | 9.223 | 7.965 |
| Routing on that path, ns | 19.023 | 18.348 |
| Reported frequency over covered paths, MHz | 35.403 | 38.004 |
| Extra 60 MHz timing test | FAIL | FAIL |

## Inspect in seconds

From the repository root with Python 3.12, run

~~~sh
python -ISB pnr/audit.py
~~~

This reads [original](evidence/original.json) and [shared ROM](evidence/exact.json) evidence and checks the source identities, fixture, resource counts, simulated words, timing segment continuity and reciprocal frequency. It also rejects a substituted header, a changed clock target, a changed delay and a missing FF. This command rechecks the archive only. See the [expected timing failures](evidence/stress.txt).

## Rebuild from the two RTL files

The reference run used Windows x64, Python 3.12.16, Yosys 0.66 (7f8fdfd8), Icarus Verilog and vvp 13.0, Node 24.23.0 and nextpnr-ice40 0.11.1. Put yosys, iverilog, vvp and node on PATH. For a portable toolchain use `--bin DIR` to prepend one binary directory. The Yosys tree must contain `share/yosys/ice40/cells_sim.v` next to its bin directory. The tested simulation library has SHA-256 `b5b2bcd86c0d6eea269015aaebff1d5fb66e7ec3f7eded0bde07406e5ac99527`.

For the pinned route engine, open the [YoWASP 0.11.1.0.post826 wheel](https://pypi.org/project/yowasp-nextpnr-ice40/0.11.1.0.post826/#files) as a ZIP. Extract only the following two entries under a local tools directory, keeping the directory layout. Pass the resulting `yowasp_nextpnr_ice40` directory as TOOL_DIR. The [WASI launcher](wasm.cjs) verifies both files against the release RECORD before routing.

| Wheel entry | SHA-256 |
|---|---|
| yowasp_nextpnr_ice40/nextpnr-ice40.wasm | a9848156103bd2202c23453ac2a467d2226b6a31387a7eaeb127a3af7c6c7cc6 |
| yowasp_nextpnr_ice40/share/ice40/chipdb-5k.bin | ef3d16940fad12cb3eb5104adf2fde4d2a3e43039b954e300689dfad9c2146f2 |

Choose a **new** output directory outside the checkout. Keep the work files private as raw EDA reports include local tool paths. Substitute the actual directory names for NEW_DIR and TOOL_DIR.

~~~sh
python -ISB -u pnr/build.py NEW_DIR --wasm TOOL_DIR --stress --require-match
~~~

The command performs fresh mapping, simulation and routing, then checks the expected failures. It compares both compact reports, including the ASC hashes, against the archive. No download or installation occurs. For mapping and simulation alone use `--map-only` without the other switches. A native nextpnr-ice40 on PATH can be tried by omitting `--wasm TOOL_DIR`. This alternative was not tested. Different builds can change mapping and timing. The script pins one allowed CPU and checks for over 6 GiB free RAM on Windows and over 20 GiB free storage. Use a normal Python interpreter with assertions enabled.

## What the comparison checks

* The published exact input has SHA-256 `a72c22068c672dc055c138a0d8f6986e736911e6759e467ca5eeb8a30ffc97eb`. The earlier allowed version differs only in its first comment and line endings. [build.py](build.py) checks the full-file digests and a separate shared body digest. The baseline input is unchanged. The published inputs reproduced both archived bare gate netlists byte for byte.
* [map.ys](map.ys) maps each bare core using `synth_ice40 -device u -dsp`, maps the [10-pin synchronous fixture](probe.v) with a black-box core, then links and flattens without resynthesis. The fixture alone contributes 98 LUT4s and 114 FFs. The checker matches every mapped cell, parameter, connection and boundary bit across the merge, allowing renamed nets. After packing it checks all 303 or 267 core FFs on the same global clock, total LUT and FF packing counts, one connected signed MAC16 and ten fixed I/O locations. Packed LCs include shared LUT/FF sites and implementation overhead. Subtracting 98 from the LC count would give an invalid bare-core estimate.
* [tb.sv](tb.sv) shifts in 18 bits per item, holds each result for five clocks and shifts out 96 bits. Python checks three 1024-item windows against integer sums with rounded sinusoidal coefficients. Tests cover a unit impulse at index 16, signed wraparound stimulus with gaps and clipping, and an all-gap window. The simulation uses the merged gate netlist with no propagation delays. This serial fixture is for measuring area and routing. Its rate does not represent the native stream interface.
* The [PCF](probe.pcf) uses the same pins throughout. Both layouts use UP5K SG48, clock pin 35, 12 MHz, seed 1, one thread, heap placement and router1. The pin selection follows the [iCEBreaker platform description](https://github.com/amaranth-lang/amaranth-boards/blob/main/amaranth_boards/icebreaker.py). No board configuration is supplied. A separate reroute changes only the target to 60 MHz. Both runs completed routing, produced the same ASC bytes as their own 12 MHz run and exited 1 for a timing violation. The script requires that specific failure.
* Each evidence JSON retains all critical paths, utilization, clock summary and selected log lines. Source locations and the full net timing list are omitted. The rebuild inspects each path location against the placed cells and counts DSP references in the full timing list. Compare the final post-route frequencies with the path sums, rather than the earlier placement estimates. Both reported longest clock paths start at an index register, traverse the ready logic and end at a core clock-enable input. Every cell on those paths belongs to the core. Fixture loading still affects the layout.

## Timing coverage and attribution

The signed combinational 16 × 16 DSP is placed at X0/Y5/mac16_0 in each layout. Input and pipeline registers inside the DSP are disabled and its CLK is disconnected. All 32 operand bits come from core FFs and all 32 product bits feed core FFs. All 64 data nets have routing. Yet **zero** of 507 original and 464 shared-ROM detailed timing records name the DSP as driver or sink. The [nextpnr iCE40 timing model](https://github.com/YosysHQ/nextpnr/blob/nextpnr-0.11.1/ice40/arch.cc#L983-L992) classifies DSP ports as registered endpoints. The register-to-register multiplication delay remains unverified. No complete timing closure, external I/O budget, hold analysis, board test, power measurement, seed sweep or full-system placement is claimed.

This is an AI-assisted benchmark and analysis of the repository RTL. The fixture, scripts, test and extracts were prepared with AI assistance. No tool binaries, device database, simulator models or board files are included. [Yosys](https://github.com/YosysHQ/yosys/tree/7f8fdfd8d7bc08c749a2a969388d3425d4f369d5), [Icarus](https://github.com/steveicarus/iverilog/tree/v13_0), [nextpnr](https://github.com/YosysHQ/nextpnr/tree/nextpnr-0.11.1) and the YoWASP package retain their upstream terms.
