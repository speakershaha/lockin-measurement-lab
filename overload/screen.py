"""Optional host-side veto for a single-tone experiment. Only raw L1 slots enter.
No path here asserts analog linearity or overrides the ordinary L1 reading policy.
"""
N=1024
LAGS=(2,5,11)

def unpack(slots):
    if len(slots)!=N: raise ValueError('expected 1024 slots')
    raw=[]
    for x,g,c in slots:
        if any(type(a) is not int for a in (x,g,c)) or not -32768<=x<=32767 or g not in (0,1) or c not in (0,1):
            raise ValueError('invalid slot')
        if g or c:
            return None
        if x%16: raise ValueError('invalid 12-bit packing')
        raw.append(2048+x//16)
    return raw

def inconsistent(x,h):
    """Exact comparison against 4 code^2. Python integer intermediates are unbounded."""
    n=len(x)-2*h
    sx=sy=xx=xy=yy=0
    for i in range(h,len(x)-h):
        a=x[i]
        b=x[i-h]+x[i+h]
        sx+=a
        sy+=b
        xx+=a*a
        xy+=a*b
        yy+=b*b
    X=n*xx-sx*sx
    Y=n*yy-sy*sy
    C=n*xy-sx*sy
    if X==0: return Y>4*n*n
    # Minimum of Y-2*s*C+s^2*X on [-2,2] with free intercept.
    if abs(C)>2*X: return Y-4*abs(C)+4*X>4*n*n
    return (Y-4*n*n)*X>C*C

def inspect_window(slots):
    """Return veto reasons. Empty tuple = no veto from this check, NOT proof of safety."""
    try:
        x=unpack(slots)
    except (TypeError,ValueError):
        return ('INVALID',)
    if x is None: return ('GAP_OR_FLAG',)
    reasons=[]
    if min(x)<187 or max(x)>3908: reasons.append('ADC_HEADROOM')
    if any(inconsistent(x,h) for h in LAGS): reasons.append('NOT_SINGLE_TONE')
    return tuple(reasons)

def show(slots):
    return {'veto_reasons':inspect_window(slots),'analog_state':'UNKNOWN'}

if __name__=='__main__':
    import sys,json
    if len(sys.argv)!=2:sys.exit('python -ISB screen.py one-window.txt')
    with open(sys.argv[1],encoding='ascii') as f:lines=f.read().splitlines()
    try:slots=[tuple(map(int,row.split())) for row in lines]
    except ValueError:slots=[]
    result=show(slots)
    print(json.dumps(result))
    sys.exit(2 if result['veto_reasons'] else 0)
