// External synchronous sender for the sample byte port.  WORDS = 1 or 2.
// Eight ordered positions include the in-flight word. A zero bit means
// "replace this slot by an explicit gap". A one bit consumes one payload.
// No result framing changes. Local fault is part of the acquisition contract.
`default_nettype none
module source_guard #(parameter integer WORDS=2)(
    input wire clk, rst_n, ena,
    input wire slot, input wire signed [15:0] x, input wire gap, clip,
    input wire read_ready, input wire [7:0] status,
    output wire [7:0] ui_in, uio_in,
    output wire chip_ena,
    output wire replaced, output reg overrun, bad_epoch,
    output reg [3:0] outstanding
);
    reg [7:0] keep;
    reg [17:0] first, second;
    reg [1:0] stored;
    wire active=ena && rst_n && !bad_epoch;
    assign chip_ena=ena && !bad_epoch;
    wire hi=status[7];
    wire present=outstanding!=0;
    wire offer=active && (present || slot);
    wire [17:0] sample={clip,gap,x};
    wire [17:0] word=present ? (keep[0] ? first : {2'b01,16'd0}) : sample;
    assign ui_in=hi ? word[15:8] : word[7:0];
    assign uio_in={4'b0000,active && read_ready,word[17:16],offer};

    // A successful low byte alone cannot retire a slot.
    wire pop=active && present && hi && status[4];
    wire pop_word=pop && keep[0];
    wire [3:0] remaining=outstanding-{3'd0,pop};
    wire [1:0] left=stored-{1'b0,pop_word};
    wire arrival=active && slot;
    wire fatal_full=arrival && remaining==8;
    wire retain=arrival && !fatal_full && left<WORDS;
    assign replaced=arrival && !fatal_full && !retain;
    wire [7:0] shifted=pop ? (keep >> 1) : keep;
    wire [7:0] appended=retain ? (8'b1 << remaining) : 8'b0;
    always @(posedge clk) begin
        if (!rst_n || !ena) begin
            keep<=0; stored<=0; outstanding<=0;
            first<=0; second<=0; overrun<=0; bad_epoch<=0;
        end else if (fatal_full) begin
            // Invalidate the entire epoch including previously read and partial
            // frames. Starting next cycle keep the port disabled until joint reset.
            bad_epoch<=1;
            overrun<=1;
        end else if (!bad_epoch) begin
            if (replaced) overrun<=1;
            keep<=shifted | appended;
            outstanding<=remaining+{3'd0,arrival};
            stored<=left+{1'b0,retain};
            if (pop_word) first<=second;
            if (retain) begin
                if (left==0) first<=sample;
                else second<=sample;
            end
        end
    end
endmodule
`default_nettype wire
