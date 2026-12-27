"""E3 local network.py subset. Offline R/C/V/E small-signal solver."""
import math

def val(s):
    scale={'k':1e3,'n':1e-9,'u':1e-6}
    return float(s[:-1])*scale[s[-1]] if s[-1] in scale else float(s)

def solve(matrix,rhs):
    """Complex Gaussian elimination, partial pivoting."""
    m=[list(row)+[v] for row,v in zip(matrix,rhs,strict=True)]
    n=len(rhs)
    for i in range(n):
        k=max(range(i,n),key=lambda j:abs(m[j][i]))
        m[k],m[i]=m[i],m[k]
        if abs(m[i][i])<1e-19:
            raise ValueError('singular network')
        for j in range(i+1,n):
            if m[j][i]:
                a=m[j][i]/m[i][i]
                for t in range(i+1,n+1):
                    m[j][t]-=a*m[i][t]
    x=[0j]*n
    for i in reversed(range(n)):
        x[i]=(m[i][n]-sum(m[i][j]*x[j] for j in range(i+1,n)))/m[i][i]
    return x

class Circuit:
    def __init__(self,path):
        self.rows=[]
        self.nodes={}
        for line in path.read_text('ascii').splitlines():
            if not line.strip() or line.startswith(('*','.')):
                continue
            ref,p,q,*args=line.split()
            kind=ref[0]
            if kind not in 'RCVE':
                raise ValueError(ref)
            for name in [p,q]+(args[:2] if kind=='E' else []):
                if name!='0':
                    self.nodes.setdefault(name,len(self.nodes))
            if kind in 'EV':
                self.nodes['#'+ref]=len(self.nodes)
            self.rows.append((ref,p,q,args))

    def stamp(self,f,edits=None):
        idx=self.nodes
        size=len(idx)
        m=[[0j]*size for _ in idx]
        b=[0j]*size
        edits=edits or {}
        def add(p,q,w):
            if p!='0' and q!='0':
                m[idx[p]][idx[q]]+=w
        for ref,p,q,args in self.rows:
            kind=ref[0]
            if kind in 'RC':
                v=edits.get(ref,val(args[0]))
                y=1/v if kind=='R' else 2j*math.pi*f*v
                add(p,p,y)
                add(q,q,y)
                add(p,q,-y)
                add(q,p,-y)
            else:
                vn='#'+ref
                add(p,vn,1)
                add(q,vn,-1)
                add(vn,p,1)
                add(vn,q,-1)
                if kind=='V':
                    b[idx[vn]]=edits.get(ref,float(args[1 if f==0 else 3]))
                else:
                    add(vn,args[0],-val(args[2]))
                    add(vn,args[1],val(args[2]))
        return m,b

    def run(self,f,edits=None):
        return dict(zip(self.nodes,solve(*self.stamp(f,edits)),strict=True))
