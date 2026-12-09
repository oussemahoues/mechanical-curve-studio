"""UI-independent workspace state and export operations."""
from __future__ import annotations
import contextlib
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import tempfile
from dataclasses import dataclass
import numpy as np
import matplotlib
matplotlib.use('Agg')
from digitize import image_rgb, reconstruct, digitize, validate_config, identify_source_kind
from synthesize import read_template, model_curve, generate, NOTICE

from .runtime import app_root, examples_root, work_root
from .appearance import STYLE, PRESETS, check_style, number, style_from_config

ROOT = app_root()
EX = examples_root()

def path(v):
    return Path(v).expanduser().resolve()

def load_json(p):
    return json.loads(path(p).read_text(encoding='utf-8'))

def optional(v, name):
    if not str(v).strip() or str(v).lower() == 'auto':
        return None
    return number(v, name, 1e-9)

@dataclass
class Preview:
    xy: np.ndarray
    limits: tuple[float, float]
    summary: list[str]
    pixels: np.ndarray | None = None
    labels: list | None = None
    rgb: np.ndarray | None = None

class Workspaces:
    def __init__(self):
        self.d = dict(scan=str(EX/'scan_1.webp'), config=str(EX/'curve_1.json'), xmax='40.0', ymax='160.0',
                      band='7', drop_band='3', smooth='15', drop_smooth='31',
                      output=str(work_root()/'output'/'digitized_01'))
        self.g = dict(template=str(EX/'result_1/points.csv'), config=str(EX/'curve_1.json'), mode='anchors',
                      load='165', peak='22', fracture='38', xmax='', ymax='',
                      output=str(work_root()/'output'/'model_01'))
        self.style = dict(STYLE)
        self.custom = None
        self.preview = {'digitize':None,'generate':None}
        self._template_cache = None
        self.tensile_context = None

    def set_style(self,key,value):
        candidate=dict(self.style, **{key:value})
        check_style(candidate)
        self.style=candidate

    def apply_preset(self,name):
        candidate=dict(self.style, **PRESETS[name])
        check_style(candidate)
        self.style=candidate

    def save_style(self,dest):
        cfg={'style_schema':1, **check_style(self.style)}
        dest=path(dest); dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('x',encoding='utf-8') as f: json.dump(cfg,f,indent=2,allow_nan=False)
        return dest

    def load_style(self,source):
        self.style=style_from_config(load_json(source),self.style)
        return self.style

    def appearance_preview(self,mode):
        # The style pane never scales or changes numerical coordinates.
        from digitize import render_chart
        from synthesize import SYNTHETIC
        p=self.preview[mode] if self.preview[mode] is not None else self.refresh(mode)
        cfg={'x_max':p.limits[0], 'y_max':p.limits[1], **check_style(self.style)}
        if mode=='digitize': cfg=self.digit_config()
        else:
            _,reference,_,_=self.template()
            cfg.update({k:reference[k] for k in ('x_label','y_label') if k in reference})
            cfg['data_kind']=SYNTHETIC
        # Separate preview files, not report exports; no overwrite.
        dest=Path(tempfile.mkdtemp(prefix='curve-studio-style-'))
        try:
            render_chart(p.xy,cfg,dest,synthetic=mode=='generate')
        except Exception:
            shutil.rmtree(dest,ignore_errors=True); raise
        return dest

    def example(self, n, mode):
        cfg = load_json(EX/f'curve_{n}.json')
        if mode == 'digitize':
            self.custom = None
            self.d.update(scan=str(EX/f'scan_{n}.webp'), config=str(EX/f'curve_{n}.json'), xmax=str(cfg['x_max']), ymax=str(cfg['y_max']))
            self.apply_calibration_fields(cfg)
            self.d['output'] = str(work_root()/'output'/f'digitized_{n:02}')
        else:
            self.g.update(template=str(EX/f'result_{n}/points.csv'),config=str(EX/f'curve_{n}.json'))
            self._template_cache=None
        self.preview[mode]=None

    def apply_calibration_fields(self,cfg):
        self.d.update(xmax=str(cfg['x_max']), ymax=str(cfg['y_max']))
        for seg in cfg['segments']:
            if seg['mode']=='ridge_x': self.d.update(band=str(seg.get('band_px',7)),smooth=str(seg.get('smooth_window_px',13)))
            if seg['mode']=='ridge_y': self.d.update(drop_band=str(seg.get('band_px',3)),drop_smooth=str(seg.get('smooth_window_px',13)))

    def import_config(self, p):
        cfg=load_json(p)
        validate_config(cfg,image_rgb(path(self.d['scan'])).shape)
        self.d['config']=str(path(p)); self.custom=None
        self.apply_calibration_fields(cfg); self.preview['digitize']=None

    def digit_config(self):
        cfg=copy.deepcopy(self.custom if self.custom is not None else load_json(self.d['config']))
        # Recognize bundled synthetic input even after manual recalibration.
        scan_path=path(self.d['scan'])
        if scan_path.is_file():
            cfg['source_kind']=identify_source_kind(scan_path,cfg)
        limits=[number(self.d[k],k,1e-9) for k in ('xmax','ymax')]
        style=check_style(self.style)
        if limits != [cfg['x_max'],cfg['y_max']] or style['axis_divisions'] != 5:
            cfg.pop('x_tick_labels',None); cfg.pop('y_tick_labels',None)
        cfg.update(x_max=limits[0],y_max=limits[1],**style)
        for seg in cfg['segments']:
            if seg['mode'] in ('ridge_x','ridge_y'):
                a,b=('band','smooth') if seg['mode']=='ridge_x' else ('drop_band','drop_smooth')
                seg.update(band_px=number(self.d[a],a,1,25), smooth_window_px=int(number(self.d[b],b,3,101)))
        return cfg

    def gen_targets(self):
        g=self.g
        v={k:optional(g[a],k) for k,a in [('x_max','xmax'),('y_max','ymax')]}
        if g['mode']=='axes':
            v['scale_to_axes']=True
        elif g['mode']=='anchors':
            v.update({k:optional(g[a],k) for k,a in [('peak_load','load'),('peak_displacement','peak'),('fracture_displacement','fracture')]})
        else: raise ValueError('Mode must be anchors or axes')
        return v

    def template(self):
        a,b=path(self.g['template']),path(self.g['config'])
        key=(a,b,a.stat().st_mtime_ns,b.stat().st_mtime_ns)
        if self._template_cache is None or self._template_cache[0]!=key:
            self._template_cache=(key,read_template(a,b))
        return self._template_cache[1]

    def refresh(self, mode):
        self.preview[mode]=None
        if mode=='generate':
            xy,cfg,p,d=self.template()
            a,lim,method=model_curve(xy,cfg,p,d,**self.gen_targets())
            check_style(self.style)
            result=Preview(a,tuple(lim),[NOTICE,f'Peak: {a[p,1]:.3f} kN at {a[p,0]:.3f} mm',f'Fracture onset: {a[d,0]:.3f} mm / {a[d,1]:.3f} kN',f'Points: {len(a)} | {method}'])
        else:
            cfg=self.digit_config(); rgb=image_rgb(path(self.d['scan']))
            p,a,labels,contrast,m=reconstruct(rgb,cfg)
            k=int(np.argmax(a[:,1])); weak=sum(l in ('weak_evidence_guided','search_band_edge','estimated_manual','guide_endpoint') for l in labels)
            result=Preview(a,(cfg['x_max'],cfg['y_max']),['DIGITIZED - REVIEW REQUIRED',f'Peak estimate: {a[k,1]:.3f} kN at {a[k,0]:.3f} mm',f'Points: {len(a)} | flagged: {weak}',f'Search-band edge hits: {sum(s.get("band_edge_points",0) for s in m)}', 'Check full-resolution overlay before use.'],p,labels,rgb)
        self.preview[mode]=result
        return result

    def save_calibration(self, dest):
        cfg=self.digit_config(); validate_config(cfg,image_rgb(path(self.d['scan'])).shape)
        dest=path(dest); dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('x',encoding='utf-8') as f: json.dump(cfg,f,indent=2,allow_nan=False)
        self.d['config']=str(dest); self.custom=None
        return dest

    def export(self,mode):
        # Validate fresh from current files and settings, then publish as a new folder.
        self.refresh(mode)
        dest=path((self.d if mode=='digitize' else self.g)['output'])
        if dest.exists(): raise ValueError('Export folder already exists; choose a new path (no overwrite).')
        dest.parent.mkdir(parents=True,exist_ok=True)
        tmp=Path(tempfile.mkdtemp(prefix='.curve-',dir=dest.parent))
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                if mode=='digitize':
                    conf=tmp/'calibration.json'; conf.write_text(json.dumps(self.digit_config(),indent=2),encoding='utf-8')
                    digitize(path(self.d['scan']),conf,tmp)
                    # Ensure metadata refers to the final, persistent calibration.
                    quality=load_json(tmp/'quality.json'); quality['config']='calibration.json'
                    (tmp/'quality.json').write_text(json.dumps(quality,indent=2),encoding='utf-8')
                else:
                    generate(path(self.g['template']),path(self.g['config']),tmp,render_overrides=check_style(self.style),**self.gen_targets())
                    if self.tensile_context is not None:
                        m=load_json(tmp/'generation.json')
                        m['tensile_scenario_context']=copy.deepcopy(self.tensile_context)
                        m['tensile_scenario_context']['applied_model_peak_kN']=m['model_anchors']['peak_load_kN']
                        (tmp/'generation.json').write_text(json.dumps(m,indent=2,allow_nan=False),encoding='utf-8')
            if dest.exists(): raise ValueError('Export folder appeared during generation; nothing overwritten.')
            tmp.rename(dest)
        finally:
            if tmp.exists(): shutil.rmtree(tmp)
        return dest
