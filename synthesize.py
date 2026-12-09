"""Deterministic illustrative template scaling; never a test-data generator."""
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

SYNTHETIC = 'synthetic_template_model_not_measured'
NOTICE = 'SIMULATED / ILLUSTRATIVE - NOT MEASURED DATA'


def read_template(path, config_path):
    path = Path(path)
    cfg = json.loads(Path(config_path).read_text(encoding='utf-8'))
    with path.open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    if len(rows) < 3 or any(r.get('provenance') == SYNTHETIC for r in rows):
        raise ValueError('Use an original digitized template, not a generated curve')
    xy = np.array([[float(r['displacement_mm']), float(r['load_kN'])] for r in rows])
    if not np.isfinite(xy).all() or np.any(xy < -1e-7):
        raise ValueError('Template must have finite nonnegative coordinates')
    xy = np.maximum(xy, 0)
    drops = [s for s in cfg.get('segments', []) if s['mode'] == 'ridge_y']
    if len(drops) != 1:
        raise ValueError('Template calibration must identify exactly one ridge_y terminal drop')
    pixels = np.array([[float(r['pixel_x']), float(r['pixel_y'])] for r in rows])
    start = np.asarray(drops[0]['points'][0])
    distances = np.linalg.norm(pixels - start, axis=1)
    drop_idx = int(np.argmin(distances))
    if distances[drop_idx] > 0.02:
        raise ValueError('Template CSV and calibration do not match at drop onset')
    peak_idx = int(np.argmax(xy[:, 1]))
    if not 0 < peak_idx < drop_idx < len(xy)-1:
        raise ValueError('Expected an ordered rise, peak, then terminal drop')
    if not 0 < xy[peak_idx,0] < xy[drop_idx,0]:
        raise ValueError('Template peak and drop displacement anchors must increase')
    for j, key in enumerate(('x_max', 'y_max')):
        if not math.isfinite(float(cfg[key])) or float(cfg[key]) < xy[:,j].max():
            raise ValueError('Reference plot bounds must contain all points')
    return xy, cfg, peak_idx, drop_idx


def positive(value, name):
    if value is not None and (not math.isfinite(value) or value <= 0):
        raise ValueError(f'{name} must be positive and finite')
    return value


def model_curve(xy, cfg, peak_idx, drop_idx, *, peak_load=None,
                peak_displacement=None, fracture_displacement=None,
                x_max=None, y_max=None, scale_to_axes=False):
    """Scale an ordered trace; dual x anchors use continuous piecewise-linear x mapping."""
    for name, val in locals().copy().items():
        if name in ('peak_load','peak_displacement','fracture_displacement','x_max','y_max'):
            positive(val, name)
    p, d = xy[peak_idx].copy(), xy[drop_idx].copy()
    if scale_to_axes:
        if any(v is not None for v in (peak_load,peak_displacement,fracture_displacement)):
            raise ValueError('--scale-to-axes cannot be combined with physical target anchors')
        if x_max is None or y_max is None:
            raise ValueError('--scale-to-axes requires both --x-max and --y-max')
        out = xy * [x_max / cfg['x_max'], y_max / cfg['y_max']]
        method = 'normalized_axis_scaling'
    else:
        if all(v is None for v in (peak_load,peak_displacement,fracture_displacement)):
            raise ValueError('Supply at least one physical target or use --scale-to-axes')
        out = xy.copy()
        if peak_load is not None:
            out[:,1] *= peak_load/p[1]
        if peak_displacement is not None and fracture_displacement is not None:
            if peak_displacement >= fracture_displacement:
                raise ValueError('Peak displacement must precede fracture displacement')
            # Positive slopes, continuous at both anchors; retain final drop shape.
            x=xy[:,0]; s1=peak_displacement/p[0]
            s2=(fracture_displacement-peak_displacement)/(d[0]-p[0])
            out[:,0]=np.where(x<=p[0],x*s1,
                              np.where(x<=d[0],peak_displacement+(x-p[0])*s2,
                                       fracture_displacement+(x-d[0])*s2))
            method='two_anchor_piecewise_x_scaling'
        elif peak_displacement is not None:
            out[:,0] *= peak_displacement/p[0]
            method='uniform_template_scaling'
        elif fracture_displacement is not None:
            out[:,0] *= fracture_displacement/d[0]
            method='uniform_template_scaling'
        else:
            method='uniform_template_scaling'
    # Auto-fit using the original fractional margin, independent for each axis.
    # A tiny upward rounding margin avoids clipping from float serialization.
    limits=[]
    for j, override, key in [(0,x_max,'x_max'),(1,y_max,'y_max')]:
        maximum=float(out[:,j].max())
        if override is None:
            raw=maximum*float(cfg[key])/float(xy[:,j].max())
            step=10.0**(math.floor(math.log10(raw))-3)
            override=math.ceil(raw/step-1e-10)*step
        if override < maximum-1e-10*max(1,maximum):
            raise ValueError(f'{key}={override:g} would clip model maximum {maximum:g}')
        limits.append(float(override))
    if not np.isfinite(out).all() or not np.isfinite(limits).all():
        raise ValueError('Generated coordinates or bounds are nonfinite')
    return out, limits, method


def generate(template, reference_config, output, *, render_overrides=None, **targets):
    from digitize import render_chart
    xy, cfg, peak, drop = read_template(template, reference_config)
    out, (xmax,ymax), method = model_curve(xy,cfg,peak,drop,**targets)
    dest=Path(output)
    # Avoid mixing synthetic files with original reconstruction outputs.
    if dest.exists() and any(dest.iterdir()):
        raise ValueError('Output directory must be new or empty')
    dest.mkdir(parents=True,exist_ok=True)
    from studio.appearance import STYLE_KEYS, weights
    render_cfg={k:cfg[k] for k in STYLE_KEYS if k in cfg}
    if render_overrides:
        render_cfg.update({k:v for k,v in render_overrides.items() if k in STYLE_KEYS})
    render_cfg.update(weights(render_cfg))
    render_cfg.update({'x_max':xmax,'y_max':ymax,'data_kind':SYNTHETIC})
    with (dest/'points.csv').open('w', newline='', encoding='utf-8') as f:
        w=csv.writer(f); w.writerow(['displacement_mm','load_kN','provenance','point_index'])
        for i,(x,y) in enumerate(out):
            w.writerow([format(x,'.15g'),format(y,'.15g'),SYNTHETIC,i])
    render_chart(out,render_cfg,dest,synthetic=True)
    meta={'status':'illustrative_only_not_test_evidence','data_kind':SYNTHETIC,
          'notice':NOTICE,'method':method,'template_csv':str(template),
          'template_sha256':hashlib.sha256(Path(template).read_bytes()).hexdigest(),
          'reference_config_sha256':hashlib.sha256(Path(reference_config).read_bytes()).hexdigest(),
          'inputs':targets,'axes':{'x_max_mm':xmax,'y_max_kN':ymax},
          'template_anchors':{'peak_load_kN':float(xy[peak,1]),'peak_displacement_mm':float(xy[peak,0]),'fracture_onset_displacement_mm':float(xy[drop,0])},
          'model_anchors':{'peak_load_kN':float(out[peak,1]),'peak_displacement_mm':float(out[peak,0]),'fracture_onset_displacement_mm':float(out[drop,0]),'max_displacement_mm':float(out[:,0].max()),'fracture_onset_load_kN':float(out[drop,1])},
          'point_count':len(out),
          'limitations':['Shape inherited from an approximate digitized reference, including its uncertain segments.','Non-targeted features are modeled, not inferred from new measurements.','No material constitutive law, specimen properties, or measurement uncertainty has been established.','Do not substitute this chart for actual laboratory results.']}
    (dest/'generation.json').write_text(json.dumps(meta,indent=2,allow_nan=False),encoding='utf-8')
    (dest/'render_config.json').write_text(json.dumps(render_cfg,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(meta,indent=2,allow_nan=False))
    return meta
