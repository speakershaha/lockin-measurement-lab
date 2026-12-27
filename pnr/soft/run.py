"""Rebuild the DSP-free comparison or verify its compact records. Use python -ISB."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from coverage_check import inspect,verify_chain

def normalized(p):
    return p.read_bytes().replace(b'\r\n',b'\n')

def mapping(d,b,name,ref):
    def load(f,t):
        return json.loads((d/f).read_bytes())['modules'][t]
    core=load('core.json','lockin_core')
    shell=load('shell.json','probe')
    linked=load('probe.json','probe')
    bare=b.count(core['cells'])
    other={k:v for k,v in shell['cells'].items() if k!='core'}
    assert not bare[3] and bare[1]==ref['core_ffs']
    assert b.count(other)==(98,114,0,0)
    assert len(core['cells'])==sum(bare) and len(other)==212
    assert len(linked['cells'])==sum(bare)+212
    # Pin-by-pin consistency after linking. Allow the mapper to renumber nets.
    def match(cells,prefix):
        nets={}
        for k,x in cells.items():
            y=linked['cells'][prefix+k]
            for prop in ('type','parameters','port_directions'):
                assert x[prop]==y[prop]
            assert x['connections'].keys()==y['connections'].keys()
            for pin,bits in x['connections'].items():
                for i,j in zip(bits,y['connections'][pin],strict=True):
                    if type(i)==int:assert type(j)==int and nets.setdefault(i,j)==j
                    else:assert i==j
        return nets
    a=match(core['cells'],'core.')
    m=match(other,'')
    assert len(set(a.values()))==len(a)
    assert linked['ports'].keys()==shell['ports'].keys()
    for p,v in shell['ports'].items():
        for i,j in zip(v['bits'],linked['ports'][p]['bits'],strict=True):assert m.setdefault(i,j)==j
    for p,v in core['ports'].items():
        for i,j in zip(v['bits'],shell['cells']['core']['connections'][p],strict=True):assert a[i]==m[j]
    print(name,'bare',bare,'linked',b.count(linked['cells']))
    return list(bare)

def simulate(d,b,name,lib):
    # The DSP comparison netlist is generated separately. No DSP is linked into the routed design.
    b.run(d,['yosys','-Q','-s','dsp.ys'],'dsp.log')
    assert b.sha((d/'dsp_gate.v').read_bytes())==b.GATE[name]
    def rename(f,old,new):
        v=(d/f).read_text()
        assert v.count(old)==1
        return v.replace(old,new)
    (d/'ref.v').write_text(rename('probe.v','module probe(','module probe_ref('))
    (d/'dsp.v').write_text(rename('dsp_gate.v','module lockin_core(','module core_dsp('))
    shutil.copyfile(HERE/'monitor.sv',d/'monitor.sv')
    b.run(d,['iverilog','-g2012','-s','tb','-s','monitor','-DNO_ICE40_DEFAULT_ASSIGNMENTS',
             '-o','test.vvp',lib,'mapped.v','lockin_core.v','ref.v','dsp.v','tb.sv','monitor.sv'],'compile.log')
    b.run(d,['vvp','test.vvp'],'sim.log',180)
    lines=(d/'sim.log').read_text().splitlines()
    assert lines[:3]==list(b.truth())
    assert lines[3:]==['edges 58684 accepts 3072 nonzero_product_cycles 18458']
    p=subprocess.run(['vvp','test.vvp','+fault'],cwd=d,capture_output=True,timeout=30)
    text=(p.stdout+p.stderr).decode(errors='replace')
    (d/'fault.log').write_text(text,encoding='utf-8')
    reason='product at edge 326 LUT=ffff8001 observed=ffff8000 RTL=ffff8001 DSP=ffff8001'
    assert p.returncode!=0 and reason in text and 'FATAL:' in text
    return lines,reason

def verify(a,ref,name,b):
    assert a['name']==name and a['bare'][3]==0 and a['ff']==a['bare'][1]+114
    assert a['packing']['LUT4 only']+a['packing']['LUT4 and DFF']==a['bare'][0]+98
    assert a['dsp_reference']==ref['cells']['ICESTORM_LC'] and a['args']==ref['arguments']==b.ARGS
    assert a['simulation'][:3]==list(b.truth()) and a['simulation'][3:]==['edges 58684 accepts 3072 nonzero_product_cycles 18458']
    assert 'FAIL at 60.00 MHz' in a['stress'] and 'edge 326' in a['fault']
    assert a['gate_dsp_sha256']==b.GATE[name]
    ns,wire=verify_chain(a)
    lc=a['resources']['ICESTORM_LC']['used']
    print(f"{name}: {a['bare'][0]} bare LUT4, {lc} LC with fixture (+{lc-a['dsp_reference']} over DSP), 0 MAC")
    print(f"  {a['start']} -> {a['end']} = {ns:.3f} ns ({wire:.3f} routing), tool {a['reported_mhz']:.3f} MHz")
    print(f"  {a['covered']}/{a['endpoints']} FF pins ({a['clock_label']} clock, {a['async_label']} async labels), {a['product_data_pins']} product data pins, {a['simulation'][3]}")

def main():
    if not __debug__ or not sys.dont_write_bytecode:raise SystemExit('Use python -ISB')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pnr',type=Path,default=HERE.parent)
    parser.add_argument('--src',type=Path)
    parser.add_argument('--bin',type=Path)
    parser.add_argument('--wasm',type=Path)
    parser.add_argument('--out',type=Path,help='New directory. Without it only archived records are checked.')
    parser.add_argument('--require-match',action='store_true')
    args=parser.parse_args()
    pkg=args.pnr.resolve()
    src=args.src or pkg.parent/'src'
    sys.path.insert(0,str(pkg))
    import build as b
    if args.out:
        b.cpu()
        out=args.out.resolve()
        assert not out.is_relative_to(pkg) and not out.is_relative_to(HERE)
        assert shutil.disk_usage(out.parent).free>20*2**30
        out.mkdir()
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(out)
        for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','RAYON_NUM_THREADS'):os.environ[key]='1'
        if args.bin:os.environ['PATH']=str(args.bin.resolve())+os.pathsep+os.environ['PATH']
        lib=Path(shutil.which('yosys')).resolve().parent.parent/'share/yosys/ice40/cells_sim.v'
        assert lib.is_file()
        tool=['node','--single-threaded','--no-warnings',pkg/'wasm.cjs',args.wasm.resolve()] if args.wasm else ['nextpnr-ice40']
    for name in ('exact','original'):
        ref=json.loads((pkg/'evidence'/(name+'.json')).read_bytes())
        archive=HERE/'evidence'/(name+'.json')
        rtl=b.verified_source(name,(src/(name+'.v')).read_bytes())
        data={f:normalized(pkg/f) for f in ('probe.v','probe.pcf','tb.sv','map.ys')}
        hashes={f:b.sha(x) for f,x in data.items()}
        hashes['rtl']=b.sha(rtl)
        hashes['monitor.sv']=b.sha(normalized(HERE/'monitor.sv'))
        assert hashes['probe.v']==ref['mapping']['fixture_sha256']
        assert hashes['probe.pcf']==ref['mapping']['pcf_sha256']
        if args.out:
            b.cpu()
            d=out/name
            d.mkdir()
            (d/'lockin_core.v').write_bytes(rtl)
            script=data['map.ys']
            assert script.count(b' -dsp ')==2
            data['map.ys']=script.replace(b' -dsp ',b' ')
            data['dsp.ys']=script.split(b'write_json core.json')[0].replace(b'gate.v',b'dsp_gate.v')
            for f,v in data.items():(d/f).write_bytes(v)
            b.run(d,['yosys','-Q','-s','map.ys'],'map.log')
            bare=mapping(d,b,name,ref)
            sim,fault=simulate(d,b,name,lib)
            b.run(d,tool+b.ARGS,'route.log',300)
            a=inspect(d,ref)
            a.update(name=name,bare=bare,args=b.ARGS,inputs=hashes,simulation=sim,fault=fault,
                     dsp_reference=ref['cells']['ICESTORM_LC'],gate_dsp_sha256=b.GATE[name],
                     gate_lut_sha256=b.sha((d/'gate.v').read_bytes()),asc_sha256=b.sha((d/'probe.asc').read_bytes()),
                     stress=b.stress(d,tool))
            (out/archive.name).write_text(json.dumps(a,indent=2)+'\n',encoding='ascii',newline='\n')
            if args.require_match:assert a==json.loads(archive.read_bytes()),'archive mismatch: '+name
        else:
            a=json.loads(archive.read_bytes())
            assert hashes==a['inputs']
        verify(a,ref,name,b)
    if not args.out:
        for key in ('covered','delay','MAC'):
            a=json.loads(archive.read_bytes())
            if key=='covered':a['covered']-=1
            if key=='delay':a['setup'][1][1]+=1
            if key=='MAC':a['resources']['ICESTORM_DSP']['used']=1
            try:verify_chain(a)
            except AssertionError:print('rejected:',key)
            else:raise AssertionError('corrupted report accepted: '+key)

if __name__=='__main__':main()
