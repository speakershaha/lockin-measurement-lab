// AI offline bench. Only slot stimulus is read. No reference frames.
`timescale 1ns/1ps
module capture;
 reg clk=0,resetn=0,ar_n=1,enable=1,permit_read=1;
 reg slot=0,seg_first=0,seg_last=0,gap=0,clip=0;
 reg signed [15:0] sample=0;
 reg wr=0,rd=0;reg [4:0] addr=0;reg [31:0] wdata=0;
 wire [31:0] rdata;wire irq,armed,running,bad,rx,rxlast,commit,abort;
 wire [7:0] fault,octet;wire [1:0] count,staged;wire [3:0] pos,pending;
 l1_mmio #(.ELASTIC(1)) dut(.*);
 integer cycle=0,nbyte=0,ncommit=0,stalls=0,f,t,seg,x,g,c;
 task automatic tick;
 begin
   permit_read=(cycle%7!=3 && cycle%7!=4);
   #2;
   if(resetn) begin
     if(^{count,irq,commit,rx,abort,bad,fault,dut.replaced}===1'bx ||
        abort || bad || fault!=0 || dut.replaced) $fatal(1,"control %0d",cycle);
     if(dut.status[5] && !permit_read) stalls=stalls+1;
     if(rx) begin
       if(^octet===1'bx || pos!==nbyte%12 || rxlast!==(nbyte%12==11))
         $fatal(1,"byte %0d",nbyte);
       $display("BYTE %0d %0d %02h %0d",cycle,pos,octet,rxlast);
       nbyte=nbyte+1;
     end
     if(commit) begin
       ncommit=ncommit+1;
       if(nbyte!=24*ncommit) $fatal(1,"partial segment");
       $display("COMMIT %0d %0d",cycle,nbyte);
     end
     if(rd) begin
       if(^rdata===1'bx) $fatal(1,"MMIO X");
       $display("R %0d %08h",addr,rdata);
     end
     if(wr && wdata==2) $display("W %0d %08h",addr,wdata);
   end
   clk=1; #2; clk=0; cycle=cycle+1;
 end
 endtask
 task automatic read_word(input [4:0] off);
 begin addr=off;rd=1;tick();rd=0;end
 endtask
 task automatic command(input [31:0] v);
 begin wr=1;addr=4;wdata=v;tick();wr=0;end
 endtask
 initial begin
   f=$fopen("slots.txt","r");
   if(!f) $fatal(1,"open");
   repeat(3) tick();
   resetn=1;command(1);
   for(seg=0;seg<8;seg=seg+1) begin
     for(t=0;t<10240;t=t+1) begin
       slot=(t%5==0);seg_first=(t==0);seg_last=(t==10235);
       if(slot) begin
         if($fscanf(f,"%d %d %d",x,g,c)!=3) $fatal(1,"stimulus");
         sample=x;gap=g;clip=c;
       end
       tick();
     end
     for(t=0;t<100 && count!=2;t=t+1) tick();
     if(count!==2 || irq!==1 || ncommit!=seg+1) $fatal(1,"publication");
     read_word(0);
     repeat(2) begin
       read_word(20);read_word(8);read_word(12);read_word(16);command(2);
     end
     if(count!==0 || irq!==0) $fatal(1,"retire");
   end
   if($fscanf(f,"%d",x)==1 || nbyte!=192 || ncommit!=8 || !stalls) $fatal(1,"end");
   $fclose(f);
   $display("END cycles=%0d bytes=%0d commits=%0d stalled=%0d",cycle,nbyte,ncommit,stalls);
   $finish;
 end
endmodule
