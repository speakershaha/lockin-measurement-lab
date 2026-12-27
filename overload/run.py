"""Offline E3 flagship experiment. No hardware, third-party package, file writes or network."""
from pathlib import Path
import os,sys,ctypes,hashlib,csv,math,json,io,itertools
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
if not __debug__:raise SystemExit('Enable assertions')
if os.name=='nt':
    k=ctypes.windll.kernel32
    p=ctypes.c_void_p(-1)
    mask,host=ctypes.c_size_t(),ctypes.c_size_t()
    assert k.GetProcessAffinityMask(p,ctypes.byref(mask),ctypes.byref(host))
    assert k.SetProcessAffinityMask(p,ctypes.c_size_t(mask.value&-mask.value))
elif hasattr(os,'sched_getaffinity'):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((BASE/'LOCK.md').read_bytes())=='963cc732b8beb18f627c065b6bd0cd774a261c694b209b44b6afa25af740d486'
assert sha((BASE/'afe_B.cir').read_bytes())=='306a7bf5c08f08b8d543fb8e061ff9dc6a1a01c61556f8ce38063efaa88d9d5e'
from screen import N,unpack,inspect_window,show
import sim
def wire(w):return ''.join(f'{x} {g} {c}\n' for x,g,c in w).encode('ascii')
C=[round(32767*math.cos(math.tau*k/64)) for k in range(N)]
S=[round(-32767*math.sin(math.tau*k/64)) for k in range(N)]
def ref(w):
    # Existing E1 1 kHz fit, specialized to complete unflagged windows.
    v=[r[0] for r in w]
    i=sum(x*c for x,c in zip(v,C))
    q=sum(x*s for x,s in zip(v,S))
    a=i/sum(c*c for c in C)
    b=q/sum(s*s for s in S)
    amp=32767*math.hypot(a,b)
    if amp<1:return 'WEAK',i,q
    rss=sum(x*x for x in v)-sum(v)**2/N-i*a-q*b
    return ('RESIDUAL' if math.sqrt(max(0.,rss)/N)/amp>.10 else 'FIT'),i,q
def bin_test(x):
    # Best real sinusoid on the coherent 1..N/2 bins, with separate DC.
    spectrum=sim.fft(x)
    energy=[2*abs(z)**2 for z in spectrum[1:N//2]]+[abs(spectrum[N//2])**2]
    return math.fsum(energy)-max(energy)>.25*N*N
def assess(w):
    # No access to source, labels, truth margin, instance ID or test configuration.
    x=unpack(w)
    assert x is not None
    reasons=inspect_window(w)
    status,i,q=ref(w)
    low,high=min(x),max(x)
    m=low<187 or high>3908
    assert m==('ADC_HEADROOM' in reasons)
    return dict(lo=low,hi=high,I=i,Q=q,fit=status,flags=0,rails=int(low==0 or high==4095),
                margin=int(m),nonfit=int(status!='FIT'),wave=int('NOT_SINGLE_TONE' in reasons),
                grid=int(m or bin_test(x)),stack=int(bool(reasons)))
def example():
    waveforms=[]
    for mv,angle,(w,first,room,flags) in sim.twin():
        waveforms.append(w)
        print('4k pair: %.12f mVpk %.9f deg, %s, A margin %.9f mV, sampled flags %d'%(mv,angle,first,room,flags))
        print('    ',sha(wire(w)),show(w))
        assert flags==0 and first==('linear' if len(waveforms)==1 else 'A')
    assert wire(waveforms[0])==wire(waveforms[1])
    assert not inspect_window(waveforms[0])
    print('byte-identical L1; one 16-sample period x64:',[x//16+2048 for x,g,c in waveforms[0][:16]])
    w,first,room,flags=sim.wave(4000,280,18.4,83,'nom',512)
    print('4k 280 mVpk 83 ohm nominal',first,round(room,6),'mV',flags,'internal sampled',assess(w),show(w))
    assert first=='A' and flags==384 and (min(unpack(w)),max(unpack(w)))==(1025,3070)
    for code in (0,186,187,2048,3908,3909,4095):
        assert bool(inspect_window([((code-2048)*16,0,0)]*N))==(not 187<=code<=3908)
    for slot in ((0,1,0),(0,0,1),(1,0,0),(32768,0,0),(0,2,0)):
        assert inspect_window([(0,0,0)]*(N-1)+[slot])
    assert inspect_window([]) and inspect_window([(0,0,0)]*(N+1))
    print('length/rail/gap/flag/encoding regressions OK')
def corpus():
    for name,freqs,amps in [('H1',[1000],[7,97,149,154,157,159,161,166,178,205,226]),
                            ('H2',[4000],[40,150,205,218,240,280]),
                            ('H3',[3375,3906.25,4312.5,5187.5],[33,93,173,201,223,265]),
                            ('H4',[1000],[33,93,153,167,191])]:
        prev=name in ('H1','H2')
        phase=[-71.3,18.4,83.9] if prev else [-42.6,11.7,105.2]
        ohms=[0,83,1000] if prev else [50,470]
        for f,mv,deg,rs,corner in itertools.product(freqs,amps,phase,ohms,['nom','high','low']):
            yield name,f,mv,deg,rs,corner,512 if prev else 2048,0,0,0
    for block in [30,240]:
        yield 'mix',1000,50,0,50,'nom',2048,0,0,block
    for noise in [.35,1.5]:
        for seed in range(12):yield 'noise'+str(noise),1000,93,0,50,'nom',2048,noise,seed,0
def evaluate():
    rows=[]
    history=[]
    for name,f,mv,deg,rs,corner,G,noise,seed,block in corpus():
        if len(history)==459:
            h=sha(''.join(history).encode('ascii'))
            print('old 459 L1 digests / truth / status hash:',h)
            assert h=='9ae17415a93ee0c79d07a05e629f87cdc7305aab1176734342b93f5ae4f1b0d0'
            history.append('verified')
        w,first,room,flags=sim.wave(f,mv,deg,rs,corner,G,noise,seed,block)
        result=assess(w)
        if name in ('H1','H2'):history.append(sha(wire(w))+first+result['fit']+'\n')
        rows.append(dict(group=name,Hz=f,mVpk=mv,deg=deg,ohm=rs,corner=corner,
                         noise=noise,seed=seed,block=block,truth=first,margin_A_mV=round(room,9),
                         internal_sample_count=flags,**result))
    return rows
def score(rows):
    methods=['flags','rails','margin','nonfit','wave','grid','stack']
    print('counts as missed/false_reject. denominators are over/linear windows, respectively')
    print('group over/linear',' '.join(methods))
    def table(key,items):
        pos=[r for r in items if r['truth']!='linear']
        neg=[r for r in items if r['truth']=='linear']
        counts={m:(sum(1-r[m] for r in pos),sum(r[m] for r in neg)) for m in methods}
        print(key,str(len(pos))+'/'+str(len(neg)),*(str(a)+'/'+str(b) for a,b in counts.values()))
        return counts
    main={}
    for name in ('H1','H2','H3','H4','mix','noise0.35','noise1.5'):
        sub=[r for r in rows if r['group']==name]
        main[name]=table(name,sub)
        if name in ('H1','H4'):
            main[name+'safe']=table(name+'<=100',[r for r in sub if r['mVpk']<=100])
        if name=='H3':
            for f in sorted(set(r['Hz'] for r in sub)):table(str(f),[r for r in sub if r['Hz']==f])
    off=[r for r in rows if r['group'] in ('H2','H3')]
    v=table('H2+H3',off)
    assert main['H2']['margin']==(75,0) and main['H1']['margin']==(0,48)
    primary=all(main[g]['stack'][0]<main[g]['rails'][0] and main[g+'safe']['stack'][1]==0 for g in ('H1','H4'))
    primary &= all(main[g]['stack'][0]<main[g]['margin'][0] and main[g]['stack'][1]==0 for g in ('H2','H3'))
    strong=all(x<=y for x,y in zip(v['stack'],v['grid'])) and v['stack']!=v['grid']
    print('locked checks',primary,'dominates coherent-grid veto',strong,'guaranteed overload detection False')
    for name in ('H2','H3','mix'):
        misses=[r for r in rows if r['group']==name and r['truth']!='linear' and not r['stack']]
        if misses:print('deepest miss',max(misses,key=lambda r:-r['margin_A_mV']))
    for r in rows:
        if r['group']=='mix':print('mixed',r)
    print('result digest',sha(csv_bytes(rows)),len(rows))
def csv_bytes(rows):
    f=io.StringIO()
    writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode('ascii')
if __name__=='__main__':
    if sys.argv[1:]==['--demo']:example()
    elif sys.argv[1:]==['--wire']:
        sys.stdout.buffer.write(wire(next(sim.twin())[2][0]))
    elif sys.argv[1:]==['--rows']:
        from contextlib import redirect_stdout
        with redirect_stdout(sys.stderr):r=evaluate()
        sys.stdout.buffer.write(csv_bytes(r))
    elif len(sys.argv)==1:
        example()
        score(evaluate())
    else:sys.exit('usage: python -ISB run.py [--demo|--wire|--rows]')
