// Same-clock, low-pin-count demonstration wrapper only. Not an asynchronous SPI interface.
module probe(input wire clk, rst, bit_in, shift_in, offer, take, shift_out,
             output wire can_offer, available, bit_out);
    reg [17:0] stimulus;
    reg [95:0] response;
    wire signed [41:0] i,q;
    wire [10:0] gaps;
    wire clip;
    lockin_core core(.clk(clk),.rst(rst),.in_valid(offer),.in_ready(can_offer),
        .in_x(stimulus[15:0]),.in_gap(stimulus[16]),.in_clip(stimulus[17]),
        .out_valid(available),.out_ready(take),.out_i(i),.out_q(q),.out_gaps(gaps),.out_clip(clip));
    assign bit_out=response[95];
    always @(posedge clk) begin
        if(rst) begin stimulus<=0; response<=0; end
        else begin
            if(shift_in && (!offer || can_offer)) stimulus<={stimulus[16:0],bit_in};
            if(available && take) response<={i,q,gaps,clip};
            else if(shift_out) response<={response[94:0],1'b0};
        end
    end
endmodule
