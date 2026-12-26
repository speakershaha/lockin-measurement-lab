// Shared 64-entry coefficient ROM. Full 16 x 16 product. N=1024 only.
`default_nettype none
module lockin_core #(parameter integer N=1024)(
 input wire clk,rst,in_valid,output wire in_ready,
 input wire signed [15:0] in_x,input wire in_gap,in_clip,
 output wire out_valid,input wire out_ready,
 output reg signed [41:0] out_i,out_q,
 output reg [10:0] out_gaps,output reg out_clip);
 localparam X=16,C=16,P=32,A=41,S=0;
 reg [9:0] idx;
 reg [1:0] state;
 reg [10:0] gaps;
 reg clip,pending;
 reg signed [X-1:0] sample;
 reg signed [C-1:0] weight;
 reg signed [P-1:0] product;
 reg carry;
 reg signed [A-1:0] ai,aq;
 function [15:0] coeff;
   input [5:0] p;
   begin
     case(p)
       6'd0: coeff=16'd32767;
       6'd1: coeff=16'd32609;
       6'd2: coeff=16'd32137;
       6'd3: coeff=16'd31356;
       6'd4: coeff=16'd30273;
       6'd5: coeff=16'd28898;
       6'd6: coeff=16'd27245;
       6'd7: coeff=16'd25329;
       6'd8: coeff=16'd23170;
       6'd9: coeff=16'd20787;
       6'd10: coeff=16'd18204;
       6'd11: coeff=16'd15446;
       6'd12: coeff=16'd12539;
       6'd13: coeff=16'd9512;
       6'd14: coeff=16'd6393;
       6'd15: coeff=16'd3212;
       6'd16: coeff=16'd0;
       6'd17: coeff=16'd62324;
       6'd18: coeff=16'd59143;
       6'd19: coeff=16'd56024;
       6'd20: coeff=16'd52997;
       6'd21: coeff=16'd50090;
       6'd22: coeff=16'd47332;
       6'd23: coeff=16'd44749;
       6'd24: coeff=16'd42366;
       6'd25: coeff=16'd40207;
       6'd26: coeff=16'd38291;
       6'd27: coeff=16'd36638;
       6'd28: coeff=16'd35263;
       6'd29: coeff=16'd34180;
       6'd30: coeff=16'd33399;
       6'd31: coeff=16'd32927;
       6'd32: coeff=16'd32769;
       6'd33: coeff=16'd32927;
       6'd34: coeff=16'd33399;
       6'd35: coeff=16'd34180;
       6'd36: coeff=16'd35263;
       6'd37: coeff=16'd36638;
       6'd38: coeff=16'd38291;
       6'd39: coeff=16'd40207;
       6'd40: coeff=16'd42366;
       6'd41: coeff=16'd44749;
       6'd42: coeff=16'd47332;
       6'd43: coeff=16'd50090;
       6'd44: coeff=16'd52997;
       6'd45: coeff=16'd56024;
       6'd46: coeff=16'd59143;
       6'd47: coeff=16'd62324;
       6'd48: coeff=16'd0;
       6'd49: coeff=16'd3212;
       6'd50: coeff=16'd6393;
       6'd51: coeff=16'd9512;
       6'd52: coeff=16'd12539;
       6'd53: coeff=16'd15446;
       6'd54: coeff=16'd18204;
       6'd55: coeff=16'd20787;
       6'd56: coeff=16'd23170;
       6'd57: coeff=16'd25329;
       6'd58: coeff=16'd27245;
       6'd59: coeff=16'd28898;
       6'd60: coeff=16'd30273;
       6'd61: coeff=16'd31356;
       6'd62: coeff=16'd32137;
       6'd63: coeff=16'd32609;
       default:coeff=0;
     endcase
   end
 endfunction
 wire [15:0] cw=coeff(idx[5:0]+(state==1 ? 6'd16 : 6'd0));
 wire signed [X+C-1:0] mul=sample*weight;
 wire signed [A-1:0] addend=product;
 wire signed [A-1:0] next_i=ai+addend+carry;
 wire signed [A-1:0] next_q=aq+addend+carry;
 wire signed [41:0] extend_i=ai, extend_q=next_q;
 wire last=idx==N-1;
 assign in_ready=!rst && state==0 && (!last || !pending || out_ready);
 assign out_valid=!rst && pending;
 always @(posedge clk) begin
   if(rst) begin
     idx<=0; state<=0; pending<=0; ai<=0; aq<=0; gaps<=0; clip<=0;
     out_i<=0; out_q<=0; out_gaps<=0; out_clip<=0;
     sample<=0;weight<=0;product<=0;carry<=0;
   end else begin
     if(out_ready) pending<=0;
     product<=mul[X+C-1:0];carry<=1'b0;
     case(state)
      0:if(in_valid && in_ready) begin
          sample<=in_gap ? 0 : in_x[15:0];weight<=cw;
          gaps<=gaps+in_gap;clip<=clip | (in_clip && !in_gap);state<=1;
        end
      1:begin weight<=cw;state<=2;end
      2:begin ai<=next_i;state<=3;end
      3:begin
          if(last)begin
            out_i<=extend_i<<<S;out_q<=extend_q<<<S;
            out_gaps<=gaps;out_clip<=clip;pending<=1;
            ai<=0;aq<=0;idx<=0;gaps<=0;clip<=0;
          end else begin aq<=next_q;idx<=idx+1'b1;end
          state<=0;
        end
     endcase
   end
 end
endmodule
`default_nettype wire
