"""Independent, deliberately narrow reader for this board's KiCad X2 + Excellon output."""
from pathlib import Path
import sys
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import re,json
from collections import Counter
from audit import need,parse,children,one,val,at,BOARD,D,rows,compare,index,xy as coord
def layout(tree):
    # KiCad 10 serializes named nets, older files have a numeric lookup.
    names=index((n[1],n[-1]) for n in children(tree,'net'))
    def net(item):
        field=one(item,'net')
        if len(field)==3:need(names[field[1]]==field[2],'pad net lookup')
        return names.get(field[1],field[1])
    pads={}
    for fp in children(tree,'footprint'):
        need(val(fp,'layer')=='F.Cu','unexpected back footprint')
        a,b=at(fp)
        ref=[x[2] for x in children(fp,'property')+children(fp,'fp_text') if x[1].lower()=='reference']
        need(len(ref)==1,'footprint reference')
        for pad in children(fp,'pad'):
            k=ref[0]+'.'+pad[1]
            u,v=at(pad)
            dia=D(val(pad,'drill')) if children(pad,'drill') else D(0)
            need(k not in pads,'duplicate '+k)
            pads[k]=(a+u,b+v,*coord(one(pad,'size')),dia,net(pad) if children(pad,'net') else '',pad[2],pad[3])
    traces=Counter((tuple(sorted([coord(one(t,'start')),coord(one(t,'end'))])),
                    val(t,'layer'),D(val(t,'width')),net(t)) for t in children(tree,'segment'))
    vias=Counter((*at(v),D(val(v,'drill')),D(val(v,'size')),net(v)) for v in children(tree,'via'))
    return pads,traces,vias

def compare_layout(tree):
    got,traces,vias=layout(tree)
    src,segments,holes=layout(parse(BOARD/'carrier.kicad_pcb','kicad_pcb'))
    compare(got,src,'pad geometry or net changed')
    need(segments==traces and traces,'segment or net changed')
    need(holes==vias and sum(vias.values())==7,'via or net changed')
    for r in rows(BOARD/'connections.csv'):
        k=r['ref']+'.'+r['pin']
        need(got[k][:5]==(50+D(r['x_mm']),50+D(r['y_mm']),D(r['width']),D(r['height']),D(r['hole'])),k+' pad vs contract')
    need(len(got)==102,'pad inventory including four NPTHs')
    print('Layout match: 102 pads,',sum(traces.values()),'traces, 7 vias')

def design(pcb):
    tree=parse(pcb,'kicad_pcb')
    compare_layout(tree)
    zone=one(tree,'zone')
    need(val(zone,'layer')=='B.Cu' and (['net_name','/GND'] in zone or ['net_name','GND'] in zone or
         val(zone,'net') in ('GND','/GND')),'back GND zone')
    polys=children(zone,'filled_polygon')
    need(polys and all(val(p,'layer')=='B.Cu' for p in polys),'missing B.Cu fill')
    def area(poly):
        q=[(D(p[1]),D(p[2])) for p in children(one(poly,'pts'),'xy')]
        return abs(sum(x*v-y*u for (x,y),(u,v) in zip(q,q[1:]+q[:1])))/2
    covered=sum(map(area,polys))
    need(0<covered<90*58,'invalid fill area')
    print('B.Cu GND filled contours',len(polys),'polygon area (mm²)',round(covered,3))
    plated=set()
    smd=set()
    for row in rows(BOARD/'connections.csv'):
        x,y=D(row['x_mm'])+50,-D(row['y_mm'])-50
        dia=D(row['hole'])
        if dia:plated.add((x,y,dia))
        else:smd.add((x,y))
    vias=set()
    for v in children(tree,'via'):
        x,y=at(v)
        vias.add((x,-y,D(val(v,'drill'))))
    need(len(plated)==54 and len(vias)==7 and len(smd)==44,'physical counts')
    npth={(D(x),D(-y),D('3.2')) for x in [54,136] for y in [54,104]}
    xy=lambda holes:{(x,y) for x,y,d in holes}
    front=xy(plated)|smd
    back=xy(plated)
    masks=xy(npth)
    return {'PTH':plated|vias,'NPTH':npth}, {
        'Copper,L1,Top':front|xy(vias),'Copper,L2,Bot':back|xy(vias),
        'Soldermask,Top':front|masks,'Soldermask,Bot':back|masks,
        'Paste,Top':smd}
def drills(p):
    data=p.read_text('utf-8-sig')
    need(data.startswith('M48') and data.rstrip().endswith('M30') and 'METRIC' in data and 'INCH' not in data,'drill format')
    diam={}
    hit=[]
    cur=None
    for s in data.splitlines():
        m=re.fullmatch(r'T(\d+)C(\d+\.\d+)',s)
        if m:
            need(m[1] not in diam,'duplicate tool')
            diam[m[1]]=D(m[2])
        elif re.fullmatch(r'T\d+',s):cur=s[1:]
        elif s.startswith(('X','Y')):
            m=re.fullmatch(r'X([+-]?\d+\.\d*)Y([+-]?\d+\.\d*)',s)
            need(m and cur in diam,'unsupported drill row '+s)
            hit.append((D(m[1]),D(m[2]),diam[cur]))
        else:need(s.startswith((';','M48','M30','METRIC','G90','G05','%','FMAT,2')) or not s,'unsupported drill line '+s)
    need(len(set(hit))==len(hit),'duplicate hole')
    return set(hit)
def gerber(p):
    txt=p.read_text('utf-8-sig')
    tags=re.findall(r'%TF\.FileFunction,([^*]+)\*%',txt)
    need(len(tags)==1 and txt.rstrip().endswith('M02*') and '%MOMM*%' in txt,'X2 envelope '+p.name)
    full=tags[0].split(',')
    key=','.join(full[:{'Copper':3,'Profile':1}.get(full[0],2)])
    m=re.search(r'%FSLAX4(\d)Y4\1\*%',txt)
    need(m,'absolute metric coordinate format')
    scale=D(10)**int(m[1])
    pts=[]
    lines=[]
    last=None
    for s in txt.splitlines():
        match=re.fullmatch(r'X(-?\d+)Y(-?\d+)D0([123])\*',s)
        if not match:
            need(not s.startswith(('X','Y')),'unsupported Gerber coordinate '+s)
            continue
        q=(D(match[1])/scale,D(match[2])/scale)
        if match[3]=='3':pts.append(q)
        if match[3]=='1':lines.append((last,q))
        last=q
    need(pts or lines,'empty layer '+key)
    if key=='Profile':
        need(tags==['Profile,NP'] and '%LPD*%' in txt and '%LPC*%' not in txt,'non-plated dark outline expected')
        corners=[(50,-50),(140,-50),(140,-108),(50,-108)]
        need(len(lines)==4 and {frozenset(t) for t in lines}=={frozenset(t) for t in zip(corners,corners[1:]+corners[:1])},'outline')
    if key=='Copper,L2,Bot':
        need(txt.count('G36*')==txt.count('G37*')>0,'no back region')
    return key,pts
def copper(path,layer,tree):
    # Narrow X2 dialect emitted by KiCad for this board. Coordinates are
    # absolute 4.6 mm. Compare unordered tracks and exact zone edges.
    text=path.read_text('utf-8-sig')
    need('%FSLAX46Y46*%' in text and '%LPC*%' not in text,'copper format or polarity')
    pads,tracks,vias=layout(tree)
    projections=Counter()
    for x,y,w,h,dia,net,kind,shape in pads.values():
        if kind=='np_thru_hole' or (kind=='smd' and layer=='B.Cu'):continue
        projections[((x,y),net,{'rect':'R','circle':'C'}[shape],w,h)]+=1
    for (x,y,dia,size,net),n in vias.items():
        projections[((x,y),net,'C',size,size)]+=n
    routes=Counter({t:n for t,n in tracks.items() if t[1]==layer})
    contours=Counter()
    if layer=='B.Cu':
        for poly in children(one(tree,'zone'),'filled_polygon'):
            points=list(map(coord,children(one(poly,'pts'),'xy')))
            for a,b in zip(points,points[1:]+points[:1]):
                if a!=b:contours[(a,b)]+=1
    heads={}
    observed=Counter()
    traces=Counter()
    edges=Counter()
    region=False
    aperture=net=prev=None
    for line in text.splitlines():
        d=re.fullmatch(r'%ADD(\d+)([CR]),([\d.]+)(?:X([\d.]+))?\*%',line)
        if d:
            need(d[1] not in heads,'duplicate aperture')
            heads[d[1]]=(d[2],D(d[3]),D(d[4] or d[3]))
        elif line.startswith('%TO.N,'):net=line[6:-2]
        elif line=='%TD*%':net=None
        elif re.fullmatch(r'D\d+\*',line):aperture=heads[line[1:-1]]
        elif line=='G36*':
            need(net=='/GND' and not region and layer=='B.Cu','unexpected fill region')
            region=True
            prev=None
        elif line=='G37*':
            need(region,'unexpected region end')
            region=False
            prev=None
        elif line.startswith('X'):
            m=re.fullmatch(r'X(-?\d+)Y(-?\d+)D0([123])\*',line)
            need(m and net,'missing X2 net or coordinate')
            q=(D(m[1])/1000000,-D(m[2])/1000000)
            if m[3]=='3':
                need(not region and aperture,'unexpected copper flash')
                observed[(q,net,*aperture)]+=1
            elif m[3]=='1':
                need(prev is not None,'draw with no origin')
                if region:edges[(prev,q)]+=1
                else:
                    need(aperture[0]=='C','track aperture shape')
                    traces[(tuple(sorted([prev,q])),layer,aperture[1],net)]+=1
            prev=q
        else:
            need(line.startswith(('G04','G01*','%TF.','%TO.P,','%TA.','%TD.','%MO','%FS','%LPD','M02*')),'unsupported copper operation '+line)
    need(not region and edges==contours,layer+' filled contour mismatch')
    need(observed==projections,layer+' flash net/size mismatch')
    need(traces==routes,layer+' trace geometry/net mismatch')
    print(layer,'X2 traces',sum(traces.values()),'fill edges',sum(edges.values()))

def job(dest,functions):
    data=json.loads((dest/'carrier-job.gbrjob').read_text('utf-8-sig'),object_pairs_hook=index)
    info=data['GeneralSpecs']
    need(info['LayerNumber']==2 and info['BoardThickness']==1.6,'job stack')
    attrs=index((a['Path'],(a['FileFunction'],a['FilePolarity'])) for a in data['FilesAttributes'])
    compare(attrs,functions,'job / X2 function and polarity')
    print('Job layer roles and stack match. Six X2 polarities and dark NP profile confirmed. Profile centreline 90 x 58 mm')

def check(pcb,dest):
    holes,flashes=design(pcb)
    names=set()
    for p in sorted(dest.glob('*.drl')):
        k=p.stem.split('-')[-1]
        need(k not in names and k in holes,'drill file identity')
        names.add(k)
        plate='NonPlated,1,2,NPTH' if k=='NPTH' else 'Plated,1,2,PTH'
        need(re.findall(r'^; #@! TF.FileFunction,(.*)$',p.read_text('utf-8-sig'),re.M)==[plate],k+' plating mismatch')
        got=drills(p)
        need(got==holes[k],k+' position/diameter mismatch '+str(sorted(got^holes[k])[:4]))
        print(k,len(got),'XY and diameters confirmed')
    need(names==set(holes),'missing drill file')
    names=set()
    functions={}
    tree=parse(pcb,'kicad_pcb')
    for p in sorted(dest.glob('*.gbr')):
        k,got=gerber(p)
        need(k not in names,'duplicate X2 function '+k)
        names.add(k)
        if k.startswith('Copper,'):copper(p,'F.Cu' if k.endswith('Top') else 'B.Cu',tree)
        pol='Negative' if k.startswith('Soldermask,') else 'Positive'
        need(re.findall(r'%TF\.FilePolarity,([^*]+)\*%',p.read_text('utf-8-sig'))==([] if k=='Profile' else [pol]),'X2 polarity '+k)
        functions[p.name]=(k.replace('Soldermask','SolderMask').replace('Paste,','SolderPaste,'),pol)
        if k in flashes:
            need(Counter(got)==Counter(flashes[k]),k+' flash mismatch '+str(sorted(set(got)^flashes[k])[:5]))
        print(k,'flashes',len(got))
    need(names==set(flashes)|{'Legend,Top','Profile'},'layer set')
    job(dest,functions)
if __name__=='__main__':check(Path(sys.argv[1]),Path(sys.argv[2]))
