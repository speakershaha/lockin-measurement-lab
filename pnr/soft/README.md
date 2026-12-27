# A routed multiplier that the timing report can trace

This optional UP5K SG48 build implements the signed multiplier with LUTs and carry chains. It addresses the missing combinational multiplier arc in the [hard-DSP experiment](../README.md) by measuring a **different implementation**. The same RTL, serial fixture, pin assignments and 12 MHz target are used. The shared-ROM version adds **752 packed logic cells** versus its hard-DSP layout.

| Seed 1, with the same 10-pin fixture | [Shared ROM](evidence/exact.json) | [Original](evidence/original.json) |
|---|---:|---:|
| Bare LUT4 / FF / carry | 1068 / 267 / 126 | 1122 / 303 / 128 |
| Mapped LUT4 / FF including fixture | 1166 / 381 | 1220 / 417 |
| Packed LC / 5280 | 1286 | 1347 |
| Prior layout LC with one DSP | 534 | 593 |
| DSP in this route | 0 | 0 |
| Reported setup path, ns | 38.567 | 38.711 |
| Logic including clock-to-Q and setup, ns | 15.427 | 15.598 |
| Routing, ns | 23.140 | 23.113 |
| Tool frequency, MHz | 25.929 | 25.832 |
| 12 MHz / 60 MHz | pass / fail | pass / fail |
| FF capture pins found / connected | 1712 / 1712 | 1827 / 1827 |
| Driver event labels, clock / async | 834 / 878 | 829 / 998 |

## Reproduce

Run from the repository root. For the first command Python 3.12 suffices. For the second, use the [same tool versions and wheel files](../README.md#rebuild-from-the-two-rtl-files) as the DSP comparison. Replace NEW_DIR with a new path outside the checkout, and TOOL_DIR with the unpacked YoWASP directory. A portable Yosys and Icarus bin directory can be supplied with `--bin DIR`.

~~~sh
python -ISB pnr/soft/run.py
python -ISB -u pnr/soft/run.py --out NEW_DIR --wasm TOOL_DIR --require-match
~~~

The first command checks saved inputs, results and delay sums, then deliberately corrupts a count, a delay and the DSP count in memory. The second remaps, simulates and routes both variants, checks two expected failures per variant and compares the regenerated records including ASC hashes. Work directories contain local EDA paths and should remain private. No tool, database or network access is bundled into the scripts.

## How to read the evidence

1. [run.py](run.py) removes only the two `-dsp` switches from the common [mapping recipe](../map.ys) for the LUT build. It checks the linked cells and boundary nets. Only LUT4, carry and FF primitives survive in the core. Only logic cells, global buffers and I/O appear after routing. A second, separate synthesis reproduces the prior DSP gate hash for simulation. The reference DSP layout counts come from the parent archive.
2. The unchanged [serial stimulus](../tb.sv) runs three 1024-item windows. [monitor.sv](monitor.sv) samples after every rising edge and compares the published RTL, mapped LUT design and mapped DSP reference on handshake signals, window outputs, samples, coefficients, product, accumulators, index and flags. It also checks the two serial fixtures against each other. Each build agrees on 58,684 sampled edges, including 18,458 nonzero product cycles. The 96-bit words match the Python integer reference. Injecting a one-bit error in the observed LUT product makes the monitor stop at edge 326, before the first completed window. Zero-delay gate simulation covers this stimulus only.
3. [coverage_check.py](coverage_check.py) links each mapped sample, weight and product bit to its actual physical FF using net aliases. It traces each product input cone backwards through LUT and carry pins to its launching FFs. Product bit *i* reaches bits 0 through min(*i*, 15) of both operands. This tests structural connectivity, without assuming a cell name denotes multiplication.
4. In **both** routed designs the reported longest same-clock path runs from `weight[9]` to `product[31]`. The checker verifies every step against routed pin nets and placement, then sums 55 delays and checks the reciprocal against the tool frequency. The JSON field `setup` stores each step as type, delay in ns, source site and pin, destination site and pin. All 95 connected LUT inputs serving the 32 product registers have positive-edge driver and capture events. All connected FF-site I0–I3, CEN and SR pins appear as capture endpoints. Clock and async counts reflect the labels in detailed net timing records. Presence of a pin alone does not prove every path into it meets timing.
5. Both separate 60 MHz reroutes complete routing and exit 1 for the expected setup violation. Each generates the same ASC as its corresponding 12 MHz case. The hard-DSP timing gap remains open. No hardware measurements, external I/O budgets, hold sign-off, independent device model, full-system route or seed sweep are claimed.

The scripts, monitor and evidence were developed with AI assistance. They reuse the repository's own RTL and parent fixture. See the [tool and source notes](../README.md#timing-coverage-and-attribution) for third-party provenance. No redistribution of tools, simulation models or device data is required.
