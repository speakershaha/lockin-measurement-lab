// Sample input and result output. All controls synchronous to clk.
`default_nettype none
module tt_um_l1_byte #(parameter integer N=1024) (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
    wire active = ena && rst_n;
    reg [7:0] low;
    reg high_phase;
    reg [3:0] pos;
    wire ready, result_valid, clipped;
    wire signed [41:0] i_val, q_val;
    wire [10:0] gaps;
    wire byte_ready = active && (!high_phase || ready);
    wire take = byte_ready && uio_in[0];
    wire last = result_valid && pos == 4'd11;
    wire read_byte = result_valid && uio_in[3];
    wire [95:0] frame = {clipped,gaps,q_val,i_val};
    assign uio_oe = 8'hf0;
    assign uio_out = active ? {high_phase,last,result_valid,byte_ready,4'b0} : 8'h00;
    assign uo_out = result_valid ? frame[pos*8 +: 8] : 8'b0;
    always @(posedge clk) begin
        if (!active) begin
            low <= 0;
            high_phase <= 0;
            pos <= 0;
        end else begin
            if (take) begin
                if (!high_phase) low <= ui_in;
                high_phase <= !high_phase;
            end
            if (read_byte) pos <= last ? 4'd0 : pos + 1'b1;
        end
    end
    lockin_core #(.N(N)) core (
        .clk(clk), .rst(!active),
        .in_valid(active && high_phase && uio_in[0]), .in_ready(ready),
        .in_x({ui_in,low}), .in_gap(uio_in[1]), .in_clip(uio_in[2]),
        .out_valid(result_valid), .out_ready(last && uio_in[3]),
        .out_i(i_val), .out_q(q_val), .out_gaps(gaps), .out_clip(clipped)
    );
    wire _unused = &{1'b0,uio_in[7:4]};
endmodule
`default_nettype wire
