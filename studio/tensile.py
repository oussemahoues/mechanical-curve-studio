"""Import an explicitly hypothetical plate-tensile scenario. No test certification."""
from __future__ import annotations
import hashlib
import json
import math
from pathlib import Path
from .runtime import app_root

SCHEMA='plate-tensile-training-qa/1.0'
STATUS='SIMULATED TRAINING DATA — NOT TEST RESULTS OR MATERIAL CERTIFICATION'

def calculator_path():
    p=app_root()/'tools'/'tensile_calculator.html'
    if not p.is_file():
        raise ValueError('Tensile calculator is missing. Keep the complete application folder together.')
    return p

def read_scenarios(p):
    p=Path(p)
    if p.stat().st_size>2_000_000:
        raise ValueError('Scenario JSON exceeds 2 MB. Export the selected specimen again.')
    raw=p.read_bytes()
    try: data=json.loads(raw.decode('utf-8-sig'),parse_constant=lambda s: (_ for _ in ()).throw(ValueError('Nonfinite JSON value')))
    except (UnicodeError,ValueError) as e: raise ValueError('Choose the JSON exported by the tensile calculator.') from e
    if not isinstance(data,dict) or data.get('schema_version')!=SCHEMA or data.get('data_status')!=STATUS:
        raise ValueError('Unsupported scenario export. Use Export to Curve Studio in the tensile calculator.')
    rows=data.get('specimens'); material=data.get('material')
    if not isinstance(rows,list) or not 1<=len(rows)<=20 or not isinstance(material,dict):
        raise ValueError('Scenario export must contain 1-20 specimens and material context.')
    if not all(isinstance(r,dict) and isinstance(r.get('id'),str) and 0<len(r['id'])<=80 for r in rows):
        raise ValueError('Missing or invalid specimen identifiers.')
    if len({r['id'] for r in rows})!=len(rows): raise ValueError('Duplicate specimen IDs.')
    return {'filename':p.name,'sha256':hashlib.sha256(raw).hexdigest(),'material':material,'specimens':rows,'schema_version':SCHEMA,'data_status':STATUS}

def transfer(doc,index):
    row=doc['specimens'][index]
    checks=row.get('checks')
    if not isinstance(checks,dict) or not isinstance(checks.get('errors'),list) or checks['errors']:
        raise ValueError('Resolve missing or inconsistent specimen inputs in the calculator before importing.')
    values=row.get('values')
    if not isinstance(values,dict): raise ValueError('Missing specimen values.')
    def get(key,unit):
        o=values.get(key)
        if not isinstance(o,dict) or o.get('unit')!=unit or o.get('mode') not in ('fixed','calculated'):
            raise ValueError('Missing or incompatible '+key+' value or unit.')
        v=o.get('value')
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0:
            raise ValueError('Enter a positive finite '+key+' in the calculator.')
        return float(v)
    fm=get('fm','kN'); rm=get('rm','MPa'); s=get('s','mm²')
    if not math.isclose(fm,rm*s/1000,rel_tol=1e-7,abs_tol=1e-6):
        raise ValueError('Fmax does not agree with Rm and S0. Recalculate in the tensile calculator.')
    if fm>1e6: raise ValueError('Maximum load exceeds Curve Studio input range.')
    return {'source_schema':SCHEMA,'data_status':STATUS,'source_file':doc['filename'],'source_sha256':doc['sha256'],
            'specimen_id':row['id'],'material':str(doc['material'].get('name') or '')[:200],
            'maximum_load_kN':fm,'tensile_strength_MPa':rm,'initial_area_mm2':s,
            'maximum_load_mode':values['fm']['mode'],
            'limitations':['Only maximum force is transferred. No displacement, strain history, fracture position or measured curve is inferred.','Scenario data are hypothetical; reference comparisons are not material acceptance.']}
