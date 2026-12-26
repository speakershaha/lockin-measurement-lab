"""Offline release gate. No input vectors, gold data, source file or repair path at the receiver."""
import hashlib
import re
import struct
from pathlib import Path

COUNT=16
BLANK=(('', 'SUPPRESSED'),)*COUNT

def _start(session):
    if type(session) is not bytes or len(session)!=8:
        raise ValueError('SESSION')
    return hashlib.sha256(b'L1/guard/v2\0'+session+struct.pack('<I',COUNT))

def _feed(h,ordinal,tag,payload):
    h.update(struct.pack('<IH',ordinal,tag))
    h.update(payload)

def seal(events,session):
    """Source only. Events contain no R/W transactions. Only complete committed pairs count."""
    h=_start(session)
    buf=bytearray()
    prev=-1
    count=0
    done=False
    for line in events:
        if done:
            raise ValueError('AFTER_END')
        m=re.fullmatch(r'BYTE (\d+) (\d+) ([0-9a-f]{2}) ([01])',line)
        if m:
            cycle,pos,b,last=m.groups()
            if (int(cycle)<=prev or int(pos)!=len(buf)%12 or
                int(last)!=(int(pos)==11) or len(buf)>=24 or count>=COUNT):
                raise ValueError('HANDSHAKE')
            prev=int(cycle)
            buf.append(int(b,16))
            continue
        m=re.fullmatch(r'COMMIT (\d+) (\d+)',line)
        if m:
            cycle,total=map(int,m.groups())
            if cycle<=prev or len(buf)!=24 or total!=12*(count+2):
                raise ValueError('COMMIT')
            prev=cycle
            # Reset at capture start, no aborts, one tag per pair in the frozen fixture.
            tag=1+count//2
            for offset in (0,12):
                _feed(h,count,tag,buf[offset:offset+12])
                count+=1
            buf.clear()
            continue
        m=re.fullmatch(r'END cycles=(\d+) bytes=(\d+) commits=(\d+) stalled=(\d+)',line)
        if not m or int(m[1])<=prev or int(m[2])!=COUNT*12 or int(m[3])!=COUNT//2 or buf or count!=COUNT:
            raise ValueError('INCOMPLETE')
        done=True
    if not done:
        raise ValueError('NO_END')
    return h.digest()

def _decode(blob,mode):
    if mode not in (13,14) or type(blob) is not bytes:
        raise ValueError('RX_FORMAT')
    lines=blob.splitlines()
    if not lines or not re.fullmatch(rb'Q \d+ \d+ \d+ \d+ \d+',lines[-1]):
        raise ValueError('NO_STATS')
    drop,bad,fault,head,tail=map(int,lines[-1].split()[1:])
    if drop or bad or fault or head!=tail:
        raise ValueError('RX_FAULT')
    if len(lines)!=COUNT+1:
        raise ValueError('COUNT')
    frames=[]
    size=0
    for line in lines[:-1]:
        m=re.fullmatch(rb'F ([0-9]{1,5}) ([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8})',line)
        if not m or int(m[1])>65535:
            raise ValueError('RX_FORMAT')
        words=[int(w,16) for w in m.groups()[1:]]
        data=struct.pack('<III',*words)
        frames.append((int(m[1]),data))
        size+=14 if mode==14 or ((words[0]|(words[1]>>10))&15) else 13
    return frames,size==head

def release(blob,rc,mode,session,proof_file,phase):
    """All or none. The sole caller-visible angle path starts after the full batch matched."""
    if type(rc) is not int or rc!=0:
        return 'BRIDGE_ERROR',BLANK
    if proof_file is None:
        return 'NO_PROOF',BLANK
    try:
        proof=Path(proof_file).read_bytes()
    except (OSError,TypeError,ValueError):
        return 'NO_PROOF',BLANK
    if len(proof)!=32:
        return 'PROOF_SIZE',BLANK
    try:
        h=_start(session)
        frames,size_ok=_decode(blob,mode)
    except ValueError as e:
        return (str(e) if str(e) in {'RX_FORMAT','RX_FAULT','NO_STATS','COUNT','SESSION'}
                else 'RX_FORMAT'),BLANK
    for ordinal,(tag,payload) in enumerate(frames):
        _feed(h,ordinal,tag,payload)
    if h.digest()!=proof:
        return 'MISMATCH',BLANK
    if not size_ok:
        return 'QUEUE_SIZE',BLANK
    return 'VERIFIED',tuple(phase(int.from_bytes(payload,'little')) for tag,payload in frames)
