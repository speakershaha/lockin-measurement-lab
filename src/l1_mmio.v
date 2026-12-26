// Synchronous acquisition front end. All signals, including controls, in clk domain.
// CPU reset resetn is separate from the acquisition reset ar_n. MMIO is word-only.
// Addresses relative to a 32-byte window. wr/rd are accepted bus transfer strobes.
`default_nettype none
module l1_mmio #(parameter integer ELASTIC=0)(
 input wire clk, resetn, ar_n, enable, permit_read,
 input wire slot, seg_first, seg_last, gap, clip,
 input wire signed [15:0] sample,
 input wire wr,rd,input wire [4:0] addr,input wire [31:0] wdata,
 output reg [31:0] rdata,output wire irq,
 output reg armed, running, output reg [7:0] fault, output reg [1:0] count,
 output reg [3:0] pos, output reg [1:0] staged,
 output wire bad, rx, rxlast, output wire [7:0] octet, output wire [3:0] pending,
 output wire commit, output wire abort
);
 reg [95:0] partial,stage0,stage1,q0,q1;
 reg [11:0] slots;
 reg closed,settle,cool;
 reg [15:0] seqno,tag0,tag1;
 wire [7:0] data,ctrl,status,oe;
 wire go,replaced,overrun;
 wire command=wr && addr==4;
 wire arm=command && wdata==1;
 wire pop_req=command && wdata==2;
 wire clear=wr && addr==24;
 wire pop=pop_req && count!=0;
 wire [1:0] left=count-{1'b0,pop};
 wire [2:0] buffered;
 wire deliver,first,last,mark_gap,mark_clip,overflow;
 wire signed [15:0] code;
 generate if(ELASTIC) begin: with_queue
   handoff queue(.clk(clk),.resetn(resetn),.armed(armed),.enable(enable),.ar_n(ar_n),
      .available(armed && !closed && !cool),.cancel(abort),.slot(slot),
      .incoming({seg_first,seg_last,gap,clip,sample}),.send(deliver),
      .outgoing({first,last,mark_gap,mark_clip,code}),.overflow(overflow),.occupancy(buffered));
 end else begin: direct
   assign buffered=0;
   assign overflow=0;
   assign {deliver,first,last,mark_gap,mark_clip,code}={slot,seg_first,seg_last,gap,clip,sample};
 end endgenerate
 wire start=armed && !running && !cool && enable && ar_n && first && deliver;
 wire live=running || start;
 wire txena=resetn && enable && live;
 wire sense_n=resetn && ar_n;
 source_guard #(.WORDS(2)) tx(
  .clk(clk),.rst_n(sense_n),.ena(txena),.slot(deliver),.x(code),.gap(mark_gap),.clip(mark_clip),
  .read_ready(permit_read),.status(status),.ui_in(data),.uio_in(ctrl),.chip_ena(go),
  .replaced(replaced),.overrun(overrun),.bad_epoch(bad),.outstanding(pending));
 tt_um_l1_byte chip(.clk(clk),.rst_n(sense_n),.ena(go),.ui_in(data),.uio_in(ctrl),
  .uo_out(octet),.uio_out(status),.uio_oe(oe));
 assign rx=status[5] && ctrl[3];
 assign rxlast=status[6];
 wire last_byte=rx && pos==11;
 wire wrong_last=rx && (rxlast!=(pos==11));
 wire malformed=(running && first && deliver) || (closed && deliver) ||
                (last && deliver && slots[9:0]!=1023) ||
                ((seg_first || seg_last) && !slot) || (deliver && slots==4095);
 wire stage_full=last_byte && staged==2;
 // Sample bad even on an enable/reset boundary. No dependence on a CPU read.
 wire [4:0] reason=(live || buffered!=0) ? {stage_full,wrong_last || malformed,!ar_n,!enable,bad} : 5'b0;
 wire drained=running && closed && !deliver && pending==0 && !status[7] &&
              !status[5] && pos==0 && {2'b0,staged}=={2'b0,slots[11:10]};
 wire publish=drained && settle && !(|reason) && !overflow;
 wire no_room=publish && ({1'b0,left}+{1'b0,staged}>3'd2);
 assign commit=publish && !no_room;
 assign abort=(|reason) || no_room || overflow;
 wire illegal=overflow || (wr && !(arm || clear || pop_req)) ||
              (armed && !running && (deliver || ((seg_first || seg_last) && !slot)) && !start);
 wire [7:0] events={illegal,pop_req && count==0,no_room,reason};
 assign irq=(|fault) || count!=0;
 always @* begin
    rdata=0;
    if(rd) case(addr)
      0: rdata={16'b0,fault,2'b0,cool,armed,running,closed,count};
      8: rdata=count==0 ? 0 : q0[31:0];
      12:rdata=count==0 ? 0 : q0[63:32];
      16:rdata=count==0 ? 0 : q0[95:64];
      20:rdata={seqno,count==0 ? 16'd0 : tag0};
      default:rdata=0;
    endcase
 end
 always @(posedge clk) begin
   if(!resetn) begin
     armed<=0; fault<=0; count<=0; q0<=0;q1<=0;tag0<=0;tag1<=0;seqno<=0;
     running<=0; cool<=0; closed<=0; settle<=0; slots<=0; pos<=0; staged<=0;
     partial<=0;stage0<=0;stage1<=0;
   end else begin
     if(arm) armed<=1;
     fault<=(fault & ~(clear ? wdata[15:8] : 8'd0)) | events;
     cool<=abort || commit;
     if(pop) begin
       q0<=q1; q1<=0; count<=left; tag0<=tag1; tag1<=0;
     end
     if(commit) begin
       count<=left+staged;
       if(left==0) begin
         q0<=stage0; tag0<=seqno;
         q1<=stage1; tag1<=staged==2 ? seqno : 0;
       end else begin
         q1<=stage0; tag1<=seqno;
       end
     end
     if(abort || commit) begin
       running<=0; slots<=0; closed<=0; settle<=0;
       pos<=0; partial<=0; staged<=0; stage0<=0; stage1<=0;
     end else if(live) begin
       if(start) begin running<=1; seqno<=seqno+1'b1; end
       settle<=drained;
       if(deliver) slots<=slots+1'b1;
       if(last && deliver) closed<=1;
       if(rx) begin
         if(pos==11) begin
           if(staged==0) stage0<={octet,partial[87:0]};
           else stage1<={octet,partial[87:0]};
           pos<=0; partial<=0; staged<=staged+1'b1;
         end else begin
           partial[pos*8 +: 8]<=octet;
           pos<=pos+1'b1;
         end
       end
     end
   end
 end
endmodule
`default_nettype wire
