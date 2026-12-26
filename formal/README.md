# Checking a 1024-slot lock-in window

Run from the repository root with Python 3.10+, Yosys with the built-in SAT solver, Icarus Verilog and vvp on PATH. The output directory must be new, outside the source tree, with an existing parent. No Python packages, downloads, FPGA or synthesis flow are needed.

~~~sh
python -ISB -u formal/check.py "../new formal run"
~~~

Look for the final **PASS** and exit status 0. A `model found: FAIL!` line labelled `fault` is an expected counterexample to a deliberately damaged copy. A solver timeout, unrecognized result, missing cover, unexpected failure or surviving mutation stops the run. The script writes the exact observer-augmented sources, solver scripts, logs and a short `summary.txt` to the chosen directory.

Tested on Windows, Python 3.14.10, Yosys 0.66 (7f8fdfd8), Icarus 13.0. The script checks the Yosys RTLIL cell layout and log messages. Other versions may need review. Only `src/exact.v` is needed outside this directory. The digest guard requires the exact bytes of the released core, including LF line endings. There is no parameter override.

## Contract

Let k count accepted slots since reset or window start. An input is accepted on a rising edge with in_valid and in_ready. Put x = 0 for a marked gap, otherwise take the signed 16-bit sample. Let a = 2π(k mod 64)/64. The integer reference uses

~~~text
I = sum x * round( 32767 cos a)
Q = sum x * round(-32767 sin a)
~~~

Each result contains I and Q sign-extended to 42 bits each, an 11-bit gap count and the OR of clip on non-gap slots. Gap slots advance phase. The rounding table is generated in Python with binary64 trigonometry. All subsequent range arithmetic uses integers.

This is a single-clock, two-state RTL safety check. One synchronous active-high reset establishes the initial state. Reset suppresses handshakes and cancels all outstanding work, including queued output. For the safety results there are no constraints on data, valid, gap, clip, reset spacing or output readiness. Only accepted values count. A sender promising delivery must separately preserve blocked requests. An unmarked loss outside the interface is invisible. Permanent backpressure can prevent progress. No eventual delivery, timing, analog accuracy, power-up behavior before reset or gate-level equivalence is claimed.

## What the solver checks

| File | Query | Purpose |
| --- | --- | --- |
| [properties.vh](properties.vh) | 10 separate two-frame SAT queries | One arbitrary transition per query. Check reset, control, conservation, flags, capture, phase, product, I, Q and output. |
| [slot.vh](slot.vh) | Five frames spanning four edges | For any slot accepted on the first edge and uninterrupted by reset on the next three, check both multiplier inputs and the two accumulated results, including terminal publication. |
| [check.py](check.py) | RTLIL inspection and 2 × 1024 prefix intervals | Establish the arithmetic operator and rule out overflow for each prefix. |
| [witness.sv](witness.sv) | Reset-started Icarus simulation | Exercise the same ten cover predicates and reject two recovered Q transients. |

The SAT runs start with arbitrary register values. No `assume` cells are permitted. The observers use previous-edge registers or fixed delays. The proof is checked only after enough history has been collected. SAT cover queries constrain the named predicate at the last frame only. Those models alone do not establish reachability from reset.

### Connecting the checks

1. **Reset and legal states.** Reset clears all datapath and output registers. The previous-carry guard in the add checks is discharged by `p_product`, which proves zero carry after every edge. A legal state excludes an occupied output while the last slot is in progress. Reset establishes legality, and `p_balance` proves preservation. A second invariant bounds the gap count by the accepted prefix length and pending output gaps by 1024. It is initialized by reset and preserved by `p_flags`.
2. **Counting and order.** Define debt = idx + (state != 0) + 1024 × pending. On every non-reset transition from a legal state, new debt = old debt + accepted − 1024 × delivered, in [0, 2047]. The index advances exactly once on beat 4. A blocked frame retains all 96 bits. Accepting the last slot while an earlier frame is pending requires a simultaneous transfer. Retirement of that slot cannot overwrite an older frame.
3. **One slot.** The first beat captures the signed or zeroed sample and I coefficient. The next beat selects the Q coefficient. The unmodified design is elaborated separately and its only RTLIL `$mul` must connect signed sample and weight, both 16 bits, to the full 32-bit product wire. The four-edge query observes that wire twice, checks both operand pairs against the acceptance sample and an independently generated coefficient pair, and follows the two results directly to their destinations. It bypasses the registered product in the reference calculation. It leaves the actual multiplier intact. This relies on the tool's semantics for a signed multiply.
4. **Signed arithmetic.** The slot query checks the 41-bit result. The one-step checks also compare against a widened signed sum for |prefix| ≤ 1023B and |term| ≤ B, where B = 32768 × 32767 = 1073709056. Thus 1024B < 2⁴⁰. For each coefficient the extrema occur at sample endpoints −32768 and 32767. Zero lies between them. Adding these intervals per axis checks every prefix, including arbitrary gaps. The exact per-axis final range is [−699375888720, 699375888720]. Extremes need not be simultaneous on both axes.
5. **Window argument.** At idle index k the accumulators equal the sums over the k retired slots. Reset and terminal clear establish k = 0. Idle stalls preserve the sums. The four-edge result extends the prefix by one slot, or publishes the completed sums and starts at zero. An intervening reset discards the partial prefix. Together with the counting invariant this gives a compositional safety argument for each completed window. The induction connecting these lemmas is written here. The solver checked the local transitions and the four-edge implication, without a 4096-edge unrolling or a machine-checked unbounded end-to-end theorem.

## Reading the negative controls

The clean simulation accepts 2048 slots. The first frame waits until edge 8196, when slot 1023 of the next window is simultaneously accepted. The second completes on edge 8199 and is flushed by reset. Ten cover bits in ascending order exercise release and acceptance, clipped gap, blocked last slot, simultaneous transfer, flagged frame, flush, I update, Q update, terminal slot and ordinary slot 17.

Compare `replay.log`, `replay_q17.log` and `replay_q1023.log`. At edge 69 the injected Q offset is +5. At edge 8196 the separate offset is −1. Both recover on the next edge. A single bad sampled value causes two failed **transition** checks, one on entry and one on recovery. Both completed frames and the one transmitted payload remain unchanged. The injected changes are simulation-only copies. These observations require internal register visibility.

The run also tests a dirty reset, skipped index, dropped pending frame, clipped gap, gap data leak, phase error, product corruption, wrong I addition, stale Q, swapped terminal axis and unsigned multiply. Across the 13 mutations, 12 require SAT counterexamples and one requires rejection by the operator audit. See the individual logs and generated `.ys` files for the counterexamples.

AI assistance was used to design, implement, test and document these checks. The input stimuli are synthetic. No third-party tool binaries or datasets are bundled.
