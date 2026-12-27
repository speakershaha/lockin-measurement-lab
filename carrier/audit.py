"""Rev A only. Python stdlib. Reads the artifacts, never imports their generator."""
from pathlib import Path
import sys, re, csv, json, hashlib, argparse
from decimal import Decimal as D
from collections import defaultdict
from itertools import product
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
BOARD=ROOT/'board'
def need(ok,why):
    if not ok: raise ValueError(why)
def index(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,f'duplicate {k}')
        d[k]=v
    return d
def compare(a,b,why):
    for k in sorted(set(a)|set(b)):
        need(k in a and k in b and a[k]==b[k],f'{why}: {k} got {a.get(k)} expected {b.get(k)}')
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def parse(p,kind):
    stack=[[]]
    for t in re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^()\s"]+',p.read_text('utf-8-sig')):
        if t=='(':
            stack.append([])
        elif t==')':
            need(len(stack)>1,'extra close '+p.name)
            item=stack.pop()
            stack[-1].append(item)
        else:stack[-1].append(json.loads(t) if t.startswith('"') else t)
    need(len(stack)==1 and len(stack[0])==1 and stack[0][0][0]==kind,'format '+p.name)
    return stack[0][0]
def children(t,k):return [x for x in t if isinstance(x,list) and x[0]==k]
def one(t,k):
    a=children(t,k)
    need(len(a)==1,f'{t[0]} expected one {k}, got {len(a)}')
    return a[0]
def val(t,k):return one(t,k)[1]
def xy(node):return tuple(D(z) for z in node[1:3])
def at(node):
    a=one(node,'at')
    need(len(a)==3 or (len(a)==4 and D(a[3])==0),'unsupported rotation')
    need(not children(node,'mirror'),'unsupported mirror')
    return xy(a)
def link(g,a,b):
    g[a].add(b)
    g[b].add(a)
def reach(g,start):
    seen={start}
    todo=[start]
    while todo:
        for node in g.get(todo.pop(),()):
            if node not in seen:
                seen.add(node)
                todo.append(node)
    return seen
def through(p,a,b):
    x,y=p
    u,v=a
    w,z=b
    return (x-u)*(z-v)==(y-v)*(w-u) and min(u,w)<=x<=max(u,w) and min(v,z)<=y<=max(v,z)

# Independent intended populations from the locked pin contract and board assignment.
DOMAIN={
    'PICO_3V3':'A90.36 R91.1 TP90.1',
    '+3V3':'R91.2 U31.8 R31.1 TP95.1 C37.1 C38.1',
    'GND':'A90.3 A90.8 A90.13 A90.18 A90.23 A90.28 A90.33 A90.38 U31.4 R32.2 C31.2 C35.2 C36.2 C37.2 C38.2 J90.2 J91.3 J92.2 TP92.1 TP96.1',
    'AFE_MID':'R31.2 R32.1 C31.1 U31.3 TP93.1',
    'ADC_IN':'R37.2 C36.1 R92.2 TP91.1',
    'ADC0':'R92.1 A90.31',
    'AFE_DRV':'U31.6 U31.7 C34.2 R37.1',
    'AFE_IN':'J92.1 C32.1',
}
def intended(net):
    for name,want in DOMAIN.items():
        got={p for p,n in net.items() if n==name}
        need(got==set(want.split()),f'{name} unexpected membership {sorted(got^set(want.split()))}')
    for i in (35,37,39,40):need(net.get('A90.'+str(i))=='NC',f'A90.{i} must be NC')
def netlist(folder):
    tree=parse(folder/'carrier.net','export')
    comp=index((val(c,'ref'),(val(c,'value'),val(c,'footprint'),val(c,'tstamps'))) for c in children(one(tree,'components'),'comp'))
    nets=index((val(n,'code'),val(n,'name')) for n in children(one(tree,'nets'),'net'))
    pins=index((val(p,'ref')+'.'+val(p,'pin'),val(n,'name')) for n in children(one(tree,'nets'),'net') for p in children(n,'node'))
    need(len(nets)==len(set(nets.values()))==17,'netlist size')
    return comp,nets,pins

def library(node):
    return index((val(pin,'number'),(val(pin,'name'),pin[1],xy(one(pin,'at'))))
                 for part in children(node,'symbol') for pin in children(part,'pin'))

def schematic(folder):
    sch=parse(folder/'carrier.kicad_sch','kicad_sch')
    need(not any(children(sch,k) for k in ['sheet','global_label','hierarchical_label','bus','bus_entry','netclass_flag']),'unsupported scope')
    cache=index((s[1],library(s)) for s in children(one(sch,'lib_symbols'),'symbol'))
    lib=parse(folder/'L1.kicad_sym','kicad_symbol_lib')
    compare(cache,index(('L1:'+s[1],library(s)) for s in children(lib,'symbol')),'symbol cache/library')
    points={}
    roles={}
    parts={}
    for s in children(sch,'symbol'):
        props=index((p[1],p[2]) for p in children(s,'property'))
        r=props['Reference']
        if r=='#FLG01':
            need(val(s,'lib_id')=='L1:FLAG_R91' and props['Value']=='R91_FITTED' and not props['Footprint'],'flag identity')
            need(val(s,'in_bom')==val(s,'on_board')=='no' and val(s,'dnp')=='no','flag scope')
            need('#FLG01.1' not in points and cache['L1:FLAG_R91']=={'1':('pwr','power_out',(0,0))},'flag roles')
            points['#FLG01.1']=at(s)
            continue
        need(r not in parts and val(s,'lib_id')=='L1:D_'+r,'symbol '+r)
        need(val(s,'in_bom')=='yes' and val(s,'on_board')=='yes' and val(s,'dnp')=='no',r+' excluded or DNP')
        parts[r]=(props['Value'],props['Footprint'],val(s,'uuid'))
        x,y=at(s)
        pins=cache[val(s,'lib_id')]
        need(sorted(p[1] for p in children(s,'pin'))==sorted(pins),r+' pin inventory')
        for no,(label,typ,(dx,dy)) in pins.items():
            k=r+'.'+no
            points[k]=(x+dx,y-dy)
            roles[k]=(label,typ)
    names=index((xy(one(l,'at')),l[1]) for l in children(sch,'label'))
    nc={xy(one(n,'at')) for n in children(sch,'no_connect')}
    anchors=set(points.values())|set(names)|nc|{xy(one(j,'at')) for j in children(sch,'junction')}
    wires=[]
    for w in children(sch,'wire'):
        a,b=map(xy,children(one(w,'pts'),'xy'))
        anchors.update((a,b))
        wires.append((a,b))
    graph=defaultdict(set)
    for a,b in wires:
        for loc in anchors:
            if through(loc,a,b):link(graph,a,loc)
    result={}
    used=set()
    for k,loc in points.items():
        group=reach(graph,loc)
        used.update(group)
        labels={names[p] for p in group if p in names}
        if loc in nc:
            need(len(group)==1 and not labels and loc not in graph,k+' NC on wire')
            result[k]='NC'
        else:
            need(len(labels)==1 and not group&nc,k+' ambiguous or missing label '+str(sorted(labels)))
            result[k]=labels.pop()
    need(used==anchors and len(nc)==27,'orphan wires or NC count')
    need(result.pop('#FLG01.1',None)=='+3V3','R91 fitted assertion on wrong net or absent')
    need(reach(graph,points['R91.2'])==reach(graph,points['#FLG01.1']),'flag detached from R91.2')
    return parts,result,roles

def board(folder,codes):
    pcb=parse(folder/'carrier.kicad_pcb','kicad_pcb')
    nets=index((n[1],n[2]) for n in children(pcb,'net'))
    ncodes={k:v for k,v in nets.items() if v.startswith('unconnected-')}
    need(len(ncodes)==len(set(ncodes.values()))==27,'PCB named NC inventory')
    nets={k:v.removeprefix('/') for k,v in nets.items()}
    compare(nets,{'0':'',**codes,**ncodes},'PCB net IDs')
    assigned=set()
    parts={}
    pins={}
    centres={}
    for fp in children(pcb,'footprint'):
        text=index((t[1],t[2]) for t in children(fp,'fp_text') if t[1] in ('reference','value'))
        r=text['reference']
        if r in ('H1','H2','H3','H4'):
            need(all(p[2]=='np_thru_hole' and not children(p,'net') for p in children(fp,'pad')),'hole with net '+r)
            continue
        need(r not in parts and val(fp,'layer')=='F.Cu',r+' placement')
        need(not any(x in one(fp,'attr') for x in ('dnp','exclude_from_bom','board_only')),r+' not fitted')
        parts[r]=(text['value'],fp[1],val(fp,'path').removeprefix('/'))
        x,y=at(fp)
        for pad in children(fp,'pad'):
            k=r+'.'+pad[1]
            need(k not in pins,'duplicate '+k)
            dx,dy=at(pad)
            if children(pad,'net'):
                _,code,name=one(pad,'net')
                name=name.removeprefix('/')
                if code in ncodes:
                    need(ncodes[code]==name and code not in assigned and name.startswith('unconnected-('+r+'-') and name.endswith('-Pad'+pad[1]+')'),'incorrect NC '+k)
                    assigned.add(code)
                    name='NC'
                else:need(nets[code]==name,k+' PCB net code')
            else:name='NC'
            pins[k]=name
            layers=one(pad,'layers')
            need('*.Cu' in layers or 'F.Cu' in layers,k+' pad layer')
            centres[k]=(x+dx,y+dy,'*.Cu' in layers)
    need(assigned==set(ncodes),'unused NC net')
    # Explicit path witness, not a clearance test. No zone fill assumed.
    for n in ('PICO_3V3','+3V3','GND','ADC0','ADC_IN','AFE_DRV'):
        g=defaultdict(set)
        ends={}
        for k,(x,y,thru) in centres.items():
            if pins[k]!=n:continue
            ends[k]=(x,y,'F.Cu')
            g[ends[k]]
            if thru:link(g,ends[k],(x,y,'B.Cu'))
        for v in children(pcb,'via'):
            if nets[val(v,'net')]==n:
                p=at(v)
                need(one(v,'layers')[1:]==['F.Cu','B.Cu'],'via layer pair')
                link(g,(*p,'F.Cu'),(*p,'B.Cu'))
        segments=[]
        for seg in children(pcb,'segment'):
            if nets[val(seg,'net')]!=n:continue
            lay=val(seg,'layer')
            a,b=xy(one(seg,'start')),xy(one(seg,'end'))
            need(D(val(seg,'width'))>0,'zero width')
            link(g,(*a,lay),(*b,lay))
            segments.append((a,b,lay))
        for a,b,lay in segments:
            for x,y,z in list(g):
                if z==lay and through((x,y),a,b):link(g,(x,y,z),(*a,z))
        need(bool(ends),n+' empty')
        found=reach(g,next(iter(ends.values())))
        misses=sorted(k for k,q in ends.items() if q not in found)
        need(not misses and len(found)==len(g),n+' explicit path break '+str(misses))
    # Detect direct jumper bypass even when pad metadata and the netlist agree.
    # Coordinates are exact centres, not polygon widths or clearance calculations.
    for seg in children(pcb,'segment'):
        a,b=xy(one(seg,'start')),xy(one(seg,'end'))
        n=nets[val(seg,'net')]
        lay=val(seg,'layer')
        need(lay in ('F.Cu','B.Cu'),'unsupported copper layer')
        for k,(x,y,thru) in centres.items():
            if n!=pins[k] and (thru or lay=='F.Cu') and (n in DOMAIN or pins[k] in DOMAIN):
                need(not through((x,y),a,b),f'{n} trace crosses {k} centre on {pins[k]}')
    return parts,pins

def native_xml(file,net):
    root=ET.parse(file).getroot()
    need(root.tag=='export','XML root')
    pins={}
    unnamed=set()
    for group in root.findall('./nets/net'):
        name=group.attrib['name'].removeprefix('/')
        nodes=group.findall('node')
        for node in nodes:
            k=node.attrib['ref']+'.'+node.attrib['pin']
            need(k not in pins and k not in unnamed,'duplicate XML '+k)
            if net.get(k)=='NC':
                need(len(nodes)==1 and name.startswith('unconnected-'),k+' connected NC')
                unnamed.add(k)
            else:pins[k]=name
    compare(pins,{k:v for k,v in net.items() if v!='NC'},'KiCad XML')
    need(unnamed=={k for k,n in net.items() if n=='NC'},'KiCad XML NC inventory')
    return len(pins)

def audit(folder=BOARD):
    comps,codes,connected=netlist(folder)
    parts,net,roles=schematic(folder)
    footprints,pads=board(folder,codes)
    compare(parts,comps,'schematic vs netlist')
    compare(footprints,comps,'PCB vs netlist')
    compare(pads,net,'PCB vs schematic')
    compare(connected,{k:v for k,v in net.items() if v!='NC'},'netlist vs schematic')
    need(len(connected)==71,'netlist pin count')
    sheet=index((p['ref']+'.'+p['pin'],p['net']) for p in rows(folder/'connections.csv'))
    compare(sheet,net,'connections vs schematic')
    need(len(parts)==30 and len(net)==98,'Rev A inventory')
    intended(net)
    e3=index((p['ref']+'.'+p['pin'],p['net']) for p in rows(folder/'e3_v1'/'pins.csv'))
    need(len(e3)==38,'E3 inventory')
    compare({k:net[k] for k in e3},e3,'E3')
    bom=index((p['ref'],p) for p in rows(folder/'bom.csv'))
    for r,(value,foot,_) in parts.items():
        b=bom[r]
        need(b['value']==value and 'L1:'+b['land_pattern']==foot,r+' BOM mismatch')
        need(b['quantity']==('0' if r.startswith('TP') else '1'),r+' BOM population')
    for b in rows(folder/'e3_v1'/'bom.csv'):
        need(bom[b['ref']]['value']==b['value'],'E3 value '+b['ref'])
    for r,w in {'R91':'0R','R92':'0R','R37':'100','U31':'TLV9062IDR','A90':'Pico H',
                'C37':'100n','C38':'1u','R31':'10k','R32':'10k','C31':'4.7u'}.items():
        need(parts[r][0]==w,r+' locked value')
    need(bom['A90']['part_or_constraint']=='SC0917' and bom['U31']['part_or_constraint']=='TLV9062IDR','ordering code')
    power={k:v for k,v in roles.items() if v[1].startswith('power')}
    compare(power,{'A90.36':('3V3_OUT','power_out'),'A90.38':('GND','power_out'),
                   'U31.4':('V-','power_in'),'U31.8':('V+','power_in')},'power roles')
    for k,w in {'A90.31':'GP26_ADC0','A90.33':'AGND','A90.35':'ADC_VREF','A90.37':'3V3_EN',
                'A90.39':'VSYS','A90.40':'VBUS','U31.7':'OUTB'}.items():need(roles[k][0]==w,k+' function')
    for r in ('R91','R92'):
        for pin in ('1','2'):need(roles[r+'.'+pin][1]=='passive',r+' link must be passive')
    for r in ('R31','R32'):need(bom[r]['description'].startswith('0.1% '),r+' tolerance')
    drivers={net[k]:k for k,v in power.items() if v[1]=='power_out'}
    missing={k:net[k] for k,v in power.items() if v[1]=='power_in' and net[k] not in drivers}
    cases=[]
    for p,s in product((True,False),repeat=2):
        links=defaultdict(set)
        for r,on in [('R91',p),('R92',s)]:
            if on:link(links,net[r+'.1'],net[r+'.2'])
        supply=reach(links,net['A90.36'])
        need('GND' not in supply and 'ADC0' not in supply,'short')
        fed=net['U31.8'] in supply
        link(links,net['R37.1'],net['R37.2'])
        adc=net['U31.7'] in reach(links,net['A90.31'])
        need((fed,adc)==(p,s),'assembly graph')
        cases.append((int(p),int(s),fed,adc))
    return net,missing,cases
