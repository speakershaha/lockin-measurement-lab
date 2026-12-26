// Serial pin fixture, not SPI. No physical delays in this netlist test.
module tb;
 reg clk=0,rst=1,bit_in=0,shift_in=0,offer=0,take=0,shift_out=0;
 wire can_offer,available,bit_out;
 probe p(clk,rst,bit_in,shift_in,offer,take,shift_out,can_offer,available,bit_out);
 integer w,k,j;
 reg [17:0] word_in;
 reg [95:0] observed;
 task tick;
    begin #5;clk=1;#5;clk=0;#1;end
 endtask
 initial begin
   tick();rst=0;
   for(w=0;w<3;w=w+1)begin
     for(k=0;k<1024;k=k+1)begin
       word_in=0;
       if(w==0 && k==16)word_in=1;
       if(w==1)begin
         word_in[15:0]=k*7919+1;
         word_in[16]=(k%37==0);
         word_in[17]=(k==17);
       end
       if(w==2)word_in=18'h3ffff;
       shift_in=1;
       for(j=17;j>=0;j=j-1)begin bit_in=word_in[j];tick();end
       shift_in=0;offer=1;#1;
       if(can_offer!==1 || available!==0)$fatal(1,"handshake");
       tick();offer=0;
     end
     repeat(3)tick();
     repeat(5)begin if(available!==1)$fatal(1,"hold");tick();end
     take=1;tick();take=0;shift_out=1;
     for(j=95;j>=0;j=j-1)begin observed[j]=bit_out;tick();end
     shift_out=0;
     if(available!==0)$fatal(1,"not consumed");
     $display("window %0d %024x",w,observed);
   end
 end
endmodule
