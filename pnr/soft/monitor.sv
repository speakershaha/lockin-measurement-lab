// Extra top module alongside the unchanged serial testbench.
// tb.p is the mapped LUT fixture. The references also see every pin transition.
module monitor;
    wire ready, valid, bitout, dr, dv, dclip;
    wire signed [41:0] di,dq;
    wire [10:0] dg;
    probe_ref r(tb.clk,tb.rst,tb.bit_in,tb.shift_in,tb.offer,tb.take,tb.shift_out,ready,valid,bitout);
    core_dsp d(.clk(tb.clk),.rst(tb.rst),.in_valid(tb.offer),.in_ready(dr),
        .in_x(r.stimulus[15:0]),.in_gap(r.stimulus[16]),.in_clip(r.stimulus[17]),
        .out_valid(dv),.out_ready(tb.take),.out_i(di),.out_q(dq),.out_gaps(dg),.out_clip(dclip));
    integer edges=0, nonzero=0, accepts=0;
    reg fault;
    initial fault=$test$plusargs("fault");
    wire [31:0] lut_product=tb.p.\core.product ;
    wire [31:0] watched=lut_product ^ ((fault && lut_product!=0) ? 32'd1 : 32'd0);
    wire [97:0] rtl_io={ready,valid,r.i,r.q,r.gaps,r.clip};
    wire [97:0] lut_io={tb.can_offer,tb.available,tb.p.i,tb.p.q,tb.p.gaps,tb.p.clip};
    wire [97:0] dsp_io={dr,dv,di,dq,dg,dclip};
    always @(posedge tb.clk) begin
        if(tb.offer && tb.can_offer) accepts=accepts+1;
        #1;
        edges=edges+1;
        if((^rtl_io)===1'bx || lut_io!==rtl_io || dsp_io!==rtl_io)
            $fatal(1,"parallel outputs at edge %0d",edges);
        if({tb.p.stimulus,tb.p.response,tb.bit_out}!=={r.stimulus,r.response,bitout})
            $fatal(1,"serial state at edge %0d",edges);
        if((^r.core.product)===1'bx || watched!==r.core.product || d.product!==r.core.product)
            $fatal(1,"product at edge %0d LUT=%h observed=%h RTL=%h DSP=%h",edges,lut_product,watched,r.core.product,d.product);
        if({tb.p.\core.sample ,tb.p.\core.weight ,tb.p.\core.ai ,tb.p.\core.aq ,
            tb.p.\core.idx ,tb.p.\core.gaps ,tb.p.\core.pending ,tb.p.\core.clip }!==
           {r.core.sample,r.core.weight,r.core.ai,r.core.aq,r.core.idx,r.core.gaps,r.core.pending,r.core.clip}
           || {d.sample,d.weight,d.ai,d.aq,d.idx,d.gaps,d.pending,d.clip}!==
           {r.core.sample,r.core.weight,r.core.ai,r.core.aq,r.core.idx,r.core.gaps,r.core.pending,r.core.clip})
            $fatal(1,"arithmetic state at edge %0d",edges);
        if(lut_product!=0) nonzero=nonzero+1;
    end
    final $display("edges %0d accepts %0d nonzero_product_cycles %0d",edges,accepts,nonzero);
endmodule
