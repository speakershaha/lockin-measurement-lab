"""Simulation and scoring truth only. E3 B series, offline steady-state periodic model."""
import cmath,math,random
from functools import cache
from pathlib import Path
from mna import Circuit,val

fs=64000
N=1024
LSB=3.3/4096
A,B,Y='AFE_GAIN','AFE_DRV','ADC_IN'
net=Circuit(Path(__file__).with_name('afe_B.cir'))
parts={k:val(args[0]) for k,p,q,args in net.rows if k[0] in 'RC'}
@cache
def setup(rs,corner):
    d={'nom':0,'high':1,'low':-1}[corner]
    mult={k:1-.001*d for k in ('R31','R33','R35','R36')}
    mult.update(R32=1+.001*d,R34=1+.001*d,R37=1-.01*d,C32={-1:.7,0:1,1:1.1}[d],
                C33=1-.02*d,C34=1-.02*d,C35=1-.02*d,C36=1-.05*d)
    edits={k:parts[k]*factor for k,factor in mult.items()}
    z=dict(edits,RSRC=rs or 50)
    if rs==0:z['R33']-=50
    dc=net.run(0,dict(z,VOSA=d*.002,VOSB=d*.002))
    # Independent DC solution: AC-coupling open, divider, two finite-gain followers.
    k=1/(1+1e-5)
    va=(3.3*edits['R32']/(edits['R31']+edits['R32'])+d*.002)*k
    vb=(va+d*.002)*k
    bias=(va,vb,vb/(1+edits['R37']/1e6))
    assert max(abs(dc[node]-b) for node,b in zip((A,B,Y),bias))<1e-9
    return z,edits,bias

@cache
def stages(f,corner):
    _,e,_=setup(50,corner)
    s=2j*math.pi*f
    k=1/(1+1e-5+s/(2*math.pi*1e7))
    r,t=e['R35'],e['R36']
    b=k/(1+s*((r+t)*e['C35']+r*e['C34']*(1-k))+s*s*r*t*e['C34']*e['C35'])
    y=1/(1+e['R37']/1e6+s*e['R37']*e['C36'])
    return b,y

@cache
def response(f,rs,corner):
    z,e,bias=setup(rs,corner)
    h=net.run(f,z)
    s=2j*math.pi*f
    zi=rs+e['R33']+1/(s*e['C32'])
    zf=e['R34']/(1+s*e['R34']*e['C33'])
    a=-zf/(zi+(zi+zf)*(1e-5+s/(2*math.pi*1e7)))
    b,y=stages(f,corner)
    ha=(a,a*b,a*b*y)
    assert max(abs(h[node]-v) for node,v in zip((A,B,Y),ha))<1e-9
    return bias,ha,tuple(h[k] for k in (A,B,Y))

@cache
def roots(n):
    return [cmath.exp(-2j*math.pi*k/n) for k in range(n//2)]

def fft(seq,inverse=False):
    n=len(seq)
    assert n>0 and n&(n-1)==0
    a=list(seq)
    j=0
    for k in range(1,n):
        b=n>>1
        while j&b:
            j^=b
            b>>=1
        j^=b
        if k<j:a[k],a[j]=a[j],a[k]
    m=2
    while m<=n:
        w=roots(m)
        for start in range(0,n,m):
            for k in range(m//2):
                u=start+k
                v=u+m//2
                t=a[v]*(w[k].conjugate() if inverse else w[k])
                a[u],a[v]=a[u]+t,a[u]-t
        m*=2
    return [x/n for x in a] if inverse else a

def clip(x):return min(3.2,max(.1,x))
def propagate(x,dc,f,corner,stage):
    n=len(x)
    a=fft([clip(t)-dc for t in x])
    a[n//2]=0
    for k in range(n//2):
        a[k]*=stages(k*f,corner)[stage]
        if k:a[n-k]=a[k].conjugate()
    return [v.real for v in fft(a,True)]

def slots(out,noise=0,seed=0):
    rng=random.Random(seed)
    stream=[]
    for v in out:
        if noise:v+=rng.gauss(0,noise*LSB)
        q=max(0,min(4095,math.floor(v/LSB)))
        stream.append(((q-2048)*16,0,0))
    return stream

def wave(f,mv,deg,rs,corner,G=2048,noise=0,seed=0,block=0):
    """Closed form continuous truth for a single tone. Blocker only for the two fixed demo cases."""
    bias,h,mna=response(f,rs,corner)
    z=cmath.rect(mv/1000,math.radians(deg))
    H=[z*t for t in h]
    extra=[0j]*3
    if block:
        assert f==1000
        extra=[block/1000*t for t in response(4000,rs,corner)[1]]
    # Triangle bound certifies the clean mixed case, a violating point certifies the other.
    rooms=[min(bias[i]-.1,3.2-bias[i])-abs(H[i])-abs(extra[i]) for i in (0,1)]
    first='A' if rooms[0]<0 else 'B' if rooms[1]<0 else 'linear'
    idx=int(f*G/fs)
    assert idx*fs==f*G
    def tone(i,k):
        w=cmath.exp(2j*math.pi*k/G)
        return bias[i]+(z*mna[i]*w+extra[i]*w**4).real
    order=[(j*idx)%G for j in range(N)]
    flags=0
    if first=='linear':
        out=[tone(2,i) for i in order]
    else:
        a=[tone(0,k) for k in range(G)]
        if block:assert first=='A' and any(x!=clip(x) for x in a)
        b=[bias[1]+x for x in propagate(a,bias[0],f,corner,0)]
        y=propagate(b,bias[1],f,corner,1)
        out=[bias[2]+y[i] for i in order]
        flags=sum(a[j]!=clip(a[j]) or b[j]!=clip(b[j]) for j in order)
    return slots(out,noise,seed),first,rooms[0]*1000,flags

def twin():
    dc,h,_=response(4000,50,'nom')
    threshold=min(dc[0]-.1,3.2-dc[0])/abs(h[0])
    ang=-math.degrees(cmath.phase(h[0]))-180/16
    for s in (-1,1):
        mv=(threshold+s*1e-8)*1000
        yield mv,ang,wave(4000,mv,ang,50,'nom')
