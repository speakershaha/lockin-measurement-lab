"""Projection phase and display quality."""
import cmath, math as m

def angular(a,b):
    """Wrapped mathematical difference. Avoid dividing tiny complex numbers."""
    if a is None or b is None or a == 0 or b == 0:
        return ''
    return m.degrees(m.remainder(cmath.phase(a)-cmath.phase(b), m.tau))

def phase_quality(z):
    """Independent display annotation in peak codes, never a release gate."""
    if z is None:
        return 'WITHHELD'
    if z == 0:
        return 'UNDEFINED_ZERO'
    return 'UNTRUSTED_WEAK' if abs(z)<1 else 'UNCALIBRATED'

def phase_fields(row,key,z):
    row[key+'_phase_deg']=angular(z,1)
    row[key+'_phase_quality']=phase_quality(z)
