// Directed reachability and negative controls. No formal assumptions here.
module witness;
  reg clk=0, rst=1, v=0, gap=0, clip=0, pop=0;
  reg signed [15:0] x=0;
  wire ready,valid,oc;
  wire signed [41:0] oi,oq;
  wire [10:0] og;
  lockin_core dut(clk,rst,v,ready,x,gap,clip,valid,pop,oi,oq,og,oc);
  reg [9:0] hits=0;
  wire [9:0] points={dut.slot_regular,dut.slot_terminal,dut.c_qadd,dut.c_add,
                     dut.c_flush,dut.c_frame,dut.c_both,dut.c_stall,dut.c_gap,dut.c_start};
  wire [9:0] checks={dut.p_frame,dut.p_q,dut.p_i,dut.p_product,dut.p_phase,
                     dut.p_capture,dut.p_flags,dut.p_balance,dut.p_control,dut.p_reset};
  integer n=0,t=0,accepted=0,sent=0,errors=0;
  integer f,r,count;
  initial begin
    f=$fopen("stim.txt","r");
    if (!f || $fscanf(f,"%d",count)!=1 || count<1) $fatal(1,"stimulus");
    repeat(count) begin
      r=$fscanf(f,"%d%d%d%d%d%d",rst,v,x,gap,clip,pop);
      if (r!=6) $fatal(1,"missing stimulus");
      #2;
      if(n>0) begin
        if(checks!==10'h3ff || (n>=4 && dut.slot_result!==1'b1)) begin
          $display("ERROR edge=%0d checks=%b slot=%b",n-1,checks,dut.slot_result);
          errors=errors+1;
        end
        for(t=0;t<10;t=t+1)
          if(!hits[t] && points[t]===1'b1 && (t<8 || n>=4)) begin
            $display("COVER bit=%0d after_edge=%0d",t,n-1);
            hits[t]=1;
          end
        if(n==70 || n==71 || n==8197 || n==8198)
          $display("TRACE edge=%0d idx=%0d state=%0d I=%0d Q=%0d",n-1,dut.idx,dut.state,$signed(dut.ai),$signed(dut.aq));
      end
      if(v && ready) accepted=accepted+1;
      if(valid && pop) begin
        sent=sent+1;
        $display("SEND %0d %024h",n,{oi,oq,og,oc});
      end
      #1; clk=1; #1;
      if (dut.pending && dut.idx==0 && dut.state==0 && n>0 && !rst &&
          (n==4096 || n==8199))
        $display("FRAME %0d %024h",n,{oi,oq,og,oc});
      #1; clk=0; n=n+1;
    end
    $display("END hits=%b accepted=%0d sent=%0d errors=%0d",hits,accepted,sent,errors);
    if(hits!==10'h3ff || accepted!=2048 || sent!=1) $fatal(1,"coverage");
    $finish;
  end
endmodule
