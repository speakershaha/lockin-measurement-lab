// AI-assisted verification only. Inserted before endmodule in the temporary copy.
// All d_* registers sample the pre-edge operands, independently of DUT enables.
wire f_take = in_ready && in_valid;
wire f_pop = out_valid && out_ready;
wire f_busy = state != 0;
wire [10:0] f_slots = {1'b0,idx} + f_busy;
wire [12:0] f_debt = {2'b0,f_slots} + (pending ? 13'd1024 : 13'd0);
wire f_legal = !(pending && idx == 1023 && f_busy);
wire [95:0] f_bus = {out_i,out_q,out_gaps,out_clip};
wire f_meta = gaps <= f_slots && (!pending || out_gaps <= 1024);

reg d_rst,d_take,d_pop,d_pending,d_gap,d_clip,d_sticky,d_carry;
reg d_legal,d_meta;
reg [1:0] d_state;
reg [9:0] d_idx;
reg [10:0] d_gaps;
reg [12:0] d_debt;
reg [95:0] d_bus;
reg signed [15:0] d_input,d_sample,d_weight;
reg signed [31:0] d_mul,d_product;
reg signed [40:0] d_i,d_q;
always @(posedge clk) begin
  d_rst <= rst; d_take <= f_take; d_pop <= f_pop; d_pending <= pending;
  d_gap <= in_gap; d_clip <= in_clip; d_input <= in_x;
  d_legal <= f_legal; d_meta <= f_meta;
  d_debt <= f_debt; d_bus <= f_bus; d_idx <= idx; d_state <= state;
  d_gaps <= gaps; d_sticky <= clip;
  d_sample <= sample; d_weight <= weight; d_product <= product;
  d_mul <= mul; d_carry <= carry;
  d_i <= ai; d_q <= aq;
end
wire f_retire = d_state == 3;
wire f_full = f_retire && d_idx == 1023;
wire [9:0] f_advance = d_idx + 10'd1;
wire [1:0] f_next = d_state + 2'd1;
wire [12:0] f_account = d_debt + {12'b0,d_take} - (d_pop ? 13'd1024 : 13'd0);

(* keep *) wire p_reset =
  (!rst || (!in_ready && !out_valid)) &&
  (!d_rst || (f_legal && f_meta && !f_debt && !pending && !idx && !state &&
              !ai && !aq && !gaps && !clip && !f_bus &&
              !sample && !weight && !product && !carry));

(* keep *) wire p_control =
  (in_ready == (!rst && !f_busy && (idx != 1023 || !pending || out_ready))) &&
  (out_valid == (!rst && pending)) &&
  (d_rst || ((state == (d_state == 0 ? {1'b0,d_take} : f_next)) &&
             (idx == (f_retire ? f_advance : d_idx)) &&
             (pending == (f_full || (d_pending && !d_pop)))));

(* keep *) wire p_balance = d_rst || !d_legal ||
  (f_legal && f_debt < 2048 && f_debt == f_account &&
   (!f_full || !d_pending) &&
   (!(d_pending && !d_pop) || (pending && f_bus == d_bus)));

(* keep *) wire p_flags = d_rst ||
  (gaps == (f_full ? 11'd0 : d_gaps + {10'd0,(d_take && d_gap)}) &&
   clip == (!f_full && (d_sticky || (d_take && d_clip && !d_gap))) &&
   (!f_full || (out_gaps == d_gaps && out_clip == d_sticky)) &&
   (!d_meta || f_meta));

(* keep *) wire p_capture = d_rst ||
  (sample == (d_take ? (d_gap ? 16'd0 : d_input) : d_sample));
// ref_pair() is independently generated from round(32767*cos), round(-32767*sin).
wire [31:0] f_pair = ref_pair(d_idx[5:0]);
(* keep *) wire p_phase = d_rst ||
  (weight == (d_take ? f_pair[31:16] : d_state == 1 ? f_pair[15:0] : d_weight));
// The uninstrumented RTLIL cell audit checks signed operands, wiring and full width.
(* keep *) wire p_product = !carry && (d_rst || product == d_mul);

// One extra sign bit detects wrap. B = 32768*32767; L = 1023*B.
// Prove modular update for ALL operands when d_carry=0, plus signed equality
// for every prefix in [-L,L] with product in [-B,B].
wire signed [41:0] f_di = {d_i[40],d_i};
wire signed [41:0] f_dq = {d_q[40],d_q};
wire signed [41:0] f_term = {{10{d_product[31]}},d_product};
wire signed [41:0] f_sum_i = f_di + f_term;
wire signed [41:0] f_sum_q = f_dq + f_term;
localparam signed [41:0] F_B = 42'sd1073709056;
localparam signed [41:0] F_L = 42'sd1098404364288;
wire f_term_ok = f_term >= -F_B && f_term <= F_B;
wire f_i_ok = f_term_ok && f_di >= -F_L && f_di <= F_L;
wire f_q_ok = f_term_ok && f_dq >= -F_L && f_dq <= F_L;

(* keep *) wire p_i = d_rst ||
  (d_state == 2 ?
    (d_carry || (ai == f_sum_i[40:0] && (!f_i_ok || {ai[40],ai} == f_sum_i))) :
    ai == (f_full ? 41'd0 : d_i));
(* keep *) wire p_q = d_rst ||
  (f_retire && !f_full ?
    (d_carry || (aq == f_sum_q[40:0] && (!f_q_ok || {aq[40],aq} == f_sum_q))) :
    aq == (f_full ? 41'd0 : d_q));
(* keep *) wire p_frame = d_rst ||
  (f_full ?
    (out_i == f_di && (d_carry ||
      (out_q == {f_sum_q[40],f_sum_q[40:0]} && (!f_q_ok || out_q == f_sum_q)))) :
    f_bus == d_bus);

// Cover the same expressions with free-state SAT and with a reset-started RTL run.
(* keep *) wire c_start = d_rst && f_take && !in_gap && in_x == -32768;
(* keep *) wire c_gap = !d_rst && d_take && d_gap && d_clip && !clip && sample == 0;
(* keep *) wire c_stall = !d_rst && d_pending && !d_pop && !rst &&
  idx == 1023 && state == 0 && in_valid && !in_ready && !out_ready && out_valid;
(* keep *) wire c_both = !d_rst && d_idx == 1023 && d_take && d_pop && state == 1;
(* keep *) wire c_frame = !d_rst && f_full && !d_carry && f_q_ok &&
  f_term != 0 && pending && out_i != 0 && out_q != 0 && out_clip && out_gaps != 0;
(* keep *) wire c_flush = d_rst && d_pending && !pending && !f_debt;
(* keep *) wire c_add = !d_rst && d_state == 2 && f_i_ok && !d_carry &&
  f_term < 0 && f_sum_i != 0;
(* keep *) wire c_qadd = !d_rst && d_state == 3 && !f_full && f_q_ok &&
  !d_carry && f_term > 0 && f_sum_q != 0;
