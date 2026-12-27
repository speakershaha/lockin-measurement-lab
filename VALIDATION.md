# Reproducing and interpreting the checks

[English overview](README.md) · [中文说明](README.zh-CN.md)

## Inputs and fixed-point contract

[src/stim.txt.gz](src/stim.txt.gz) contains 12,288 synthetic slots. Each line holds a signed sample, gap bit and clip bit. The 12 windows are independent steady-state segments of a simulated 64 kS/s front end with a 1 kHz cosine reference. Valid 12-bit ADC codes use `x = (code - 2048) * 16`. The fixture includes weak signals, overload, missing samples, aliases and noise. It contains no measurements or reference frames.

Each window spans 1,024 slots. A gap advances phase but contributes no sample or clip indication. Multiply by the nearest integers to `32767 cos(2πk/64)` and `−32767 sin(2πk/64)`. The little-endian frame holds signed 42-bit I and Q, an 11-bit gap count and one clip bit, from low to high. [scalar.c](src/scalar.c) uses tabulated coefficients. [verify.py](verify.py) bins the samples by phase, regenerates a cosine table and accumulates with Python integers. Neither reference supplies receiver input.

The arithmetic check requires exact frames and tags. For complete, unclipped, nonzero windows, wrapped error against `atan2(Q,I)` must be at most 1e−10 degrees. The angle describes the ADC projection. For example, a −23° model input gives about 118.902290° at the ADC in `exact` window 2 after front-end phase shift.

| Status | Interpretation |
|---|---|
| SUPPRESSED | Batch check failed. No angle callback. |
| WITHHELD | Verified frame with at least one gap or a clip. |
| UNDEFINED_ZERO | Both projections are zero. |
| UNTRUSTED_WEAK | Mathematical angle exists but `2 hypot(I,Q)/(32767 × 1024) < 1` peak code. |
| UNCALIBRATED | Mathematical phase, no absolute calibration. |

## Fixtures and negative controls

All indices start at zero. [run.py](run.py) compiles both RTL cores separately and invokes [capture.sv](src/capture.sv) with synthetic samples only. Each capture must produce 82,158 cycles, 80 stalled cycles, 192 handshake bytes, eight pair commits and 88 recorded MMIO service transactions. The testbench issues one slot every five cycles. The host cannot feed back into a completed capture.

- `original` and `exact` use identical inputs. Four appended windows cover a three-impulse cancellation leaving (0, −1), 1,024 missing slots, a signed extreme pair and a negative extreme. Window 12 must show −90° with a weak warning. Window 0 must remain blank. In windows 4 and 5, identical overload codes differ in the simulated clip flag. Window 5 illustrates a missed overload.
- `probe` changes global slot 16 from −16 to zero and changes the payload and clip bit of an already missing slot at 6205. Only frame 0 may change, by ΔQ = −524272. A stale capture must disagree only there.
- `extra` replaces the first six windows with impulses around the weak threshold and explicit gap and clip cases. In the downstream fault, transaction 20 changes from `R 16 00100000` to `R 16 00000000`. This erases bit 84 in window 3. Compare `extra.bus` and `erase_gap.bus`.
- `upstream` changes slot 3073 from `-32768 1 1` to `0 0 0` **before** simulation. The new handshake digest must differ from `extra.proof` even with the same test ID. The complete bus and both receiver logs must equal the downstream fault byte for byte. Both guarded CLIs must accept this separate new capture.

The [C bridge](src/replay.c) checks operation order, addresses and write values. The [queue](src/rx.c) uses 208 bytes, draining two records after segment seven and the rest after segment eight. Mode 13 stores 13 or 14 bytes per frame, mode 14 always stores 14. Both apply the same plausibility checks. Cumulative bytes written can exceed capacity.

[guard.py](guard.py) seals committed source handshake bytes before fault injection. Its SHA-256 input contains the fixed protocol prefix `L1/guard/v2` followed by a null byte, eight identity bytes, a little-endian 32-bit count and, per frame, a 32-bit ordinal, 16-bit pair tag and 12 payload bytes. Tags assume reset followed by eight consecutive two-frame commits. Only the low 16 bits of the tag read survive the receiver. The digest does not cover every bus field. It adds 32 bytes to 192 bytes of payload, plus eight if the identity travels separately. The display waits for the final queue statistics.

The original 22 CLI checks require six successful batches and 16 refusals. The paired API tests verify zero callbacks on refusal. Two more calls cover upstream substitution. [tests_gate.py](tests_gate.py) separately flips every payload bit, removes and duplicates each record, and tests malformed evidence and queue statistics. Those checks start after dequeue. [regression.py](regression.py) deliberately computes unprotected values for comparison. The standalone [display.py](display.py) has no fallback to that control.

## Checking the shared ROM core

Run `python -ISB -u formal/check.py "../new formal run"` with Yosys and Icarus on PATH. [Proof details](formal/README.md) give the assumptions, induction argument and negative controls. The released [exact core](src/exact.v) is pinned byte for byte. The checks leave its logic intact and add observers to temporary copies.

The SAT jobs use arbitrary initial register values, with no assumptions about data or backpressure. A reset establishes the legal state. Ten single-transition properties cover reset, control, outstanding slots, quality flags and arithmetic. One additional four-edge check follows the two products of an accepted slot through retirement if reset does not interrupt it. The script audits signed multiplier wiring and checks each axis at every prefix length. The argument joining these lemmas across 1,024 slots is written out. There is no unbounded machine proof of the full system or guarantee of progress under permanent backpressure.

Ten SAT witnesses have matching coverage in reset-started simulation. Across 13 mutations, 12 require SAT counterexamples and the unsigned multiplier is caught by the structural check. The simulation accepts 2,048 slots, transfers one frame and flushes the other on reset. In separate runs, Q changes by +5 on edge 69 or −1 on edge 8196 and recovers one clock later. Both completed frames still match. The observer prints core signals as `{I,Q,gaps,clip}` from high to low. The [byte adapter](src/tt_um_l1_byte.v) serializes `{clip,gaps,Q,I}` starting at the low byte. Compare fields when reading the two logs.

## Core area, separately measured in synthesis

Earlier Yosys 0.66 (7f8fdfd8) mapping of the two bare cores used `synth_ice40 -device u -dsp -top lockin_core`. Public RTL has the same logic, with comments and line endings cleaned up. The default experiment does no synthesis. For an optional comparison with a separately installed Yosys, run each module on its own.

```sh
yosys -p "read_verilog src/original.v; synth_ice40 -device u -dsp -top lockin_core; check -assert; stat"
yosys -p "read_verilog src/exact.v; synth_ice40 -device u -dsp -top lockin_core; check -assert; stat"
```

| Bare core | LUT4 | Flip-flops | Carry | MAC16 |
|---|---:|---:|---:|---:|
| [Original](src/original.v) | 338 | 303 | 100 | 1 |
| [Shared ROM](src/exact.v) | 286 | 267 | 98 | 1 |

The shared ROM uses a quarter-cycle offset for Q. Products keep all 32 bits. For any prefix, `1024 × 32768 × 32767 < 2^40` bounds the magnitude of each sum, so 41 signed bits suffice before sign extension to 42. Only N = 1024 is supported here. These bare-core counts exclude any test wrapper, peripheral and host. The timing model omitted the DSP multiplication path. No board frequency has been measured.

## Placement and routing with a serial fixture

The [UP5K SG48 comparison](pnr/README.md) routes both cores with the same ten-pin fixture, pin assignments, placer, router and seed. Run `python -ISB pnr/audit.py` to inspect the archived evidence. The separate rebuild uses external tools and a device database. It also checks the mapped design with three synthetic windows per core in zero-delay gate simulation.

The fixture adds 98 LUT4s and 114 flip-flops before packing. After packing, the two complete fixtures use 593 and 534 logic cells respectively. A packed logic cell may combine a LUT and a flip-flop, so its count cannot be compared directly to the bare LUT4 counts. Neither fixture includes the MMIO subsystem.

The longest reported same-clock paths take 28.246 ns and 26.313 ns. Both layouts pass the modeled 12 MHz check and both [60 MHz reroutes fail timing](pnr/evidence/stress.txt). Each MAC16 has all 64 data pins routed, yet neither detailed report has a DSP driver or sink timing record. The reported 35.403 and 38.004 MHz apply only to covered paths. This leaves the combinational multiply path, full-system timing and hardware operation unverified.

## Provenance and source checks

The RTL, host programs, coefficients, synthetic samples, tests and generated demo are project artifacts developed with AI assistance. No third-party CPU, analog device model, cell library, recorded waveform, simulator or compiler is bundled. The byte-port naming describes the interface only. No tapeout or vendor endorsement is implied. No open-source license has been granted.

`python integrity.py` checks the root Python and Markdown files, demo, Git attributes and ignore rules, RTL sources, formal properties, both placement studies, overload experiment, carrier and figures against [SOURCES.sha256](SOURCES.sha256). Text uses canonical LF, gzip uses exact bytes. Git requests LF except for the three byte-preserved overload records (READY, SHA256SUMS and results.txt). The nested verifier checks exact bytes. After intentionally editing and reviewing sources, `python integrity.py --refresh` rebuilds the manifest. Hashes check accidental changes only. The demo timestamp varies by run. The main experiment uses no historical captures or external project paths as inputs.

## Model to slot bridge

[bridge.py](bridge.py) maps VDD and node 0 to the board rails. It compares the model's passive elements with the BOM and pin table, then deliberately reroutes R37 and multiplies C36 by ten. Both edits must fail. This checks connectivity and nominal values only. The model assumes ideal stages with clipping and a steady-state RC response. No SPICE simulator, op-amp macro-model, dynamic ADC input model or calibration was used.

The standalone [lock record](overload/LOCK.md) and [results](overload/results.txt) predate the digital bridge. The intended synthetic reference is a band-limited tone near 1 kHz, 50 Ω source, no DC and at most 100 mV peak open circuit. Out-of-envelope signals are software counterexamples only. At 64 kS/s the bridge converts each 12-bit code to (code − 2048) × 16. The waveform veto is diagnostic only. Internal simulated peaks beyond 0.1 to 3.2 V label a model overload. A clear clip bit cannot certify analog headroom.

| H2 + H3 test | Misses / 195 overloaded | False alarms / 399 linear |
|---|---:|---:|
| ADC headroom | 195 | 0 |
| Lag check plus headroom | 33 | 0 |
| Coherent-bin check plus headroom | 21 | 78 |

The 78 false alarms are at 3906.25 Hz. The lag check misses more overloads. With 1.5 LSB noise it also rejects 12 of 12 linear examples in a separate stress set. No detector dominates. The 1,007 windows include 459 previously known examples. These are deterministic model cases, not independent field statistics.

Frames 0 and 1 straddle a modeled 4 kHz limit by ±10 nV at the source. Frame 2 uses 280 mV peak and 83 Ω. The first stage exceeds the modeled limit at 384 of 1,024 sampling instants. Frame 3 is a 50 mV peak 1 kHz reference. Frames 4 and 5 alter its flags. Frames 6–15 sweep input phase from 15° through 150°. The new batch must match the integer reference, captured MMIO, source record and each host output. The wrong batch proof must fail. No analog truth enters the transaction stream.

## Reproducing the illustrations

Run `python -ISB figures.py` to compare the seven SVGs. `--write` regenerates them for development. The extended run compares both the [fault rows](figures/failure.csv) and [bridge rows](figures/bridge.csv) with fresh output. The upstream legacy value follows from byte equality with the erased-gap case. The timing plot uses the two saved route studies. [placement.py](placement.py) reconstructs tile counts from a fresh shared-ROM LUT build and checks every setup entry, port and tile against the compact report. The map joins endpoints, without attempting wire reconstruction. The board drawing reads editable, unfilled KiCad layers and simplifies pad shapes. The power diagram summarizes net roles and the recorded negative tests. The data-flow drawing explains the software boundary.
