"""Cross-check placed cell pins against the reported setup path and mapped aliases."""
import collections
import functools
import json
import math
import re

DATA=('I0','I1','I2','I3')
CLOCK='clk$SB_IO_IN_$glb_clk'
EVENT='posedge '+CLOCK

def verify_chain(a):
    steps=a['setup']
    assert steps[0][0]=='clk-to-q' and steps[-1][0]=='setup'
    assert all(x[4:]==y[2:4] for x,y in zip(steps,steps[1:]))
    assert a['start']=='weight[9]' and a['end']=='product[31]'
    assert steps[0][2]==a['bit_sites']['weight'][9]
    assert steps[-1][4]==a['bit_sites']['product'][31]
    assert any(x[0]=='logic' and x[5]=='COUT' for x in steps)
    assert all(x[1]>=0 for x in steps)
    assert a['target_mhz']==12 and a['reported_mhz']>=12
    period=sum(x[1] for x in steps)
    assert math.isclose(period,1000/a['reported_mhz'],abs_tol=1e-4)
    wire=sum(x[1] for x in steps if x[0]=='routing')
    assert a['resources']['ICESTORM_DSP']['used']==0
    assert a['endpoints']==a['covered'] and a['ff']==a['covered_ff']
    assert a['endpoints']==a['clock_label']+a['async_label']
    assert a['product_data_pins']==95
    assert a['product_operands']==[2*min(16,i+1) for i in range(32)]
    return round(period,3),round(wire,3)

def inspect(d,reference):
    load=lambda f:json.loads((d/f).read_bytes())
    r=load('report.json')
    top=load('routed.json')['modules']['top']
    mapped=load('probe.json')['modules']['probe']
    cfg=top['settings']
    assert all(cfg[k]==v for k,v in reference['settings'].items())
    assert int(cfg['route'],2)==int(cfg['place'],2)==1 and float(cfg['target_freq'])==12e6
    c=top['cells']
    nets=top['netnames']
    types=collections.Counter(v['type'] for v in c.values())
    assert set(types)=={'ICESTORM_LC','SB_IO','SB_GB'}
    assert all(types[k]==v['used'] for k,v in r['utilization'].items())
    site={k:v['attributes']['NEXTPNR_BEL'] for k,v in c.items()}
    assert len(set(site.values()))==len(site)
    pins={k.removesuffix('$sb_io'):site[k] for k,v in c.items() if v['type']=='SB_IO'}
    assert pins==reference['pins']
    ff={k:v['connections'] for k,v in c.items() if v['parameters'].get('DFF_ENABLE')=='1'}
    assert len(ff)==reference['ffs'] and sum(k.startswith('core.') for k in ff)==reference['core_ffs']
    assert all(v['CLK']==nets[CLOCK]['bits'] and c[k]['parameters']['NEG_CLK']=='0' for k,v in ff.items())
    assert list(r['fmax'])==[CLOCK]
    # A routed name need not resemble an RTL signal. Follow net aliases to the actual FF output.
    aliases=collections.defaultdict(list)
    for name,v in mapped['netnames'].items():
        for i,bit in enumerate(v['bits']):
            aliases[bit].append(name+(f'[{i}]' if len(v['bits'])>1 else ''))
    outputs={v['O'][0]:k for k,v in ff.items()}
    by_cell={}
    sites={}
    for tag,width in [('weight',16),('sample',16),('product',32)]:
        bits=mapped['netnames']['core.'+tag]['bits']
        assert len(bits)==width
        sites[tag]=[]
        for i,bit in enumerate(bits):
            cell,={outputs[nets[n]['bits'][0]] for n in aliases[bit] if n in nets and nets[n]['bits'][0] in outputs}
            assert cell not in by_cell
            by_cell[cell]=f'{tag}[{i}]'
            sites[tag].append(site[cell])
    # Structural support on the placed graph. COUT uses I1/I2/CIN, independently of a packed FF.
    drivers={bit:(k,p) for k,v in c.items() if v['type']=='ICESTORM_LC'
             for p in ('O','LO','COUT') for bit in v['connections'][p]}
    def upstream(k,pins):
        return frozenset().union(*(trace(x) for pin in pins for x in c[k]['connections'][pin]))
    @functools.lru_cache(None)
    def trace(bit):
        k,p=drivers[bit]
        if p=='O' and k in ff:return frozenset([by_cell[k]])
        return upstream(k,('CIN','I1','I2') if p=='COUT' else DATA)
    counts=[]
    for i in range(32):
        k,=[k for k,v in by_cell.items() if v==f'product[{i}]']
        cone=upstream(k,DATA)
        assert cone=={f'{t}[{b}]' for t in ('sample','weight') for b in range(min(i+1,16))}
        counts.append(len(cone))
    # Every connected FF LUT input, enable and reset must appear as a capture pin.
    required={(k,p) for k,v in ff.items() for p in DATA+('CEN','SR') if v[p]}
    timed={(e['cell'],e['port']) for n in r['detailed_net_timings'] for e in n['endpoints'] if e['event']==EVENT}
    assert required<=timed
    product_data={(k,p) for k,p in required if p in DATA and by_cell.get(k,'').startswith('product[')}
    internal={(e['cell'],e['port']) for n in r['detailed_net_timings'] if n['event']==EVENT
              for e in n['endpoints'] if e['event']==EVENT}
    external={(e['cell'],e['port']) for n in r['detailed_net_timings'] if n['event']=='<async>'
              for e in n['endpoints'] if e['event']==EVENT}
    assert required<=(internal|external) and not (internal&external&required)
    assert product_data<=internal and len({k for k,p in product_data})==32
    path,=[item['path'] for item in r['critical_paths'] if item['from']==item['to']==EVENT]
    assert all(x['to']==y['from'] for x,y in zip(path,path[1:]))
    steps=[]
    for arc in path:
        step=[arc['type'],arc['delay']]
        for side in ('from','to'):
            pin=arc[side]
            k=pin['cell']
            x,y=pin['loc']
            assert site[k].startswith(f'X{x}/Y{y}/') and k.startswith('core.')
            if arc['type']=='routing':
                assert c[k]['connections'][pin['port']]==nets[arc['net']]['bits']
            step.extend([site[k],pin['port']])
        steps.append(step)
    log=(d/'route.log').read_text()
    assert 'Routing complete.' in log and 'Program finished normally.' in log
    assert 'ERROR:' not in log and 'Warning:' not in log
    packed={kind:int(num) for num,kind in re.findall(r'(\d+) LCs used as (.*)',log)}
    assert packed['LUT4 and DFF']+packed['DFF only']==len(ff)
    speed=r['fmax'][CLOCK]
    a=dict(resources=r['utilization'],packing=packed,ff=len(ff),covered_ff=len({k for k,p in timed if k in ff}),
           endpoints=len(required),covered=len(required&timed),product_data_pins=len(product_data),
           clock_label=len(required&internal),async_label=len(required&external),
           detailed_records=len(r['detailed_net_timings']),product_operands=counts,bit_sites=sites,
           start=by_cell[path[0]['from']['cell']],end=by_cell[path[-1]['to']['cell']],
           start_cell=path[0]['from']['cell'],end_cell=path[-1]['to']['cell'],
           target_mhz=speed['constraint'],reported_mhz=speed['achieved'],setup=steps,
           log=[x for x in log.splitlines() if any(s in x for s in ('Checksum:', 'Routing complete.',
               'Max frequency','ns logic,','Program finished normally.','ICESTORM_DSP:', 'ICESTORM_LC:'))])
    verify_chain(a)
    return a
