"""Inspect nextpnr reports. The reported clock paths do not cover the combinational DSP."""
import sys,json,math,re,collections
from pathlib import Path
HERE=Path(__file__).resolve().parent
if __name__=='__main__':sys.path.insert(0,str(HERE))
from build import SRC,RES,GATE,truth,ARGS,sha,verified_source

CLK='clk$SB_IO_IN_$glb_clk'
EXPECTED={'arch.name':'ice40','arch.type':'up5k','arch.package':'sg48','placer':'heap','router':'router1'}
PINS={'clk','rst','offer','take','bit_in','shift_in','shift_out','available','bit_out','can_offer'}

def extract(d):
    """Read raw files only in the local build directory. Return a path-free subset."""
    top=json.loads((d/'routed.json').read_bytes())['modules']['top']
    r=json.loads((d/'report.json').read_bytes())
    m=json.loads((d/'preserve.json').read_bytes())
    cfg=top['settings']
    assert all(int(cfg[k],2)==1 for k in ['place','route'])
    assert float(cfg['target_freq'])==12e6
    c=top['cells']
    assert len(set(v['attributes']['NEXTPNR_BEL'] for v in c.values()))==len(c)
    pins={k.removesuffix('$sb_io'):v['attributes']['NEXTPNR_BEL'] for k,v in c.items() if v['type']=='SB_IO'}
    ff={k:v['connections'] for k,v in c.items() if v['parameters'].get('DFF_ENABLE')=='1'}
    nets=top['netnames']
    assert len(nets[CLK]['bits'])==1 and all(v['CLK']==nets[CLK]['bits'] for v in ff.values())
    (dn,dsp),=[(k,v) for k,v in c.items() if v['type']=='ICESTORM_DSP']
    dp=dsp['connections']
    ins={dp[t+'_'+str(i)][0] for t in 'AB' for i in range(16)}
    outs={dp['O_'+str(i)][0] for i in range(32)}
    assert len(ins)==len(outs)==32 and len(ins|outs)==64
    assert ins<={v['O'][0] for k,v in ff.items() if k.startswith('core.') and v['O']}
    sinks=[set(x for t in ('I0','I1','I2','I3') for x in v[t])&outs
           for k,v in ff.items() if k.startswith('core.')]
    assert set().union(*sinks)==outs and sum(bool(x) for x in sinks)==32
    actual={v['bits'][0] for v in nets.values() if v['attributes'].get('ROUTING')}
    assert ins|outs<=actual
    detail=r.pop('detailed_net_timings')
    for path in r['critical_paths']:
        for arc in path['path']:
            arc.pop('sources',None)
            for k in ['from','to']:
                pin=arc[k]
                x,y=pin['loc']
                assert c[pin['cell']]['attributes']['NEXTPNR_BEL'].startswith(f'X{x}/Y{y}/')
    log=(d/'route.log').read_text()
    assert 'Routing complete.' in log and 'Program finished normally.' in log
    assert 'ERROR:' not in log and 'Warning:' not in log
    assert pins==dict(re.findall(r"Info: constrained '(\w+)' to bel '([^']+)'",log))
    pack={kind:int(num) for num,kind in re.findall(r'(\d+) LCs used as (.*)',log)}
    short=[line for line in log.splitlines() if line.startswith('Info:') and
           any(x in line for x in ('Checksum:', 'ICESTORM_', 'SB_GB:', 'SB_IO:', 'Routing complete.',
             'Critical path report', 'ns logic,','Max frequency', 'Max delay','Program finished normally.'))]
    return dict(report=r,settings={k:cfg[k] for k in EXPECTED},arguments=ARGS,pins=pins,packing=pack,
        asc_sha256=sha((d/'probe.asc').read_bytes()),cells=dict(collections.Counter(v['type'] for v in c.values())),
        clock=CLK,ffs=len(ff),core_ffs=sum(k.startswith('core.') for k in ff),mapping=m,
        windows=(d/'sim.log').read_text().splitlines(),log=short,
        dsp=dict(cell=dn,bel=dsp['attributes']['NEXTPNR_BEL'],parameters=dsp['parameters'],clock=dp['CLK'],
            routed_data_pins=len(ins|outs),timing_records=len(detail),as_driver=sum(n['driver']==dn for n in detail),
            as_sink=sum(e['cell']==dn for n in detail for e in n['endpoints'])))

def check(name,data):
    assert data['settings']==EXPECTED and data['arguments']==ARGS
    assert data['windows']==list(truth())
    assert data['clock']==CLK and set(data['pins'])==PINS and len(set(data['pins'].values()))==10
    m=data['mapping']
    assert tuple(m['core'])==RES[name] and m['shell']==[98,114,0,0]
    assert m['merged']==[a+b for a,b in zip(m['core'],m['shell'],strict=True)]
    assert m['checked_cells']==sum(m['merged']) and m['ports']==10
    assert m['gate_sha256']==GATE[name], 'different bare mapping; inspect tool version'
    for f,key in [('probe.v','fixture_sha256'),('probe.pcf','pcf_sha256')]:
        assert sha((HERE/f).read_bytes().replace(b'\r\n',b'\n'))==m[key]
    assert data['core_ffs']==m['core'][1] and data['ffs']==m['merged'][1]
    pack=data['packing']
    assert pack['LUT4 only']+pack['LUT4 and DFF']==m['merged'][0]
    assert pack['DFF only']+pack['LUT4 and DFF']==data['ffs']
    ds=data['dsp'];param=ds['parameters']
    assert ds['clock']==[] and ds['routed_data_pins']==64 and ds['timing_records']>0
    assert ds['as_driver']==ds['as_sink']==0,'DSP timing coverage changed; review timing claims'
    assert all(int(v,2)==0 for k,v in param.items() if 'REG' in k)
    assert int(param['A_SIGNED'],2)==int(param['B_SIGNED'],2)==1
    assert param['MODE_8x8']=='0' and param['BOTOUTPUT_SELECT']==param['TOPOUTPUT_SELECT']=='11'
    r=data['report'];u=r['utilization'];counts=data['cells']
    assert u['ICESTORM_LC']['available']==5280 and counts['SB_IO']==10 and counts['ICESTORM_DSP']==1
    assert all(counts.get(k,0)==v['used'] for k,v in u.items()) and set(counts)<=set(u)
    assert list(r['fmax'])==[CLK]
    speed=r['fmax'][CLK]
    assert speed['constraint']==12 and speed['achieved']>=12
    p,=[x['path'] for x in r['critical_paths'] if x['from']==x['to']=='posedge '+CLK]
    assert p[0]['type']=='clk-to-q' and p[-1]['type']=='setup'
    assert all(x['to']==y['from'] for x,y in zip(p,p[1:]))
    assert all(x['from']['cell'].startswith('core.') and x['to']['cell'].startswith('core.') for x in p)
    period=sum(x['delay'] for x in p)
    wires=sum(x['delay'] for x in p if x['type']=='routing')
    assert math.isclose(period,1000/speed['achieved'],abs_tol=1e-4)
    assert any(f"{speed['achieved']:.2f} MHz (PASS at 12.00 MHz)" in x for x in data['log'])
    return (counts['ICESTORM_LC'],period,wires,speed['achieved'])

def compare(out=None):
    records={}
    for n in SRC:
        a=extract(out/n) if out else json.loads((HERE/'evidence'/(n+'.json')).read_bytes())
        lc,period,wire,f=check(n,a)
        print(f"{n}: {lc} LC incl fixture | reported setup {period:.3f} ns = {period-wire:.3f} + {wire:.3f} routing | tool {f:.3f} MHz @ 12 MHz")
        records[n]=a
    a,b=records.values()
    assert a['pins']==b['pins'] and a['arguments']==b['arguments'] and a['settings']==b['settings']
    print("Coverage limit: 64 DSP data pins routed, no DSP driver/sink timing records. No whole-design Fmax.")
    if out:
        for n,data in records.items():
            (out/(n+'.json')).write_text(json.dumps(data,indent=2)+'\n',encoding='ascii')
            ref=HERE/'evidence'/(n+'.json')
            if ref.exists():
                print(n,'matches archived report and ASC digest:',json.loads(ref.read_bytes())==data)

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    for name in SRC:
        raw=(HERE.parent/'src'/(name+'.v')).read_bytes()
        print(name,'input LF SHA256',sha(verified_source(name,raw)))
    exact=(HERE.parent/'src/exact.v').read_bytes()
    try:verified_source('exact',b'// non-whitelisted header\n'+exact.partition(b'\n')[2])
    except AssertionError:print('rejected: unapproved first line')
    else:raise AssertionError('accepted an arbitrary header')
    compare()
    # Deliberately corrupt three in-memory records. Never edit the archived evidence.
    for key in ('constraint','path','missing_ff'):
        a=json.loads((HERE/'evidence/exact.json').read_bytes())
        if key=='constraint':a['report']['fmax'][CLK]['constraint']=11
        if key=='path':a['report']['critical_paths'][0]['path'][1]['delay']+=1
        if key=='missing_ff':a['core_ffs']-=1
        try:check('exact',a)
        except AssertionError:print('rejected:',key)
        else:raise AssertionError('accepted corrupted evidence: '+key)
