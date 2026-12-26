"""Unprotected outputs for fault regression only. Never imported by display.py."""
import csv,math
from pathlib import Path
from verify import quality
modes=(13,14)

def probe(stim):
    rows=stim.splitlines(keepends=True)
    k=next(j for j in range(6144,7168) if rows[j].split()[1]==b'1')
    assert rows[16].split()==[b'-16',b'0',b'0'] and rows[k].split()==[b'0',b'1',b'0']
    rows[16]=b'0 0 0\n'
    rows[k]=b'-32768 1 1\n'
    print('probe global slots',16,k)
    return b''.join(rows)

def mutations(b):
    # MMIO faults only. Never edit the source events or regenerate a source digest here.
    def flip(at,mask):
        lines=b.copy()
        prefix,val=lines[at].rsplit(' ',1)
        lines[at]=prefix+' %08x'%(int(val,16)^mask)
        return lines
    def swap(i,j):
        def start(n):return (n//2)*11+(n%2)*5+2
        u,w=start(i),start(j)
        lines=b.copy()
        lines[u:u+3],lines[w:w+3]=b[w:w+3],b[u:u+3]
        return lines
    lines=b.copy()
    lines[13]='R 8 '+bytes.fromhex(b[13].split()[2])[::-1].hex()
    yield 'endian',lines
    yield 'swap',swap(4,5)
    yield 'swap7',swap(12,13)
    yield 'gapbit',flip(15,1<<30)
    yield 'tag',flip(12,1)
    yield 'clear_clip',flip(26,1<<31)
    yield 'short',b[:-1]
    yield 'missing_transfer',b[:12]+b[17:]
    assert swap(0,8)==b
    yield 'identical',swap(0,8)

def old_display(cases):
    # Isolated unprotected comparator for regression only. No such path in guard.release.
    old={}
    with Path('UNPROTECTED.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['case','mode','out_index','angle','quality'])
        for (name,mode),(label,blob,rc) in cases.items():
            out=[]
            for line in blob.splitlines():
                if line.startswith(b'F '):
                    n=sum(int(val,16)<<(32*j) for j,val in enumerate(line.split()[2:]))
                    out.append(quality(n))
                    w.writerow([name,mode,len(out)-1,*out[-1]])
            old[name,mode]=tuple(out)
    for mode in modes:
        clean=old['exact',mode]
        assert clean[4]==('','WITHHELD') and clean[5][1]=='UNCALIBRATED'
        assert clean[12]==(-90.,'UNTRUSTED_WEAK') and clean[13]==('','WITHHELD')
        assert math.isclose(old['endian',mode][2][0]-clean[2][0],.59847800614,abs_tol=1e-10,rel_tol=0)
        assert old['swap',mode][4:6]==clean[4:6][::-1]
        assert old['swap7',mode][12:14]==clean[12:14][::-1]
        assert old['extra',mode][3]==('','WITHHELD') and old['erase_gap',mode][3]==(0.,'UNCALIBRATED')
        assert len(old['gapbit',mode])==15
        assert old['clear_clip',mode][4]==clean[5]
        print('OLD',mode,'endian',clean[2],old['endian',mode][2],'swap4',old['swap',mode][4],
              'swap13',old['swap7',mode][13],'gap3',old['extra',mode][3],old['erase_gap',mode][3])
    return old
