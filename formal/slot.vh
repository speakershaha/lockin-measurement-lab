// Four edges, five SAT frames. The product cut is observational only.
// No change to the multiplier. Its operands are checked against the accepted
// sample and both independent coefficients. Its two results are followed
// directly to the accumulator or the terminal frame, bypassing product.
reg [3:0] takes;
reg [2:0] resets;
reg [9:0] base_slot;
reg signed [40:0] base_i,base_q;
reg [15:0] base_sample;
reg [31:0] base_pair;
reg first_inputs,second_inputs;
reg signed [31:0] term_i,term_q;
always @(posedge clk) begin
  takes <= {takes[2:0],in_valid && in_ready && !rst};
  resets <= {resets[1:0],rst};
  if (in_valid && in_ready && !rst) begin
    base_slot <= idx;
    base_i <= ai;
    base_q <= aq;
    base_sample <= in_gap ? 16'h0 : in_x;
    base_pair <= ref_pair(idx[5:0]);
  end
  if (takes[0]) begin
    first_inputs <= sample == base_sample && weight == base_pair[31:16];
    term_i <= mul;
  end
  if (takes[1]) begin
    second_inputs <= sample == base_sample && weight == base_pair[15:0];
    term_q <= mul;
  end
end
wire slot_live = takes[3] && !resets;
wire signed [40:0] si = base_i + {{9{term_i[31]}},term_i};
wire signed [40:0] sq = base_q + {{9{term_q[31]}},term_q};
(* keep *) wire slot_result = !slot_live ||
  (first_inputs && second_inputs && !takes[2:0] && state == 0 &&
    (base_slot == 1023 ?
      (idx == 0 && !ai && !aq && pending && out_i == {si[40],si} && out_q == {sq[40],sq}) :
      (idx == base_slot + 10'd1 && ai == si && aq == sq)));
(* keep *) wire slot_terminal = slot_live && base_slot == 1023 && term_i != 0 && term_q != 0;
(* keep *) wire slot_regular = slot_live && base_slot == 17 && term_i != 0 && term_q != 0;
