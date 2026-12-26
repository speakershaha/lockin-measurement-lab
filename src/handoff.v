// Optional four-entry buffer across the seal/commit/clear interval.
// Throttle the catch-up stream to the existing core's four-clock service time.
// On overflow invalidate, never slide the start of a segment.
`default_nettype none
module handoff(
 input wire clk,resetn,armed,enable,ar_n,available,cancel,slot,
 input wire [19:0] incoming,
 output wire send, output wire [19:0] outgoing, output wire overflow,
 output reg [2:0] occupancy
);
 reg [19:0] buf0,buf1,buf2,buf3;
 reg [1:0] pace;
 wire accept=armed && enable && ar_n && slot;
 assign send=enable && ar_n && available && pace==0 && (occupancy!=0 || accept);
 assign outgoing=occupancy==0 ? incoming : buf0;
 wire pop=send && occupancy!=0;
 wire push=accept && !(send && occupancy==0);
 wire [2:0] left=occupancy-{2'b0,pop};
 assign overflow=push && left==4;
 always @(posedge clk) begin
   if(!resetn || !armed || !enable || !ar_n || cancel || overflow) begin
      pace<=0; occupancy<=0;
      buf0<=0;buf1<=0;buf2<=0;buf3<=0;
   end else begin
      if(send) pace<=3;
      else if(pace!=0) pace<=pace-1'b1;
      occupancy<=left+{2'b0,push};
      if(pop) begin buf0<=buf1;buf1<=buf2;buf2<=buf3;buf3<=0;end
      if(push) case(left)
        0:buf0<=incoming;
        1:buf1<=incoming;
        2:buf2<=incoming;
        3:buf3<=incoming;
      endcase
   end
 end
endmodule
`default_nettype wire
