"""Tests only. Old displays are expected values for clean regression, never release inputs."""
import csv
from pathlib import Path
from guard import release

def verify_all(cases,old,session,proof,quality):
    def reject(_):
        raise AssertionError('phase called before verification')
    def negative(data,mode,token,side,expect):
        reason,rows=release(data,0,mode,token,side,reject)
        assert reason==expect and rows==(('','SUPPRESSED'),)*16,(expect,reason)
    for name,data in [('broken',bytes([proof['exact'].read_bytes()[0]^1])+proof['exact'].read_bytes()[1:]),
                      ('truncated',proof['exact'].read_bytes()[:-1])]:
        Path(name).write_bytes(data)
    with Path('guarded.csv').open('w',newline='') as out:
        w=csv.writer(out)
        w.writerow(['case','mode','status','index','angle','quality'])
        for (name,mode),(label,blob,rc) in cases.items():
            ok=name in ('exact','extra','probe','identical')
            reason,rows=release(blob,rc,mode,session[label],proof[label],quality if ok else reject)
            expect={'short':'BRIDGE_ERROR','missing_transfer':'BRIDGE_ERROR','gapbit':'RX_FAULT'}
            assert reason==('VERIFIED' if ok else expect.get(name,'MISMATCH')),(name,reason)
            assert rows==(old[name,mode] if ok else (('','SUPPRESSED'),)*16)
            assert len(rows)==16
            for j,entry in enumerate(rows):
                w.writerow([name,mode,reason,j,*entry])
            print('GATE',name,mode,reason,'shown',sum(x!='' for x,q in rows))
    for mode in [13,14]:
        _,data,_=cases['exact',mode]
        token= session['exact']
        side=proof['exact']
        lines=data.splitlines()
        def encode(lines):return b'\n'.join(lines)+b'\n'
        for j in range(16):
            negative(encode(lines[:j]+lines[j+1:]),mode,token,side,'COUNT')
            negative(encode(lines[:j]+[lines[j]]+lines[j:]),mode,token,side,'COUNT')
            for bit in range(96):
                parts=lines[j].split()
                k=2+bit//32
                parts[k]=b'%08x'%(int(parts[k],16)^(1<<(bit%32)))
                changed=lines.copy()
                changed[j]=b' '.join(parts)
                negative(encode(changed),mode,token,side,'MISMATCH')
        print('POST_QUEUE',mode,'1536/1536 one-bit, 16/16 deletions, 16/16 extra records suppressed')
        for fail,why in [(None,'NO_PROOF'),('missing.proof','NO_PROOF'),('broken','MISMATCH'),
                         ('truncated','PROOF_SIZE'),(proof['probe'],'MISMATCH')]:
            negative(data,mode,token,fail,why)
        negative(data,mode,None,side,'SESSION')
        negative(data,mode,session['probe'],side,'MISMATCH')
        negative(cases['probe',mode][1],mode,token,side,'MISMATCH')
        negative(encode(lines[:-1]),mode,token,side,'NO_STATS')
        negative(encode(lines[:-1]+[b'Q 0 0 1 0 0']),mode,token,side,'RX_FAULT')
        negative(encode(lines[:-1]+[b'Q 0 0 0 0 0']),mode,token,side,'QUEUE_SIZE')
        negative(encode([b'F 0 0']+lines[1:]),mode,token,side,'RX_FORMAT')
        print('EVIDENCE',mode,'12/12 missing, stale, corrupt, malformed and queue failures suppressed')
        # Boundaries: replay of a coherent old bundle with its old trusted identity,
        # unchanged payload swap, and analog overload never flagged upstream.
        r,again=release(data,0,mode,token,side,quality)
        assert r=='VERIFIED' and again==old['exact',mode]
        assert data==cases['identical',mode][1]
        assert again[5][1]=='UNCALIBRATED'
        print('LIMIT',mode,'same trusted batch replay and equal payload exchange indistinguishable, hidden clip5',again[5])
