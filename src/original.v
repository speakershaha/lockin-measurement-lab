`default_nettype none
module lockin_core #(parameter integer N=1024) (
    input wire clk, input wire rst,
    input wire in_valid, output wire in_ready,
    input wire signed [15:0] in_x, input wire in_gap, input wire in_clip,
    output wire out_valid, input wire out_ready,
    output reg signed [41:0] out_i, output reg signed [41:0] out_q,
    output reg [10:0] out_gaps, output reg out_clip
);
    // Supported N = 64, 128, 1024. Index is a slot number, not a sample count.
    localparam W=$clog2(N);
    reg [W-1:0] idx;
    reg [10:0] gaps;
    reg clip, pending;
    reg signed [41:0] ai, aq;
    wire last = idx == N-1;
    assign out_valid = !rst && pending;
    // Packed c, -sin. The 64-entry combinational ROM is part of this source.
    function [31:0] pair;
        input [5:0] ph;
        begin
        case (ph)
            6'd0: pair = 32'h7fff_0000;
            6'd1: pair = 32'h7f61_f374;
            6'd2: pair = 32'h7d89_e707;
            6'd3: pair = 32'h7a7c_dad8;
            6'd4: pair = 32'h7641_cf05;
            6'd5: pair = 32'h70e2_c3aa;
            6'd6: pair = 32'h6a6d_b8e4;
            6'd7: pair = 32'h62f1_aecd;
            6'd8: pair = 32'h5a82_a57e;
            6'd9: pair = 32'h5133_9d0f;
            6'd10: pair = 32'h471c_9593;
            6'd11: pair = 32'h3c56_8f1e;
            6'd12: pair = 32'h30fb_89bf;
            6'd13: pair = 32'h2528_8584;
            6'd14: pair = 32'h18f9_8277;
            6'd15: pair = 32'h0c8c_809f;
            6'd16: pair = 32'h0000_8001;
            6'd17: pair = 32'hf374_809f;
            6'd18: pair = 32'he707_8277;
            6'd19: pair = 32'hdad8_8584;
            6'd20: pair = 32'hcf05_89bf;
            6'd21: pair = 32'hc3aa_8f1e;
            6'd22: pair = 32'hb8e4_9593;
            6'd23: pair = 32'haecd_9d0f;
            6'd24: pair = 32'ha57e_a57e;
            6'd25: pair = 32'h9d0f_aecd;
            6'd26: pair = 32'h9593_b8e4;
            6'd27: pair = 32'h8f1e_c3aa;
            6'd28: pair = 32'h89bf_cf05;
            6'd29: pair = 32'h8584_dad8;
            6'd30: pair = 32'h8277_e707;
            6'd31: pair = 32'h809f_f374;
            6'd32: pair = 32'h8001_0000;
            6'd33: pair = 32'h809f_0c8c;
            6'd34: pair = 32'h8277_18f9;
            6'd35: pair = 32'h8584_2528;
            6'd36: pair = 32'h89bf_30fb;
            6'd37: pair = 32'h8f1e_3c56;
            6'd38: pair = 32'h9593_471c;
            6'd39: pair = 32'h9d0f_5133;
            6'd40: pair = 32'ha57e_5a82;
            6'd41: pair = 32'haecd_62f1;
            6'd42: pair = 32'hb8e4_6a6d;
            6'd43: pair = 32'hc3aa_70e2;
            6'd44: pair = 32'hcf05_7641;
            6'd45: pair = 32'hdad8_7a7c;
            6'd46: pair = 32'he707_7d89;
            6'd47: pair = 32'hf374_7f61;
            6'd48: pair = 32'h0000_7fff;
            6'd49: pair = 32'h0c8c_7f61;
            6'd50: pair = 32'h18f9_7d89;
            6'd51: pair = 32'h2528_7a7c;
            6'd52: pair = 32'h30fb_7641;
            6'd53: pair = 32'h3c56_70e2;
            6'd54: pair = 32'h471c_6a6d;
            6'd55: pair = 32'h5133_62f1;
            6'd56: pair = 32'h5a82_5a82;
            6'd57: pair = 32'h62f1_5133;
            6'd58: pair = 32'h6a6d_471c;
            6'd59: pair = 32'h70e2_3c56;
            6'd60: pair = 32'h7641_30fb;
            6'd61: pair = 32'h7a7c_2528;
            6'd62: pair = 32'h7d89_18f9;
            6'd63: pair = 32'h7f61_0c8c;
            default: pair = 32'd0;
        endcase
        end
    endfunction
    // 4 clocks per slot: capture, multiply I, add I/multiply Q, add Q/commit.
    wire [31:0] cs=pair(idx[5:0]);
    reg [1:0] state;
    reg signed [15:0] sample, weight;
    reg signed [31:0] product;
    wire signed [41:0] ext={{10{product[31]}},product};
    assign in_ready=!rst && state==0 && (!last || !pending || out_ready);
    always @(posedge clk) begin
        if (rst) begin
            idx<=0; ai<=0; aq<=0; gaps<=0; clip<=0; pending<=0;
            out_i<=0; out_q<=0; out_gaps<=0; out_clip<=0;
            state<=0; sample<=0; weight<=0; product<=0;
        end else begin
            if (out_ready) pending<=0;
            product<=sample*weight;
            case (state)
                0: if (in_valid && in_ready) begin
                    sample<=in_gap ? 16'sd0 : in_x;
                    weight<=cs[31:16];
                    gaps<=gaps+{10'd0,in_gap};
                    clip<=clip | (in_clip & !in_gap);
                    state<=1;
                end
                1: begin weight<=cs[15:0]; state<=2; end
                2: begin ai<=ai+ext; state<=3; end
                3: begin
                    if (last) begin
                        out_i<=ai; out_q<=aq+ext; out_gaps<=gaps; out_clip<=clip;
                        pending<=1; idx<=0; ai<=0; aq<=0; gaps<=0; clip<=0;
                    end else begin
                        aq<=aq+ext; idx<=idx+1'b1;
                    end
                    state<=0;
                end
            endcase
        end
    end
endmodule
`default_nettype wire
