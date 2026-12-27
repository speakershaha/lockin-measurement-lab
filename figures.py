"""Regenerate the inline engineering plates from published run records."""
from pathlib import Path
import csv
import json
import sys
from html import escape

ROOT = Path(__file__).resolve().parent
NAVY, TEXT, SOFT, TEAL, AMBER, BORDER = '#112b40','#17394d','#486375','#08776e','#bb491c','#ccdae0'
out = []


def line(a,b,c,d,color=BORDER,w=1):
    out.append(f'<path d="M{a} {b}L{c} {d}" stroke="{color}" stroke-width="{w}"/>')


def label(x,y,text,size=19,color=TEXT,bold=False,align='start'):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{700 if bold else 400}" text-anchor="{align}">{escape(str(text))}</text>')


def box(x,y,w,h,c,rad=0):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rad}" fill="{c}"/>')


def start(tag,title,description):
    out.clear()
    out.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 562" width="1160" height="562" role="img" aria-labelledby="title desc" font-family="Arial, sans-serif">')
    out.append(f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>')
    box(0,0,1160,562,'#f8fbfc')
    box(0,0,1160,6,TEAL)
    label(38,42,tag,17,TEAL,True)
    label(1122,42,'LOCK-IN    /    L1',17,SOFT,True,'end')
    label(36,92,title,36,NAVY,True)
    line(38,117,1122,117)


def finish(footer):
    line(38,504,1122,504)
    label(38,540,footer,18,SOFT)
    return '\n'.join(out+['</svg>',''])


def record(path):
    return json.loads((ROOT/path).read_bytes())


def alias():
    raw=(ROOT/'overload/demo.html').read_text('utf8')
    _,heavy,lo,hi=json.loads(raw.split('const samples=')[1].split(';')[0])
    with (ROOT/'figures/bridge.csv').open(encoding='ascii') as f:
        rows=list(csv.DictReader(f))
    assert lo[6]==hi[6]!=heavy[6] and len(lo[6])==16 and len(rows)==16
    assert rows[0]['slot_sha256']==rows[1]['slot_sha256']!=rows[2]['slot_sha256']
    assert all(r['I']==r['Q']=='0' and r['quality']=='UNDEFINED_ZERO' for r in rows[:3])
    start('01    /    SIMULATED INPUTS     +     RTL AND C','Three zero projections, two different ADC traces',
          'The two near-threshold windows have identical codes. A third, overloaded signal has a different waveform but the same zero projection.')
    label(38,159,'12-bit ADC code',20,NAVY,True)
    for j,(text,c) in enumerate([('Frames 0 + 1',TEAL),('Frame 2',AMBER)]):
        x=276+j*188
        line(x,151,x+26,151,c,4)
        label(x+35,158,text,18,c,True)
    for t in (1000,1500,2000,2500,3000):
        y=440-(t-1000)*0.112
        line(101,y,661,y)
        label(88,y+6,t,17,SOFT,False,'end')
    for j in (0,3,6,9,12,15):
        label(104+j*37,470,j,17,SOFT,False,'middle')
    label(377,492,'Slot within one 4 kHz cycle',17,SOFT,False,'middle')
    for trace,c in [(lo[6],TEAL),(heavy[6],AMBER)]:
        pts=[(104+j*37,round(440-(n-1000)*.112,3)) for j,n in enumerate(trace)]
        for a,b in zip(pts,pts[1:]):line(*a,*b,c,3)
        for x,y in pts:out.append(f'<circle cx="{x}" cy="{y}" r="4.5" fill="{c}" stroke="white" stroke-width="1.4"/>')
    line(699,145,699,482)
    label(733,163,'First-stage headroom',21,NAVY,True)
    for i,case in enumerate((lo,hi,heavy)):
        y=216+i*62
        label(733,y,f'Frame {i}',18,SOFT)
        n=case[4]
        label(1117,y,f'{n*1000:+.5f} µV' if i<2 else f'{n:+.2f} mV',25,TEAL if i==0 else AMBER,True,'end')
        line(733,y+18,1117,y+18)
    label(733,401,'I = Q = 0   at 1 kHz',26,NAVY,True)
    label(733,436,'No phase in any of the frames.',19,TEXT)
    label(733,466,'Only frame 2 trips the raw-sample veto.',18,TEXT)
    return finish('64 kS/s   /   16 samples repeated 64 times   /   Negative margin means model overload. All three analog states stay UNKNOWN.')


def timing():
    start('02    /    UP5K SG48     •     SEED 1     •     12 MHz','Trading logic cells for a traceable multiplier path',
          'Logic-cell usage includes a serial fixture. The timing traces cover the LUT multiplier only.')
    label(38,162,'Packed logic cells',21,NAVY,True)
    label(615,162,'LUT multiplier path   /   ns',21,NAVY,True)
    for x,title,c in [(39,'DSP',SOFT),(159,'LUT + carry',TEAL),(616,'Routing',TEAL),(776,'Other delay',AMBER)]:
        box(x,188,18,12,c)
        label(x+27,201,title,18,c,True)
    line(572,145,572,482)
    for i,(key,title) in enumerate([('exact','Shared ROM'),('original','Original ROM')]):
        a=record('pnr/soft/evidence/'+key+'.json')
        ref=record('pnr/evidence/'+key+'.json')['cells']['ICESTORM_LC']
        lc=a['resources']['ICESTORM_LC']['used']
        assert ref==a['dsp_reference'] and len(a['setup'])==55
        y=251+i*136
        label(38,y,title,20,NAVY,True)
        label(524,y,'+'+str(lc-ref)+' LC',18,TEAL,True,'end')
        for j,(n,c) in enumerate(((ref,SOFT),(lc,TEAL))):
            box(38,y+14+j*34,n*.30,22,c)
            label(48+n*.30,y+32+j*34,n,18,c,True)
        delay=sum(t[1] for t in a['setup'])
        wire=sum(t[1] for t in a['setup'] if t[0]=='routing')
        label(615,y,f'{delay:.3f} ns',21,NAVY,True)
        label(1114,y,f'{a["reported_mhz"]:.3f} MHz',18,SOFT,False,'end')
        box(615,y+14,wire*12,27,TEAL)
        box(615+wire*12,y+14,(delay-wire)*12,27,AMBER)
        label(615,y+70,f'{wire:.3f} routing    +    {delay-wire:.3f} other',18,TEXT)
    return finish('Both LUT paths run from weight[9] to product[31]. Both fail at 60 MHz. The hard DSP delay remains unmodeled.')


def carrier():
    start('03    /    BOARD CHECKS     •     KiCad 10.0.8','Why a clean ERC can miss an unpowered front end',
          'R91 is the fitted power link. ERC alone cannot tell if it was populated. Deliberately moving its second pad triggers DRC and parity errors.')
    def report(n):return record('carrier/evidence/'+n+'.json')
    faults=report('wrong-rail')
    for x,w,title,sub in [(38,240,'A90.36','Pico H   /   3V3_OUT'),(444,236,'R91    •    0 Ω','Both pins passive'),(852,270,'U31.8','TLV9062   /   V+')]:
        box(x,177,w,91,NAVY,7)
        label(x+w/2,214,title,23,'#ffffff',True,'middle')
        label(x+w/2,244,sub,17,'#c0d9df',False,'middle')
    for x,z,name in [(278,444,'PICO_3V3'),(680,852,'+3V3')]:
        line(x,222,z,222,TEAL,4)
        label((x+z)/2,207,name,18,TEAL,True,'middle')
    line(711,222,711,159,TEAL,3)
    label(764,149,'Conditional supply flag',17,TEAL,True,'middle')
    for x,title in [(38,'Design case'),(410,'Native result'),(773,'Independent check')]:label(x,324,title.upper(),16,SOFT,True)
    for i,(name,status,check) in enumerate([
        ('Default assembly','ERC and DRC clean','BOM and net roles agree'),
        ('R91 marked DNP',str(len(report('dnp-erc')['sheets'][0]['violations']))+' ERC violations','Reject missing link'),
        ('R91.2 on wrong rail',f'{len(faults["violations"])} DRC violations, {len(faults["unconnected_items"])} open',str(len(faults['schematic_parity']))+' net conflict')]):
        y=367+53*i
        line(38,y-29,1122,y-29)
        label(38,y,name,20,TEXT,True)
        label(410,y,status,19,TEXT)
        label(773,y,check,19,TEAL if not i else AMBER,True)
    return finish('With R91 absent and R92 fitted, the ADC path remains connected. No physical power or protection test was performed.')


def layout():
    sys.path.insert(0, str(ROOT/'carrier'))
    from audit import parse, children, one, val, at
    b = parse(ROOT/'carrier/board/carrier.kicad_pcb','kicad_pcb')
    edge = one(b,'gr_rect')
    assert val(edge,'layer')=='Edge.Cuts' and one(edge,'start')[1:]==['50','50'] and one(edge,'end')[1:]==['140','108']
    nets = {n[1]:n[2].lstrip('/') for n in children(b,'net')}
    def color(n):
        if n in ('+3V3','PICO_3V3'):return '#ffad77'
        if n.startswith(('AFE_','ADC')):return '#60e2c8'
        if n=='GND':return '#95a9bb'
        return '#ffe094'
    start('04    /    CARRIER     •     REV A','Copper tracks before the ground pour',
          'Two sides of the KiCad board from the component side and underside. Ground fill omitted.')
    for x,t,c in [(39,'Front     /     F.Cu',TEAL),(605,'Back     /     B.Cu     /     mirrored',TEAL)]:
        label(x,153,t,20,c,True)
    scale=5.22
    for back,layer in enumerate(['F.Cu','B.Cu']):
        left=64+566*back
        def pt(x,y):
            return round(left+((140-x) if back else (x-50))*scale,3),round(171+(y-50)*scale,3)
        def xy(t):return tuple(map(float,t[1:3]))
        def circ(x,y,r,fill):
            out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>')
        box(left,171,90*scale,58*scale,NAVY)
        if not back:
            for f in children(b,'footprint'):
                x,y=map(float,at(f))
                for r in children(f,'fp_rect'):
                    if val(r,'layer')!='F.Fab':continue
                    a,c=xy(one(r,'start'))
                    d,e=xy(one(r,'end'))
                    u,v=pt(x+a,y+c)
                    out.append(f'<rect x="{u}" y="{v}" width="{(d-a)*scale}" height="{(e-c)*scale}" fill="none" stroke="#6b8da0"/>')
        tracks=[t for t in children(b,'segment') if val(t,'layer')==layer]
        assert len(tracks)==[55,33][back]
        label(left+90*scale,153,str(len(tracks))+' segments',17,SOFT,False,'end')
        for t in tracks:
            line(*pt(*xy(one(t,'start'))),*pt(*xy(one(t,'end'))),color(nets[val(t,'net')]),float(val(t,'width'))*scale)
        for f in children(b,'footprint'):
            x,y=map(float,at(f))
            for p in children(f,'pad'):
                if back and p[2]=='smd':continue
                u,v=map(float,at(p))
                a,c=pt(x+u,y+v)
                w,h=xy(one(p,'size'))
                fill=color(nets[val(p,'net')]) if children(p,'net') else '#f8fbfc'
                if p[3]=='circle':circ(a,c,w*scale/2,fill)
                else:box(a-w*scale/2,c-h*scale/2,w*scale,h*scale,fill)
                if children(p,'drill') and p[2]!='np_thru_hole':
                    circ(a,c,float(val(p,'drill'))*scale/2,NAVY)
        for via in children(b,'via'):
            a,c=pt(*map(float,at(via)))
            circ(a,c,2.5,'white')
            circ(a,c,1.15,NAVY)
        if not back:
            for j,(n,t) in enumerate([('AFE_IN','Signal'),('+3V3','3V3'),('GND','GND'),('TX1','Other')]):
                x=left+145+j*79
                box(x,449,10,10,color(n))
                label(x+15,459,t,14,'white',True)
            label(*pt(75.4,80),'A90',16,'white',True,'middle')
    return finish('KiCad source   /   90 × 58 mm   /   7 vias   /   Surface pads on front only. Illustration for review only. Do not fabricate.')


def pathmap():
    import re
    with (ROOT/'figures/placement.csv').open() as f:
        grid={(int(r['x']),int(r['y'])):int(r['lc']) for r in csv.DictReader(f)}
    assert sum(grid.values())==1286 and all(1<=n<=8 for n in grid.values())
    data=record('pnr/soft/evidence/exact.json')['setup']
    start('05    /    NEXTPNR     •     SHARED ROM     •     LUT MULTIPLIER','Where the 38.567 ns setup path lands',
          'Logic-cell count per occupied tile and a sketch linking consecutive timing endpoints.')
    def point(x,y):return 49+x*20,472-y*20
    for x in range(1,24):
        for y in range(1,17):
            n=grid.get((x,y),0)
            a,b=point(x,y)
            box(a-9,b-9,18,18,('#ebf1f4','#d3e8e5','#b4dad3','#95cbc3','#73bcb1','#54a79d','#338d85','#16756d','#0f5958')[n],2)
    for x in [1,5,10,15,20,23]:label(point(x,1)[0],488,'X'+str(x),15,SOFT,False,'middle')
    for y in [1,4,8,12,16]:label(52,point(1,y)[1]+5,'Y'+str(y),15,SOFT,False,'end')
    def locate(bel):
        x,y,cell=map(int,re.findall(r'\d+',bel))
        assert (x,y) in grid
        return point(x,y)
    wires=[r for r in data if r[0]=='routing']
    for _,delay,a,_,b,_ in wires:
        if locate(a)!=locate(b):
            line(*locate(a),*locate(b),'#fff9df',5)
            line(*locate(a),*locate(b),AMBER,2.5)
    for bel in [wires[0][2]]+[r[4] for r in wires]:
        a,b=locate(bel)
        out.append(f'<circle cx="{a}" cy="{b}" r="4" fill="#ffbc6a" stroke="#772d15"/>')
    line(560,146,560,480)
    label(602,167,'1,286 packed logic cells',24,NAVY,True)
    label(602,202,f'{len(grid)} occupied tiles. Darker tiles hold more cells.',18,SOFT)
    label(602,245,'Launch',18,SOFT)
    label(1096,245,'weight[9]    /    '+data[0][2],20,NAVY,True,'end')
    label(602,282,'Capture',18,SOFT)
    label(1096,282,'product[31]    /    '+data[-1][4],20,NAVY,True,'end')
    label(602,336,'Cumulative delay   /   ns',18,SOFT,True)
    elapsed=0
    for kind,t,*_ in data:
        box(602+12.5*elapsed,356,12.5*t,29,AMBER if kind=='routing' else TEAL)
        elapsed+=t
    for n in [0,10,20,30]:
        line(602+n*12.5,386,602+n*12.5,395,SOFT)
        label(602+n*12.5,416,n,16,SOFT,False,'middle')
    label(1085,416,f'{elapsed:.3f}',16,SOFT,False,'end')
    label(602,464,'23.140 ns routing',19,AMBER,True)
    label(1090,464,'15.427 ns other',19,TEAL,True,'end')
    return finish('Occupied region, not the full die. Links join reported tile endpoints, not physical wires. Same-tile steps overlap.')


def chain():
    start('06    /    DATA FLOW     •     SOFTWARE EXPERIMENT','What the receiver can check',
          'Synthetic slots drive RTL. A separate handshake record is checked against host payloads.')
    for j,(title,a,b) in enumerate([('RC model','Synthetic ADC','64 kS/s'),('Lock-in RTL','1,024 slots','I, Q and flags'),('MMIO fixture','Bus trace','File bridge'),('Host C','Two encodings','Queue output')]):
        x=39+279*j
        box(x,156,245,124,NAVY,7)
        for i,(t,s) in enumerate([(title,23),(a,18),(b,18)]):
            label(x+122,193+i*28,t,s,'white' if i==0 else '#c9e0eb',i==0,'middle')
        if j<3:arrow(x+245,218,x+277,218,TEAL)
    line(440,263,440,307,TEAL,3)
    line(440,307,712,307,TEAL,3)
    arrow(712,307,712,355,TEAL)
    label(472,295,'Source handshakes',17,TEAL,True)
    arrow(999,263,999,355,TEAL)
    label(988,318,'192 B',17,TEAL,True,'end')
    box(38,354,459,115,'#f8e9de',7)
    label(57,389,'Outside the evidence boundary',20,AMBER,True)
    label(57,420,'Unflagged substitution or hidden overload',18,TEXT)
    label(57,447,'can precede a perfectly consistent record.',18,TEXT)
    box(584,355,537,114,'#dbeee9',7)
    label(852,390,'Compare 16 frames to a trusted digest',21,TEAL,True,'middle')
    label(852,423,'Mismatch suppresses all 16 frames.',19,TEXT,False,'middle')
    label(852,450,'A match still requires per-frame checks.',18,TEXT,False,'middle')
    return finish('The source proof is unsigned. The KiCad carrier and the FPGA timing fixture are separate design studies.')


def arrow(x,y,u,v,color):
    line(x,y,u,v,color,3)
    for d in (-5,5):
        line(u,v,u-8 if x!=u else u+d,v+d if x!=u else v-8,color,3)


def failure():
    with (ROOT/'figures/failure.csv').open() as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==6
    for idx,mode in enumerate(('13','14')):
        batch=rows[3*idx:3*idx+3]
        assert [r['case'] for r in batch]==['extra','erase_gap','upstream']
        assert all(r['mode']==mode for r in batch)
        assert [r['legacy'] for r in batch]==['|WITHHELD','0.0|UNCALIBRATED','0.0|UNCALIBRATED']
        assert [r['protected'] for r in batch]==['|WITHHELD','|SUPPRESSED','0.0|UNCALIBRATED']
    start('07    /    FAULT INJECTION     •     EXTRA001','Same 0° readout, different evidence',
          'The same erased flag is detectable after capture and invisible before capture.')
    for x,t in [(40,'Window 3'),(395,'Source gap'),(600,'Legacy'),(826,'Checked display')]:
        label(x,166,t,19,SOFT,True)
    for i,(s,g,l,q,n) in enumerate([
            ('Original missing slot','1','Blank','Blank','A valid gap blocks only the affected frame.'),
            ('Gap erased in transit','1','0°','Suppress batch','Receiver bytes disagree with the source record.'),
            ('Zero inserted upstream','0','0°','0°  /  undetected','The substituted sample is already in the source record.')]):
        y=182+i*101
        box(38,y,1084,91,('#e4f1ee','#e6edf4','#f8e9de')[i],5)
        for x,t in [(54,s),(450,g),(600,l),(826,q)]:
            label(x,y+35,t,22,AMBER if i and (x==600 or (i==2 and x==826)) else NAVY,True)
        label(54,y+68,n,18,SOFT)
    return finish('Rows 2 and 3 have identical bus and host bytes. I = 16,776,704 and Q = 0 in all three. No physical calibration.')



if __name__=='__main__':
    if not __debug__ or sys.argv[1:] not in ([],['--write']):sys.exit('python -ISB figures.py [--write]')
    for name,render in [('adc',alias),('timing',timing),('power',carrier),('layout',layout),
                        ('placement',pathmap),('chain',chain),('failure',failure)]:
        target=ROOT/'figures'/(name+'.svg')
        data=render()
        if sys.argv[1:]:target.write_bytes(data.encode())
        if target.read_text('utf8')!=data:raise ValueError('figure mismatch: '+name)
        print('Verified figure',name)
