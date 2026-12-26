"""Post-run checks. Neither stimuli nor references feed the receiver."""
import csv, math
from pathlib import Path
from baseline import phase_fields

def integer_reference(stim):
    # Bin by phase before projecting, with just one regenerated cosine table.
    data=[tuple(map(int,line.split())) for line in stim.splitlines()]
    assert len(data)==16384
    weight=[round(math.cos(math.pi*k/32)*32767) for k in range(64)]
    for start in range(0,len(data),1024):
        bins=[0]*64
        gaps=clip=0
        for j,(x,g,c) in enumerate(data[start:start+1024]):
            assert -32768<=x<32768 and g in (0,1) and c in (0,1)
            if g:
                gaps+=1
            else:
                bins[j%64]+=x
                clip|=c
        i,q=(sum(x*weight[(k+d)%64] for k,x in enumerate(bins)) for d in [0,16])
        yield i,q,gaps,clip

def frame(words):
    a,b,c=map(lambda w:int(w,16),words)
    assert all(0<=v<2**32 for v in [a,b,c])
    return a+(b<<32)+(c<<64)

def unpack(raw):
    def signed(n):
        return (n+2**41)%2**42-2**41
    return signed(raw),signed(raw>>42),(raw>>84)&2047,raw>>95

def pack(r):
    i,q,g,c=r
    return (i%2**42)+((q%2**42)<<42)+(g<<84)+(c<<95)

def quality(raw):
    i,q,g,c=unpack(raw)
    z=None if g or c else complex(i,q)*2/(32767*1024)
    row={}
    phase_fields(row,'rx',z)
    return row['rx_phase_deg'],row['rx_phase_quality']

def check_angle(r,actual):
    i,q,g,c=r
    angle,status=actual
    if g or c:
        assert actual==('','WITHHELD')
    elif not i and not q:
        assert actual==('','UNDEFINED_ZERO')
    else:
        weak=4*(i*i+q*q)<(32767*1024)**2
        assert status==('UNTRUSTED_WEAK' if weak else 'UNCALIBRATED')
        err=abs(math.remainder(angle-math.degrees(math.atan2(q,i)),360))
        assert err<=1e-10
        return err
    return 0.

def trace(bus,stream):
    b=bytearray()
    for k,line in enumerate(stream):
        _,cycle,idx,octet,last=line.split()
        assert int(idx)==k%12 and int(last)==int(k%12==11)
        b.append(int(octet,16))
    assert len(b)==192
    records=[]
    for seg in range(8):
        block=bus[11*seg:11*seg+11]
        op,addr,bits=block[0].split()
        assert (op,addr)==('R','0') and (int(bits,16)&0xff03)==2
        for off in [1,6]:
            chunk=block[off:off+5]
            assert [t.split()[:2] for t in chunk]==[
                ['R','20'],['R','8'],['R','12'],['R','16'],['W','4']]
            assert chunk[-1]=='W 4 00000002'
            tag=int(chunk[0].split()[2],16)
            assert tag==(seg+1)*65537
            num=frame([t.split()[2] for t in chunk[1:4]])
            k=len(records)*12
            assert num.to_bytes(12,'little')==b[k:k+12]
            records.append((tag&65535,num))
    return records

def verify(captures,results,ref,stim,altref,altered):
    base=list(integer_reference(stim))
    alt=list(integer_reference(altered))
    assert [tuple(map(int,line.split())) for line in ref]==base
    assert [tuple(map(int,line.split())) for line in altref]==alt
    assert base[2][2:]==(0,0) and any(base[2][:2])
    assert base[4][:3]==base[5][:3] and [base[k][3] for k in (4,5)]==[1,0]
    assert base[6][2:]==(30,0) and base[7][2:]==(17,1)
    assert base[12]==(0,-1,0,0) and base[13]==(0,0,1024,0)
    assert base[0]==(0,0,0,0) and alt==[(0,-524272,0,0)]+base[1:]
    def records(rows):
        return [(k//2+1,pack(r)) for k,r in enumerate(rows)]
    for core,(bus,stream) in captures.items():
        assert trace(bus,stream)==records(alt if core=='probe' else base),core
    print('Both cores: 192 bytes -> MMIO 16x96 + tags = C scalar = binned integer')
    for (core,case,mode),lines in results.items():
        expected=alt if core=='probe' else base
        wanted=records(expected)
        out=[]
        for line in lines[:-1]:
            symbol,tag,*words=line.split()
            assert symbol=='F'
            out.append((int(tag),frame(words)))
        assert lines[-1].startswith('Q ')
        dropped,invalid,sticky,head,tail=map(int,lines[-1].split()[1:])
        assert dropped==sticky==0 and head==tail
        ids=list(range(16))
        damaged=list(wanted)
        if case=='gapbit':
            ids.remove(2)
            assert invalid==1
        else:
            assert invalid==0
        if case=='endian':
            tag,n=damaged[2]
            b=n.to_bytes(12,'little')
            damaged[2]=(tag,int.from_bytes(b[:4][::-1]+b[4:],'little'))
        if case=='swap':
            damaged[4],damaged[5]=damaged[5],damaged[4]
        assert out==[damaged[k] for k in ids],(core,case,mode)
        if core=='exact' and case=='clean':
            stale=[k for k,(tag,n) in enumerate(out) if (tag,n)!=records(alt)[k]]
            assert stale==[0] and quality(out[0][1])==('','UNDEFINED_ZERO')
            print('stale clean vs probe',mode,'mismatch',stale,'receiver invalid',invalid)
        if core=='probe':
            assert quality(out[0][1])==(-90.0,'UNTRUSTED_WEAK')
            print('probe',mode,'RX0',unpack(out[0][1]),quality(out[0][1]),'RX6',unpack(out[6][1]))
        changed=[k for k,p in zip(ids,out,strict=True) if p!=wanted[k]]
        assert changed=={'clean':[],'gapbit':[],'endian':[2],'swap':[4,5]}[case]
        # Number of bytes written before modulo 2*CAP. No counter wrap in these tests.
        assert head==sum(13 if mode==13 and (i|q)&15==0 else 14
                         for _,raw in out for i,q,_,_ in [unpack(raw)])
        if case=='clean':
            assert head>208
        maxerr=0
        for k,(_,raw) in zip(ids,out,strict=True):
            actual=quality(raw)
            if k not in changed:
                maxerr=max(maxerr,check_angle(expected[k],actual))
            else:
                print('  altered',k,'received',unpack(raw),actual,'original',quality(wanted[k][1]))
        print(core,case,mode,'frames',len(out),'invalid',invalid,'drop',dropped,'sticky',sticky,
              'bytes',head,'mismatch_after_reject',changed,'max_err_unaltered_deg',maxerr)
        if core=='exact' and mode==13 and case=='clean':
            with Path('phase.csv').open('w',newline='',encoding='ascii') as f:
                w=csv.writer(f)
                w.writerow('window origin tag raw96_hex I Q gaps clip angle_deg quality'.split())
                for k,(tag,raw) in enumerate(out):
                    row=(k,'synthetic' if k<12 else 'edge',tag,f'{raw:024x}',*unpack(raw),*quality(raw))
                    w.writerow(row)
                    print('RX',*row)
