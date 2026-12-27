"""Run frozen experiment, separate same-code bound and replay checks. Read-only."""
from pathlib import Path
import sys,math,cmath,json,contextlib,io
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run,sim

def certificate():
    # Nominal 4 kHz only. Compute on the exact-touch unclipped sine, no FFT.
    dc,h,_=sim.response(4000,50,'nom')
    a=min(dc[0]-.1,3.2-dc[0])/abs(h[0])
    phi=-cmath.phase(h[0])-math.pi/16
    b_room=min(dc[1]-.1,3.2-dc[1])-abs(h[1])*a
    raw=[(dc[2]+(cmath.rect(a,phi+math.tau*j/16)*h[2]).real)/sim.LSB for j in range(16)]
    gap=min(abs(y-round(y)) for y in raw)*sim.LSB
    alpha=(math.tau*4000)**2*8200**2*10e-9*4.7e-9
    assert alpha>1
    err=abs(h[0])*1e-8*(1+math.pi**2/(3*(alpha-1)))
    assert min(b_room,gap)>err
    print('Bound for either side (uV) %.9f; nearest ADC boundary (uV) %.9f; B headroom (V) %.9f'%(err*1e6,gap*1e6,b_room))
    expected=[math.floor(v) for v in raw]*64
    for mv,deg,(slots,truth,margin,flags) in sim.twin():
        assert run.unpack(slots)==expected and flags==0
    print('Common codes certified for the stated ideal periodic model.')

def main():
    root=Path(__file__).resolve().parent
    manifest=root/'SHA256SUMS'
    if manifest.exists():
        assert run.sha(manifest.read_bytes())==(root/'READY').read_text('ascii').splitlines()[1].split()[0]
        for line in manifest.read_text('ascii').splitlines():
            digest,name=line.split('  ',1)
            assert name==Path(name).name and run.sha((root/name).read_bytes())==digest,name
        print('Package matched')
    certificate()
    demo=(root/'demo.html').read_text('utf8')
    cards=json.loads(demo.split('const samples=',1)[1].split(';',1)[0])
    assert len(cards)==4
    for mv,deg,rs,state,room,count,period,diagnostic in cards:
        slots,label,margin,flags=sim.wave(4000,mv,deg,rs,'nom',512 if rs==83 else 2048)
        assert (label,margin,flags)==(state,room,count)
        assert run.unpack(slots)==period*64 and run.ref(slots)==('WEAK',0,0)
        assert json.loads(json.dumps(run.show(slots)))==diagnostic
    print('Four demo records and zero I/Q verified')
    out=io.StringIO()
    with contextlib.redirect_stdout(out):
        run.example()
        rows=run.evaluate()
        run.score(rows)
    assert out.getvalue()==(root/'results.txt').read_text('utf8')
    assert run.sha(run.csv_bytes(rows))=='0b747c202e2aa0473f3dc96379d0b6f4d8e658c6d7d89af0f0f1d99c344f6eb5'
    print('MATCH: 1007 windows and prior 459-window fingerprint. Strong baseline not dominated; no analog safety guarantee.')
if __name__=='__main__':main()
