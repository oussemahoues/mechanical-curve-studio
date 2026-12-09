#!/usr/bin/env python3
"""Thin adapter for an authorized Studio source checkout; no solver or renderer."""
import argparse
import csv
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys

SUPPORTED = {'3.4.1', '3.4.2-rc1'}
FILES = ('curve.png', 'curve.svg', 'points.csv', 'generation.json', 'render_config.json')

def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def strict_json(path):
    if path.stat().st_size > 2_000_000:
        raise ValueError('JSON exceeds 2 MB')
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result: raise ValueError('Duplicate JSON key: ' + k)
            result[k] = v
        return result
    def invalid(s): raise ValueError('Nonfinite JSON value: ' + s)
    value = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=pairs, parse_constant=invalid)
    if not isinstance(value, dict): raise ValueError('Expected a JSON object')
    return value

def load_engine(root):
    root = root.resolve(strict=True)
    for name in ('studio/__init__.py','studio/tensile.py','studio/core.py','studio/appearance.py','synthesize.py','digitize.py'):
        if not (root/name).is_file(): raise ValueError(f'Studio source checkout required; missing {name}')
    if any(k in sys.modules for k in ('studio','digitize','synthesize')):
        raise ValueError('Use a fresh Python process to avoid mixed engines')
    sys.path.insert(0, str(root))
    studio = importlib.import_module('studio')
    if Path(studio.__file__).resolve() != (root/'studio/__init__.py').resolve(): raise ValueError('Unexpected Studio module origin')
    version = getattr(studio, '__version__', 'unknown')
    if version not in SUPPORTED: raise ValueError(f'Unsupported Studio version {version}; use its documented workflow')
    tensile = importlib.import_module('studio.tensile')
    if Path(tensile.__file__).resolve() != (root/'studio/tensile.py').resolve(): raise ValueError('Unexpected tensile module origin')
    return root, version, tensile

def source_review(row):
    """Guard recorded review evidence, not recalculate specimen equations."""
    if 'job_review' not in row: return 'not_recorded', []
    review = row['job_review']
    if not isinstance(review, dict) or not isinstance(review.get('expectations'), list): raise ValueError('Malformed job_review; reopen calculator')
    if not review['expectations']: return 'no_expected_results_recorded', []
    errors = []
    for e in review['expectations']:
        if not isinstance(e, dict) or not isinstance(e.get('key'), str): raise ValueError('Malformed source expectation')
        key = e['key']; current = row['values'].get(key, {})
        expected, actual, now = e.get('expected'), e.get('actual'), current.get('value')
        if e.get('status') != 'Agrees' or not all(finite(v) for v in (expected, actual, now)):
            errors.append(f'{key}: expected {expected}, reported {actual}; review {e.get("status")}'); continue
        tolerance = .005 + 1e-6 * max(abs(expected), abs(actual))
        if current.get('unit') != e.get('unit') or abs(expected-actual)>tolerance or not math.isclose(now,actual,rel_tol=1e-10,abs_tol=1e-9):
            errors.append(f'{key}: recorded expectation or current value is inconsistent; re-export')
    return ('differences' if errors else 'recorded_expectations_agree'), errors

def review_row(doc, index, tensile):
    row = doc['specimens'][index]
    try:
        ctx = tensile.transfer(doc,index)
        review, errors = source_review(row)
        warnings = {k:row['checks'].get(k,[]) for k in ('outside','notes','screen')}
        return {'id':row['id'],'ready':not errors,'source_review':review,'errors':errors,'warnings':warnings,**({'transfer':ctx} if not errors else {})}
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        return {'id':row['id'],'ready':False,'errors':[str(exc)]}

def positive(value):
    f=float(value)
    if not math.isfinite(f) or f<=0: raise argparse.ArgumentTypeError('Must be positive and finite')
    return f

def verify_output(dest,ctx):
    for name in FILES:
        if not (dest/name).is_file() or not (dest/name).stat().st_size: raise ValueError(f'Native export incomplete: {name}')
    m = strict_json(dest/'generation.json'); got = m.get('tensile_scenario_context',{}); load=ctx['maximum_load_kN']
    if (m.get('status')!='illustrative_only_not_test_evidence' or m.get('data_kind')!='synthetic_template_model_not_measured' or
        got.get('source_sha256')!=ctx['source_sha256'] or got.get('specimen_id')!=ctx['specimen_id'] or
        not math.isclose(got.get('applied_model_peak_kN',-1),load,rel_tol=1e-10) or
        not math.isclose(m['model_anchors']['peak_load_kN'],load,rel_tol=1e-10)):
        raise ValueError('Native export provenance or peak verification failed')
    with (dest/'points.csv').open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
    if not rows or len(rows)!=m['point_count'] or any(r['provenance']!=m['data_kind'] for r in rows): raise ValueError('Native CSV provenance or count verification failed')
    if not math.isclose(max(float(r['load_kN']) for r in rows),load,rel_tol=1e-10): raise ValueError('Native CSV peak verification failed')
    return m

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--studio-root',required=True,type=Path); p.add_argument('--job',required=True,type=Path)
    sub=p.add_subparsers(dest='command',required=True); sub.add_parser('inspect',help='Native import and specimen eligibility')
    g=sub.add_parser('generate',help='Native Studio workspace export'); g.add_argument('--specimen',required=True)
    r=g.add_mutually_exclusive_group(required=True); r.add_argument('--reference',choices=['1','2']); r.add_argument('--template',type=Path)
    g.add_argument('--reference-config',type=Path)
    for name in ('peak-displacement','fracture-displacement','x-max','y-max'): g.add_argument('--'+name,type=positive)
    g.add_argument('--retain-reference-displacement',action='store_true'); g.add_argument('--out',required=True,type=Path)
    s=g.add_mutually_exclusive_group(); s.add_argument('--style',type=Path); s.add_argument('--preset',choices=['standard','fine lab','bold print'])
    a=p.parse_args()
    try:
        job=a.job.resolve(strict=True); raw=strict_json(job)
        if raw.get('schema_version')=='plate-tensile-job/1.0': raise ValueError('Editable job: validate/apply/check in browser calculator and export selected specimen to Curve Studio first')
        root,version,tensile=load_engine(a.studio_root); doc=tensile.read_scenarios(job)
        if hashlib.sha256(job.read_bytes()).hexdigest()!=doc['sha256']: raise ValueError('Job changed during import; retry')
        reports=[review_row(doc,i,tensile) for i in range(len(doc['specimens']))]
        receipt={'engine_version':version,'source_sha256':doc['sha256'],'operation':a.command,'specimens':reports,'limitation':'Native importer and recorded review only; not a rerun of browser solver or material conformity.'}
        if a.command=='inspect':
            print(json.dumps(receipt,ensure_ascii=True,indent=2)); return 0 if all(r['ready'] for r in reports) else 2
        matches=[r for r in reports if r['id']==a.specimen]
        if not matches: raise ValueError('Unknown specimen ID; inspect export first')
        selected=matches[0]
        if not selected['ready']: raise ValueError('; '.join(selected['errors']))
        if a.reference and a.reference_config: raise ValueError('Bundled reference already has matching config')
        if a.template and not a.reference_config: raise ValueError('Custom template requires matching reference config')
        independent=a.peak_displacement is not None or a.fracture_displacement is not None
        if independent==a.retain_reference_displacement: raise ValueError('Supply independent displacement target(s), OR explicitly retain reference displacement')
        dest=a.out.resolve()
        if a.out.exists() or a.out.is_symlink() or dest.exists(): raise ValueError('Choose new output directory; no overwrite')
        core=importlib.import_module('studio.core')
        if Path(core.__file__).resolve()!=(root/'studio/core.py').resolve(): raise ValueError('Unexpected workspace module origin')
        ws=core.Workspaces()
        if a.reference: ws.example(int(a.reference),'generate')
        else: ws.g.update(template=str(a.template.resolve(strict=True)),config=str(a.reference_config.resolve(strict=True)))
        ctx=selected['transfer']; ws.tensile_context=ctx
        # Clear all sample targets; preserve the transferred load.
        ws.g.update(mode='anchors',load=str(ctx['maximum_load_kN']),peak='' if a.peak_displacement is None else str(a.peak_displacement),fracture='' if a.fracture_displacement is None else str(a.fracture_displacement),xmax='' if a.x_max is None else str(a.x_max),ymax='' if a.y_max is None else str(a.y_max),output=str(dest))
        if a.preset: ws.apply_preset(a.preset)
        elif a.style: ws.load_style(a.style.resolve(strict=True))
        preview=ws.refresh('generate'); output=ws.export('generate'); meta=verify_output(output,ctx)
        receipt.update(output=str(output),selected_specimen=a.specimen,preview_summary=preview.summary,model_anchors=meta['model_anchors'],template_sha256=meta['template_sha256'],horizontal_basis=('reference geometry retained' if not independent else 'two independent targets, piecewise scaling' if a.peak_displacement and a.fracture_displacement else 'one independent target, uniform scaling'),status='native_export_verified_numerically_visual_review_required')
        print(json.dumps(receipt,ensure_ascii=True,indent=2)); return 0
    except (OSError,ValueError,ImportError,KeyError,TypeError,AttributeError) as e:
        print(json.dumps({'status':'blocked','error':str(e),'next':'Use documented calculator/Studio workflow; no verified export is claimed.'}),file=sys.stderr); return 2

if __name__=='__main__': sys.exit(main())
