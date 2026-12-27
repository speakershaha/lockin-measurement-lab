"""Cross-domain controls. Only x, gap and clip are sent to RTL."""
import csv
import hashlib
from pathlib import Path
import sys
from integrity import HOME


def model_check():
    """Compare the passive network to both ordered carrier pins and the BOM."""
    import re
    base = HOME/'carrier'/'board'
    with (base/'connections.csv').open(encoding='utf-8-sig', newline='') as stream:
        pins = {(r['ref'], r['pin']): r['net'] for r in csv.DictReader(stream)}
    with (base/'bom.csv').open(encoding='utf-8-sig', newline='') as stream:
        values = {r['ref']: r['value'] for r in csv.DictReader(stream)}
    names = {'VDD': '+3V3', '0': 'GND'}
    expected = {k: (pins[k,'1'], pins[k,'2'], v) for k,v in values.items()
                if re.fullmatch(r'[RC]3[1-8]', k)}
    assert len(expected) == 15

    def compare(text):
        got = {}
        for line in text.splitlines():
            if re.match(r'^[RC]\d', line):
                k, a, b, v = line.split()
                if k in got:
                    raise ValueError('duplicate component')
                got[k] = (names.get(a,a), names.get(b,b), v)
        if got != expected:
            raise ValueError('passive network mismatch')

    data = (HOME/'overload'/'afe_B.cir').read_text('utf8')
    compare(data)
    for bad in (data.replace('R37 AFE_DRV','R37 AFE_GAIN'),
                data.replace('C36 ADC_IN 0 2.2n','C36 ADC_IN 0 22n')):
        try:
            compare(bad)
        except ValueError as error:
            assert str(error) == 'passive network mismatch'
        else:
            raise AssertionError('bad net or value accepted')
    print('MODEL | 15 passive values and 30 pin assignments match. Rejected R37 reroute and C36 x10.')


def synthetic_batch(execute, modes):
    from guard import seal, release
    from verify import trace, integer_reference, pack, quality
    sys.path.insert(0, str(HOME/'overload'))
    import sim
    from screen import show
    lo, hi = (x[2] for x in sim.twin())
    stress = sim.wave(4000, 280, 18.4, 83, 'nom', 512)
    assert lo[1] == 'linear' and hi[1] == stress[1] == 'A'
    assert lo[2] > 0 > hi[2] and lo[3] == hi[3] == 0
    assert lo[0] == hi[0] != stress[0] and stress[3] == 384
    clean = sim.wave(1000, 50, 0, 50, 'nom')[0]
    gap, clip = list(clean), list(clean)
    gap[1] = (gap[1][0], 1, 0)
    clip[1] = (clip[1][0], 0, 1)
    windows = [lo[0], hi[0], stress[0], clean, gap, clip]
    windows += [sim.wave(1000, 50, deg, 50, 'nom')[0] for deg in range(15, 165, 15)]
    diagnostics = [show(w) for w in windows]
    assert all(r['analog_state'] == 'UNKNOWN' for r in diagnostics)
    assert [r['veto_reasons'] for r in diagnostics[:6]] == [
        (), (), ('NOT_SINGLE_TONE',), (), ('GAP_OR_FLAG',), ('GAP_OR_FLAG',)]
    blocks = [''.join(f'{x} {g} {c}\n' for x,g,c in w).encode('ascii') for w in windows]
    assert hashlib.sha256(blocks[0]).hexdigest() == '8b1572d5565ffa762e1c8ebf275438eaf9dac37b2afa178d2e1f65dc352b1ce2'
    data = b''.join(blocks)
    Path('slots.txt').write_bytes(data)
    lines = execute(['vvp','exact.vvp'], 'analog.log').decode('ascii').splitlines()
    Path('slots.txt').rename('analog.slots')
    events = [s for s in lines if s.startswith(('BYTE ', 'COMMIT ', 'END '))]
    assert len(events) == 201 and events[-1] == 'END cycles=82158 bytes=192 commits=8 stalled=80'
    token = b'ANALOG01'
    Path('analog.proof').write_bytes(seal(events, token))
    bus = [s for s in lines if s.startswith(('R ', 'W '))]
    payload = ('\n'.join(bus)+'\n').encode('ascii')
    Path('analog.bus').write_bytes(payload)
    rows = list(integer_reference(data))
    assert rows[:3] == [(0,0,0,0)]*3 and rows[3][0:2] != (0,0)
    assert rows[4][2:] == (1,0) and rows[5][2:] == (0,1)
    assert trace(bus,[x for x in events if x.startswith('BYTE ')]) == [
        (j//2+1, pack(row)) for j,row in enumerate(rows)]
    for mode in modes:
        rx = execute([str(Path(f'rx{mode}.exe').resolve())], f'analog_{mode}.rx', payload)
        status, shown = release(rx, 0, mode, token, 'analog.proof', quality)
        assert status == 'VERIFIED' and shown == tuple(quality(pack(r)) for r in rows)
        assert shown[:3] == (('', 'UNDEFINED_ZERO'),)*3
        assert shown[3][1] == 'UNCALIBRATED' and shown[4:6] == (('', 'WITHHELD'),)*2
        assert release(rx, 0, mode, token, 'extra.proof', quality)[0] == 'MISMATCH'
        print('ANALOG | mode',mode,'16/16 matched. Frames 0..2 zero, #3 uncalibrated, #4..5 withheld.')
    with Path('analog.csv').open('w', newline='', encoding='ascii') as stream:
        writer = csv.writer(stream)
        writer.writerow(('frame','slot_sha256','I','Q','gap','clip','quality','raw_veto','analog_state'))
        for j, (b,row,r) in enumerate(zip(blocks,rows,diagnostics,strict=True)):
            writer.writerow((j,hashlib.sha256(b).hexdigest(),*row,shown[j][1],
                             '|'.join(r['veto_reasons']),r['analog_state']))
    reference = HOME/'figures'/'bridge.csv'
    assert Path('analog.csv').read_text('ascii') == reference.read_text('ascii')
    print('LIMIT | opposite internal headroom signs, identical ADC bytes. Analog state remains UNKNOWN.')
    assert fault_rows(Path.cwd(), modes) == (HOME/'figures/failure.csv').read_text('ascii')
    print('FAULT | matched both codecs against the three fault-figure cases.')


def fault_rows(folder, modes):
    def rows(name):
        with (folder/name).open(encoding='ascii') as f:
            return list(csv.DictReader(f))
    def select(items, case, mode, key):
        (r,) = [r for r in items if r['case']==case and r['mode']==str(mode) and r[key]=='3']
        return r['angle']+'|'+r['quality']
    before, after = rows('UNPROTECTED.csv'), rows('guarded.csv')
    lines = ['case,mode,legacy,protected']
    for mode in modes:
        for case in ('extra','erase_gap'):
            lines.append(f"{case},{mode},{select(before,case,mode,'out_index')},{select(after,case,mode,'index')}")
        readout = (folder/f'display_upstream_{mode}.txt').read_text('ascii').splitlines()
        assert readout[0]=='VERIFIED' and readout[4]=='3,0.0,UNCALIBRATED'
        assert (folder/f'upstream_{mode}.rx').read_bytes() == (folder/f'erase_gap_{mode}.rx').read_bytes()
        lines.append(f"upstream,{mode},{select(before,'erase_gap',mode,'out_index')},"+readout[4][2:].replace(',','|'))
    return '\n'.join(lines)+'\n'
