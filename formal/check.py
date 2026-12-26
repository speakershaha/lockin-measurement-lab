"""AI-assisted offline checks for the fixed 1024-slot core. Standard library only."""
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
DUT = HERE.parent / "src" / "exact.v"
PIN = "a72c22068c672dc055c138a0d8f6986e736911e6759e467ca5eeb8a30ffc97eb"
PROOFS = "reset control balance flags capture phase product i q frame".split()
COVERS = "start gap stall both frame flush add qadd".split()
B = 32768 * 32767
L = 1023 * B

def say(*args):
    print(*args, flush=True)
    with open("summary.txt", "a", encoding="utf8") as fp:
        print(*args, file=fp)

def setup():
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Use python -ISB formal/check.py NEW_OUTPUT_DIRECTORY")
    out = Path(sys.argv[1]).resolve()
    if HERE.parent in (out, *out.parents) or any((p/"READY").exists() for p in out.parents):
        raise SystemExit("Choose a new directory outside the source tree and sealed outputs")
    data = DUT.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != PIN:
        raise SystemExit("Wrong src/exact.v digest")
    for tool in ("yosys", "iverilog", "vvp"):
        if not shutil.which(tool):
            raise SystemExit("Missing on PATH: " + tool)
    if out.exists():
        raise SystemExit("Choose an unused output directory")
    out.mkdir()
    os.chdir(out)
    for k in ("TMP", "TEMP", "TMPDIR"):
        os.environ[k] = str(out)
    for k in ("OMP_NUM_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[k] = "1"
    os.environ.pop("IVERILOG_ICONFIG", None)
    if os.name == "nt":
        api = ctypes.windll.kernel32
        me, mask = ctypes.c_void_p(-1), ctypes.c_size_t()
        assert api.GetProcessAffinityMask(me, ctypes.byref(mask), ctypes.byref(ctypes.c_size_t()))
        assert api.SetProcessAffinityMask(me, ctypes.c_size_t(mask.value & -mask.value))
    elif hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    say("Fixed N=1024", digest, "Python", sys.version.split()[0])
    for tool in ("yosys","iverilog","vvp"):
        say(run([tool, "-V"], tool+".version").splitlines()[0])
    Path("exact.v").write_bytes(data)
    return data.decode("ascii").replace("\r\n","\n")

def run(cmd, log, timeout=20):
    with open(log, "wb") as fp:
        p = subprocess.run(cmd, stdout=fp, stderr=subprocess.STDOUT, timeout=timeout)
    text = Path(log).read_text(encoding="utf8", errors="replace")
    if p.returncode:
        raise SystemExit(f"FAILED {log}\n{text[-950:]}")
    return text

def structural(tag, src, zero_pad=0):
    # Elaborate the design without any observers. Check the RTLIL multiplication cut.
    run(["yosys", "-QT", "-p", f"read_verilog {src}; hierarchy -top lockin_core; proc; check -assert; write_json {tag}.json"],tag+".log")
    m = json.loads(Path(tag+".json").read_bytes())["modules"]["lockin_core"]
    assert int(m["parameter_default_values"]["N"],2) == 1024
    cell, = (c for c in m["cells"].values() if c["type"] == "$mul")
    params = {k:int(v,2) for k,v in cell["parameters"].items()}
    for port, net in (("A","sample"),("B","weight"),("Y","mul")):
        pad = ["0"]*zero_pad if port!="Y" else []
        assert cell["connections"][port] == m["netnames"][net]["bits"] + pad, net
    return tuple(params[k] for k in ("A_SIGNED","B_SIGNED","A_WIDTH","B_WIDTH","Y_WIDTH"))

def generate(rtl):
    coeff = [(round(32767*math.cos(math.tau*k/64)),round(-32767*math.sin(math.tau*k/64))) for k in range(64)]
    # Independently tabulated I/Q, no dependency on DUT ROM layout or phase offset.
    rom = ["function [31:0] ref_pair;", "input [5:0] k; begin case(k)"]
    for k,(i,q) in enumerate(coeff):
        rom.append(f"6'd{k}: ref_pair=32'h{i&65535:04x}{q&65535:04x};")
    rom.append("endcase end endfunction")
    props = (HERE/"properties.vh").read_text(encoding="ascii")
    assert str(B) in props and str(L) in props
    assert re.findall(r"wire p_(\w+)\s*=", props) == PROOFS
    assert re.findall(r"wire c_(\w+)\s*=", props) == COVERS
    assert rtl.count("endmodule") == 1
    # Affine in signed sample, independent choices by slot. Check every prefix.
    for axis in [0,1]:
        lo = hi = 0
        for k in range(1024):
            c = coeff[k%64][axis]
            a,b = sorted((-32768*c,32767*c))
            assert -B <= a <= 0 <= b <= B < 2**31
            assert -L <= lo <= hi <= L
            lo += a
            hi += b
            assert -2**40 <= lo <= hi < 2**40
        assert (lo,hi) == (-699375888720,699375888720)
        say("IQ"[axis], "1024 prefix intervals checked; final inclusive range", lo,hi)
    assert 1024*B < 2**40
    say("Uniform |term| <=", B, "pre-add |prefix| <=", L, "signed positive headroom",2**40-1-1024*B)
    slot = (HERE/"slot.vh").read_text(encoding="ascii")
    return tuple(rtl.replace("endmodule","\n".join(rom)+"\n"+part+"\nendmodule") for part in (props,slot,props+"\n"+slot))

def sat(name, design, fault=None):
    Path(name+".sv").write_text(design,encoding="ascii")
    jobs = [("fault",fault)] if fault else [("prove",p) for p in PROOFS]+[("cover",p) for p in COVERS]
    commands = [f"read_verilog -formal -sv {name}.sv; prep -top lockin_core; memory_map; opt; check -assert; select -assert-none t:$assume; select -clear"]
    for mode, key in jobs:
        base = "sat -seq 2 -timeout 4 "
        if mode == "cover":
            command = f"-set-at 2 c_{key} 1 -show c_{key}"
        else:
            command = f"-prove p_{key} 1 -prove-skip 1 " + ("-verify" if mode=="prove" else "-falsify")
        if mode != "prove":
            command += " -show rst,in_valid,in_ready,in_x,in_gap,in_clip,out_valid,out_ready,state,idx,ai,aq,pending,gaps,clip,weight,product,out_i,out_q"
        commands.append(base+command)
    Path(name+".ys").write_text("\n".join(commands)+"\n", encoding="ascii")
    log = run(["yosys","-QT","-s",name+".ys"], name+".log", 90)
    results = re.findall(r"SAT (?:proof|solving) finished - ([^\n]+)",log)
    expected = {"prove":"no model found: SUCCESS!", "fault":"model found: FAIL!", "cover":"model found:"}
    assert results == [expected[mode] for mode,key in jobs], (name, results)
    for (mode,key),result in zip(jobs,results):
        say(name,mode,key,result)

def multi(slot):
    Path("slot.sv").write_text(slot,encoding="ascii")
    base = "sat -seq 5 -timeout 10 "
    lines = ["read_verilog -formal -sv slot.sv; prep -top lockin_core; memory_map; opt; check -assert; select -assert-none t:$assume; select -clear",
             base+"-prove slot_result 1 -prove-skip 4 -verify"]
    for p in ["slot_regular","slot_terminal"]:
        lines.append(base+f"-set-at 5 {p} 1 -show {p},in_valid,in_ready,state,idx,term_i,term_q")
    Path("slot.ys").write_text("\n".join(lines)+"\n",encoding="ascii")
    log = run(["yosys","-QT","-s","slot.ys"],"slot.log",90)
    assert log.count("SAT proof finished - no model found: SUCCESS!")==1
    assert log.count("SAT solving finished - model found:")==2
    say("slot_result proven for one accepted uninterrupted slot (4 edges); regular and terminal SAT witnesses")
    cross = replace(slot, "out_q<=extend_q<<<S;", "out_q<=extend_i<<<S;")
    Path("cross.sv").write_text(cross,encoding="ascii")
    commands = [lines[0].replace("slot.sv","cross.sv"), lines[1].replace("-verify","-falsify")+
                " -show in_valid,in_ready,idx,state,base_slot,term_i,term_q,out_i,out_q"]
    Path("cross.ys").write_text("\n".join(commands)+"\n",encoding="ascii")
    log = run(["yosys","-QT","-s","cross.ys"],"cross.log",40)
    assert log.count("SAT proof finished - model found: FAIL!")==1
    say("cross fault slot_result: terminal Q driven by I rejected")

def vectors():
    drives = [(1,0,0,0,0,0)]
    frames = []
    for win in range(2):
        i=q=g=c=0
        for k in range(1024):
            ci=round(32767*math.cos(math.tau*(k%64)/64))
            cq=round(-32767*math.sin(math.tau*(k%64)/64))
            x=(32767 if ci>=0 else -32768) if win else (-32768 if k in (0,1,2,17,1023) else 0)
            gap=int(not win and k==1)
            clip=int(not win and k in (1,2))
            release=int(win and k==1023)
            if release:
                drives.extend([(0,1,x,gap,clip,0)]*7)
            drives.append((0,1,x,gap,clip,release))
            drives.extend([(0,0,123,1,1,0)]*3)
            if not gap:
                i+=ci*x
                q+=cq*x
                c|=clip
            g+=gap
        bus=((i%(1<<42))<<54)|((q%(1<<42))<<12)|(g<<1)|c
        frames.append(f"{bus:024x}")
    drives.extend([(1,1,123,1,1,1),(0,0,0,0,0,0)])
    Path("stim.txt").write_text(str(len(drives))+"\n"+"".join(" ".join(map(str,z))+"\n" for z in drives),encoding="ascii")
    return frames

def simulate(name,design,frames,fault_edge=None):
    Path(name+".sv").write_text(design,encoding="ascii")
    run(["iverilog","-g2012","-s","witness","-o","witness.vvp",name+".sv","witness.sv"],name+".build")
    text=run(["vvp","witness.vvp"],name+".log")
    assert re.findall(r"FRAME (\d+) (\w+)",text)==[("4096",frames[0]),("8199",frames[1])],text[-500:]
    assert re.findall(r"SEND (\d+) (\w+)",text)==[("8196",frames[0])]
    assert sorted(map(int,re.findall(r"COVER bit=(\d+)",text)))==list(range(10))
    errors=re.findall(r"ERROR edge=(\d+) checks=(\d+) slot=(\d)",text)
    assert errors==([] if fault_edge is None else [(str(j),"1011111111","1") for j in (fault_edge,fault_edge+1)]), errors[:6]
    say(name,"reset-started covers 10/10, two completed frames",*frames,"one sent, one flushed, violating transitions",len(errors))
    return re.findall(r"TRACE edge=(\d+) idx=(\d+) state=(\d+) I=(-?\d+) Q=(-?\d+)",text)

def replace(text,old,new):
    assert text.count(old)==1,old
    return text.replace(old,new)

def transient(text,k):
    sign="+" if k==17 else "-"
    inv="-" if k==17 else "+"
    amount=5 if k==17 else 1
    # Slot 17 appears in both windows, so choose only the unblocked first window.
    cond="idx==17 && !pending" if k==17 else "idx==1023 && pending && out_ready"
    src=replace(text,"state<=1;",f"state<=1; vf_latch<=({cond}); if({cond}) aq<=aq{sign}41'sd{amount};")
    src=replace(src,"1:begin weight<=cw;",f"1:begin weight<=cw; if(vf_latch) aq<=aq{inv}41'sd{amount};")
    return replace(src,"reg carry;","reg carry; reg vf_latch;")

def controls(rtl,clean,combined):
    unsigned=replace(rtl,"mul=sample*weight;","mul=$unsigned(sample)*$unsigned(weight);")
    Path("unsigned.v").write_text(unsigned,encoding="ascii")
    assert structural("unsigned","unsigned.v",zero_pad=16) == (0,0,32,32,32)
    say("unsigned multiplier rejected by RTLIL signedness check")
    tests = [
        ("reset_dirty","reset","sample<=0;weight<=0;","sample<=1;weight<=0;"),
        ("skip_slot","control","idx<=idx+1'b1;","idx<=idx+2'd2;"),
        ("lost_pending","balance","if(out_ready) pending<=0;","if(pending) pending<=0;"),
        ("clip_gap","flags","(in_clip && !in_gap)","in_clip"),
        ("use_gap","capture","in_gap ? 0 : in_x[15:0]","in_x[15:0]"),
        ("phase_off","phase","6'd16 : 6'd0","6'd15 : 6'd0"),
        ("product_lsb","product","product<=mul[X+C-1:0];","product<=mul[X+C-1:0]^1;"),
        ("wrong_i","i","ai<=next_i;","ai<=next_i+1;"),
        ("stale_q","frame","out_q<=extend_q<<<S;","out_q<=aq;"),
    ]
    for name,key,old,new in tests:
        sat(name,replace(clean,old,new),key)
    frames=vectors()
    shutil.copyfile(HERE/"witness.sv","witness.sv")
    base=simulate("replay",combined,frames)
    assert [int(row[0]) for row in base]==[69,70,8196,8197]
    for k,edge,delta in ((17,69,5),(1023,8196,-1)):
        sat("q"+str(k),transient(clean,k),"q")
        observed=simulate("replay_q"+str(k),transient(combined,k),frames,edge)
        wanted=[(*row[:-1],str(int(row[-1])+(delta if int(row[0])==edge else 0))) for row in base]
        assert observed==wanted
        say("Q impulse",k,"edge",edge,"delta",delta,"restored on next edge")

def main():
    started = time.perf_counter()
    rtl = setup()
    assert structural("elaboration","exact.v") == (1,1,16,16,32)
    say("RTLIL signed sample[16] * signed weight[16] -> mul[32], exact wiring")
    design,slot,combined = generate(rtl)
    sat("clean",design)
    multi(slot)
    controls(rtl,design,combined)
    say("PASS elapsed seconds",round(time.perf_counter()-started,3))

if __name__ == "__main__":
    main()
