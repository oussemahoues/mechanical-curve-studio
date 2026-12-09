#!/usr/bin/env python3
"""Guided, scan-to-vector load-deformation reconstruction. Coordinates are image pixels.
Does not recover original machine measurements. See README for calibration and QA.
"""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.interpolate import PchipInterpolator
from scipy.signal import savgol_filter


def image_rgb(path):
    im = Image.open(path).convert('RGBA')
    bg = Image.new('RGBA', im.size, 'white')
    return np.asarray(Image.alpha_composite(bg, im).convert('RGB'))


def homography(corners, xmax, ymax):
    """Solve perspective correction: BL, BR, TR, TL -> physical units."""
    src = np.asarray(corners, dtype=float)
    if src.shape != (4, 2) or xmax <= 0 or ymax <= 0:
        raise ValueError('Four calibration corners and positive axis maxima required')
    dst = np.array([[0, 0], [xmax, 0], [xmax, ymax], [0, ymax]])
    # Normalize input coordinates for numerical conditioning.
    center = src.mean(axis=0)
    scale = np.sqrt(((src-center)**2).sum(axis=1)).mean()
    if scale <= 0:
        raise ValueError('Calibration corners coincide')
    norm = (src-center)/scale
    mat, rhs = [], []
    for (x, y), (u, v) in zip(norm, dst):
        mat.extend([[x,y,1,0,0,0,-u*x,-u*y], [0,0,0,x,y,1,-v*x,-v*y]])
        rhs.extend([u,v])
    h = np.append(np.linalg.solve(mat, rhs), 1).reshape(3,3)
    return h @ np.array([[1/scale,0,-center[0]/scale],[0,1/scale,-center[1]/scale],[0,0,1]])


def transform(points, h):
    p = np.column_stack((points, np.ones(len(points)))) @ h.T
    if np.any(np.abs(p[:,2]) < 1e-12):
        raise ValueError('Degenerate calibration transform')
    return p[:,:2]/p[:,2:]


def ridge_field(rgb):
    """Neutral ink ridge likelihood, removing slowly varying shading and long grid lines."""
    # A blue stamp may be dark in luminance but has a bright blue channel.
    # Chroma rejection prevents most stamp ink being mistaken for a neutral trace.
    a = rgb.astype(float)
    chroma = a.max(axis=2)-a.min(axis=2)
    gray = a.max(axis=2)
    raw = gaussian_filter(gray, 2.4)-gaussian_filter(gray, 0.48)
    raw -= np.median(raw, axis=1, keepdims=True)
    raw -= np.median(raw, axis=0, keepdims=True)
    raw *= np.exp(-np.maximum(chroma-10,0)/15)
    return raw


def sample(field, x, y):
    return map_coordinates(field, [y,x], order=1, mode='constant', cval=-100)


def trace_segment(field, seg):
    """Track a narrow ridge using guide-relative dynamic programming.

    Independent variable is either pixel x or pixel y. Guides are sparse,
    manually verified points, not an asserted ground-truth trace.
    """
    p = np.asarray(seg['points'], dtype=float)
    if len(p) < 2 or p.ndim != 2 or p.shape[1] != 2:
        raise ValueError('Each segment needs >=2 xy points')
    if seg['mode'] == 'manual':
        return p, ['estimated_manual']*len(p), np.full(len(p), np.nan), None
    mode = seg['mode']
    if mode not in ('ridge_x','ridge_y'):
        raise ValueError(f'Unknown mode: {mode}')
    ix = 0 if mode == 'ridge_x' else 1
    independent, dependent = p[:,ix], p[:,1-ix]
    if not np.all(np.diff(independent)>0):
        raise ValueError(f'{mode} guide coordinates must increase strictly')
    # PCHIP guide keeps shape without unconstrained cubic overshoot.
    u = np.linspace(independent[0], independent[-1], int(np.ceil(independent[-1]-independent[0]))+1)
    g = PchipInterpolator(independent, dependent)(u)
    band = float(seg.get('band_px', 7))
    step = float(seg.get('offset_step_px', .5))
    if not 0 < step <= 1 or not 1 <= band <= 50:
        raise ValueError('offset_step_px must be in (0,1], band_px in [1,50]')
    off = np.linspace(-band,band,2*int(np.ceil(band/step))+1)
    step = off[1]-off[0]
    vv = g[:,None]+off[None,:]
    uu = np.broadcast_to(u[:,None],vv.shape)
    x,y = (uu,vv) if ix==0 else (vv,uu)
    evidence = sample(field,x,y)
    # Clip exceptional ink: a grid intersection must not dominate an entire path.
    score = np.arcsinh(np.clip(evidence, -4, 80)/5) - float(seg.get('guide_weight',.35))*(off[None,:]/band)**2
    transition = float(seg.get('continuity_weight',.35))*((off[:,None]-off[None,:])/step)**2
    transition[np.abs(off[:,None]-off[None,:])>float(seg.get('max_offset_change_px',2))] = np.inf
    # Softly anchor endpoints to prevent discontinuities between segments.
    endpoint = float(seg.get('endpoint_weight',2.0))*(off/band)**2
    dp = score[0]-endpoint
    back = np.zeros(score.shape,dtype=np.int16)
    for i in range(1,len(u)):
        cand = dp[:,None]-transition
        back[i] = np.argmax(cand,axis=0)
        dp = score[i]+np.max(cand,axis=0)
    k = np.empty(len(u),dtype=int)
    k[-1]=np.argmax(dp-endpoint)
    for i in range(len(u)-1,0,-1):
        k[i-1]=back[i,k[i]]
    raw_v = g+off[k]
    # Local parabolic refinement, with conservative cap when the ridge is flat.
    ii=np.arange(len(u)); km=np.maximum(k-1,0); kp=np.minimum(k+1,len(off)-1)
    l,c,r=evidence[ii,km],evidence[ii,k],evidence[ii,kp]
    denom=l-2*c+r
    delta=np.zeros(len(u)); ok=(k>0)&(k<len(off)-1)&(denom < -0.05)
    delta[ok]=np.clip(.5*(l[ok]-r[ok])/denom[ok],-.5,.5)*step
    raw_v+=delta
    # Gentle local smoothing only. Manual/transition segments are not fitted.
    w=int(seg.get('smooth_window_px',13)); w=max(3,w|1); w=min(w, len(u) if len(u)%2 else len(u)-1)
    v=savgol_filter(raw_v,w,min(2,w-1),mode='interp') if w>=3 else raw_v.copy()
    # Join exactly to user-reviewed endpoints; taper correction over up to 8 px.
    taper=np.maximum(0,1-np.arange(len(u))/8)
    v+= (dependent[0]-v[0])*taper
    v+= (dependent[-1]-v[-1])*taper[::-1]
    x,y=(u,v) if ix==0 else (v,u)
    pts=np.column_stack([x,y]); ev=sample(field,x,y)
    cutoff=float(seg.get('weak_evidence_threshold',.7))
    labels=np.where(ev>=cutoff,'ridge_tracked_smoothed','weak_evidence_guided').astype(object)
    labels[(k==0)|(k==len(off)-1)]='search_band_edge'
    labels[[0,-1]]='guide_endpoint'
    errors=np.abs(v-raw_v)
    metrics={'points':len(u),'weak_points':int(np.count_nonzero(ev<cutoff)),
             'smoothing_p95_px':float(np.percentile(errors,95)),
             'max_smoothing_delta_px':float(errors.max()),
             'band_edge_points':int(np.count_nonzero((k==0)|(k==len(off)-1))),
             'median_ridge_contrast':float(np.median(ev))}
    return pts,labels.tolist(),ev,metrics


def validate_config(cfg, shape):
    corners=np.asarray(cfg['corners_px'],float)
    if corners.shape!=(4,2) or not np.isfinite(corners).all(): raise ValueError('Invalid corners')
    if len(cfg.get('segments',[]))<1: raise ValueError('At least one segment is required')
    if cfg.get('image_size_px') and tuple(cfg['image_size_px']) != (shape[1],shape[0]):
        raise ValueError('Image dimensions differ from saved calibration; recalibrate')
    # Reject self-intersecting/incorrectly ordered corners and out-of-image guides.
    d=np.roll(corners,-1,axis=0)-corners
    cross=d[:,0]*np.roll(d[:,1],-1)-d[:,1]*np.roll(d[:,0],-1)
    if not np.all(cross<0): raise ValueError('Corners must be convex in BL, BR, TR, TL order')
    for p in [corners]+[np.asarray(s['points'],float) for s in cfg['segments']]:
        if not np.isfinite(p).all() or np.any(p<0) or np.any(p[:,0]>=shape[1]) or np.any(p[:,1]>=shape[0]):
            raise ValueError('Calibration or guide point outside source image')
    for a,b in zip(cfg['segments'],cfg['segments'][1:]):
        if not np.allclose(a['points'][-1],b['points'][0],atol=1e-6):
            raise ValueError('Adjacent segments must share the same endpoint')


def reconstruct(rgb,cfg):
    validate_config(cfg,rgb.shape)
    H=homography(cfg['corners_px'],float(cfg['x_max']),float(cfg['y_max']))
    f=ridge_field(rgb)
    points,labels,contrast,metrics=[],[],[],[]
    for i,s in enumerate(cfg['segments']):
        p,l,e,m=trace_segment(f,s)
        if i: p,l,e=p[1:],l[1:],e[1:]
        points.extend(p); labels.extend(l); contrast.extend(e)
        metrics.append({'segment':i,'mode':s['mode'],'name':s.get('name',f'segment {i+1}'),**(m or {'manual_points':len(p)})})
    p=np.array(points); xy=transform(p,H)
    return p,xy,labels,np.asarray(contrast),metrics


def render_chart(xy,cfg,out,synthetic=False):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import AutoMinorLocator
    from xml.etree import ElementTree as ET
    from synthesize import SYNTHETIC
    from studio.appearance import weights
    line_styles=weights(cfg)
    synthetic=synthetic or cfg.get('data_kind') == SYNTHETIC
    practice=cfg.get('source_kind')=='synthetic_practice_fixture'
    caption='Template-generated curve (not measured data)' if synthetic else ('Synthetic practice reconstruction (not measured data)' if practice else 'Digitized reconstruction from source scan')
    desc=('Synthetic template-scaled illustrative load-deformation curve, not measured test data.' if synthetic else 'Approximate digitized reconstruction of load in kN against displacement in mm; consult original scan for authoritative data.')
    if practice and not synthetic: desc='Digitized reconstruction of an independently generated synthetic practice chart; not measured test data.'
    title=cfg.get('title','Load-deformation curve')
    # SVG fonttype none preserves editable text rather than outlining glyphs.
    with matplotlib.rc_context({'font.family':'DejaVu Sans','svg.fonttype':'none','path.simplify':False,'font.size':9,'axes.linewidth':line_styles['axis_width']}):
        fig,ax=plt.subplots(figsize=tuple(cfg.get('figure_inches',[5.8,5.2])),layout='constrained')
        trace,=ax.plot(xy[:,0],xy[:,1],color='#171717',linewidth=line_styles['line_width'],solid_joinstyle='round',solid_capstyle='round')
        trace.set_gid('curve_trace')
        for side,spine in ax.spines.items():
            spine.set_linewidth(line_styles['axis_width']); spine.set_gid('plot_axis_'+side)
        ax.set_xlim(0,cfg['x_max']); ax.set_ylim(0,cfg['y_max'])
        divisions=int(cfg.get('axis_divisions',5))
        if not 2 <= divisions <= 10: raise ValueError('axis_divisions must be in [2,10]')
        xt=np.linspace(0,cfg['x_max'],divisions+1); yt=np.linspace(0,cfg['y_max'],divisions+1)
        def ticks(values, key):
            if not synthetic and key in cfg and len(cfg[key]) == len(values):
                return cfg[key]
            # Preserve non-integer axis maxima and distinct labels at small scales.
            if synthetic:
                return [format(float(v),'.6g') for v in values]
            return [f'{v:.2f}' for v in values]
        ax.set_xticks(xt,ticks(xt,'x_tick_labels')); ax.set_yticks(yt,ticks(yt,'y_tick_labels'))
        ax.xaxis.set_minor_locator(AutoMinorLocator(2)); ax.yaxis.set_minor_locator(AutoMinorLocator(2))
        for level,color in [('major','#b9b9b9'),('minor','#dedede')]:
            lw=line_styles[level+'_grid_width']
            if lw>0: ax.grid(True,which=level,color=color,linewidth=lw)
            else: ax.grid(False,which=level)
        ax.set_axisbelow(True); ax.set_xlabel(cfg.get('x_label','Displacement (mm)')); ax.set_ylabel(cfg.get('y_label','Load (kN)'))
        ax.set_title(title,fontsize=11,pad=10)
        ax.tick_params(which='major',length=3 if line_styles['tick_width']>0 else 0,width=line_styles['tick_width']); ax.tick_params(which='minor',length=0)
        ax.text(.5,-.17,caption,transform=ax.transAxes,ha='center',va='top',fontsize=7,color='#555555')
        # Ensure source provenance caption is not clipped.
        fig.savefig(out/'curve.svg',format='svg',bbox_inches='tight',metadata={'Title':title,'Description':desc})
        fig.savefig(out/'curve.png',dpi=int(cfg.get('dpi',600)),bbox_inches='tight',facecolor='white')
        plt.close(fig)
    # Add accessible top-level title/desc without rewriting native SVG elements.
    path=out/'curve.svg'; data=path.read_text(encoding='utf-8')
    import html,re
    data=re.sub(r'(<svg\b[^>]*>)',lambda m:m.group(1)+'\n <title>'+html.escape(title)+'</title>\n <desc>'+html.escape(desc)+'</desc>',data,count=1)
    path.write_text(data,encoding='utf-8'); ET.parse(path)


def save_overlay(rgb,p,labels,out):
    import matplotlib.pyplot as plt
    height,width=rgb.shape[:2]
    fig=plt.figure(figsize=(width/120,height/120),dpi=120)
    ax=fig.add_axes([0,0,1,1]); ax.imshow(rgb)
    ax.plot(p[:,0],p[:,1],color='#df2020',linewidth=.7,alpha=.9)
    weak=np.array([l in ('weak_evidence_guided','estimated_manual','guide_endpoint','search_band_edge') for l in labels])
    ax.scatter(p[weak,0],p[weak,1],color='#f0a500',s=2,linewidths=0)
    ax.set_xlim(-.5,width-.5); ax.set_ylim(height-.5,-.5); ax.axis('off')
    fig.savefig(out/'overlay.png',dpi=120); plt.close(fig)


def identify_source_kind(image, cfg):
    """Retain practice-fixture provenance when the identical image is recalibrated."""
    import hashlib
    from studio.runtime import examples_root
    image_digest=hashlib.sha256(Path(image).read_bytes()).digest()
    for candidate in examples_root().glob('scan_*.webp'):
        if hashlib.sha256(candidate.read_bytes()).digest()==image_digest:
            return 'synthetic_practice_fixture'
    return cfg.get('source_kind','source_scan')


def digitize(image,config,output):
    rgb=image_rgb(image); cfg=json.loads(Path(config).read_text(encoding='utf-8'))
    cfg['source_kind']=identify_source_kind(image,cfg)
    out=Path(output); out.mkdir(parents=True,exist_ok=True)
    p,xy,labels,contrast,metrics=reconstruct(rgb,cfg)
    with (out/'points.csv').open('w',newline='',encoding='utf-8') as fh:
        wr=csv.writer(fh); wr.writerow(['pixel_x','pixel_y','displacement_mm','load_kN','provenance','ridge_contrast','source_kind'])
        for (px,py),(x,y),label,c in zip(p,xy,labels,contrast):
            wr.writerow([f'{px:.4f}',f'{py:.4f}',f'{x:.5f}',f'{y:.5f}',label,'' if not np.isfinite(c) else f'{c:.4f}',cfg.get('source_kind','source_scan')])
    render_chart(xy,cfg,out); save_overlay(rgb,p,labels,out)
    peak=int(np.argmax(xy[:,1])); data={'source':str(image),'source_sha256':__import__('hashlib').sha256(Path(image).read_bytes()).hexdigest(),'config':str(config),'status':'review_required','points':len(p),'estimated_peak_kN':float(xy[peak,1]),'estimated_peak_displacement_mm':float(xy[peak,0]),'segments':metrics,
        'warnings':['Digitized reconstruction, not original test-machine data.','Manual segments and guide endpoints are estimated. Weak-evidence and search-band-edge points require visual review.','Smoothing deviation compares against the tracked ridge, not source truth.','Check overlay for tracking errors, grid/stamp interference and endpoint placement.']}
    data['source_kind']=cfg.get('source_kind','source_scan')
    if data['source_kind']=='synthetic_practice_fixture': data['warnings'].insert(0,'Synthetic practice input: not measured test data.')
    (out/'quality.json').write_text(json.dumps(data,indent=2),encoding='utf-8'); (out/'calibration.json').write_text(json.dumps(cfg,indent=2),encoding='utf-8')
    print(json.dumps(data,indent=2)); return data


def calibrate(image,output,xmax,ymax):
    import matplotlib.pyplot as plt
    rgb=image_rgb(image); fig,ax=plt.subplots(figsize=(10,9)); ax.imshow(rgb); ax.set_axis_off()
    def click(title,n=-1):
        ax.set_title(title); fig.canvas.draw_idle(); pts=plt.ginput(n=n,timeout=0,show_clicks=True)
        if (n>0 and len(pts)!=n) or len(pts)<2: raise ValueError('Not enough selected points')
        ax.plot(*np.array(pts).T,'o-',ms=2,lw=.7); return [list(p) for p in pts]
    corners=click('Click plot corners: bottom-left, bottom-right, top-right, top-left',4)
    # User clicks an initial polyline up to the beginning of the smooth curve.
    initial=click('Initial rise: click ordered points, including origin and first body point. Enter when done.')
    body=[initial[-1]]+click('Body: click 6-15 further guide points in increasing x, ending at drop onset. Enter when done.')
    drop=[body[-1]]+click('Drop: click >=2 further guide points in increasing image y, ending near baseline. Enter when done.')
    ax.set_title('Optional terminal tail: click next points; Enter immediately to skip'); fig.canvas.draw_idle()
    tail=[list(p) for p in plt.ginput(n=-1,timeout=0,show_clicks=True)]; plt.close(fig)
    segs=[{'mode':'manual','name':'initial rise','points':initial},{'mode':'ridge_x','name':'body','points':body,'band_px':7},{'mode':'ridge_y','name':'terminal drop','points':drop,'band_px':3}]
    if tail: segs.append({'mode':'manual','name':'terminal tail','points':[drop[-1]]+tail})
    cfg={'image_size_px':[rgb.shape[1],rgb.shape[0]],'corners_px':corners,'x_max':xmax,'y_max':ymax,'segments':segs}
    validate_config(cfg,rgb.shape); Path(output).write_text(json.dumps(cfg,indent=2),encoding='utf-8'); print(f'Saved {output}')


def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest='command',required=True)
    a=sub.add_parser('digitize'); a.add_argument('image'); a.add_argument('--config',required=True); a.add_argument('--out',required=True)
    b=sub.add_parser('calibrate'); b.add_argument('image'); b.add_argument('--x-max',type=float,required=True); b.add_argument('--y-max',type=float,required=True); b.add_argument('--out',required=True)
    c=sub.add_parser('render'); c.add_argument('csv'); c.add_argument('--config',required=True); c.add_argument('--out',required=True)
    g=sub.add_parser('generate',help='Generate explicitly illustrative template-scaled curve, never measured data')
    g.add_argument('--template',required=True); g.add_argument('--reference-config',required=True); g.add_argument('--out',required=True)
    g.add_argument('--peak-load',type=float,help='Target maximum load in kN')
    g.add_argument('--peak-displacement',type=float,help='Target displacement at maximum load in mm')
    g.add_argument('--fracture-displacement',type=float,help='Target displacement at start of terminal drop in mm')
    g.add_argument('--x-max',type=float,help='Horizontal axis maximum in mm')
    g.add_argument('--y-max',type=float,help='Vertical axis maximum in kN')
    g.add_argument('--scale-to-axes',action='store_true',help='Scale shape to both new axis maxima instead of physical anchors')
    args=parser.parse_args()
    if args.command=='calibrate': calibrate(args.image,args.out,args.x_max,args.y_max)
    else:
        matplotlib.use('Agg')
        if args.command=='digitize': digitize(args.image,args.config,args.out)
        elif args.command=='generate':
            from synthesize import generate
            try:
                generate(args.template,args.reference_config,args.out,peak_load=args.peak_load,peak_displacement=args.peak_displacement,fracture_displacement=args.fracture_displacement,x_max=args.x_max,y_max=args.y_max,scale_to_axes=args.scale_to_axes)
            except ValueError as e:
                parser.error(str(e))
        else:
            from synthesize import SYNTHETIC
            with open(args.csv,newline='',encoding='utf-8') as f:
                rows=list(csv.DictReader(f))
            xy=np.array([[float(r['displacement_mm']),float(r['load_kN'])] for r in rows])
            synthetic=any(r.get('provenance')==SYNTHETIC for r in rows)
            cfg=json.loads(Path(args.config).read_text(encoding='utf-8'))
            if any(r.get('source_kind')=='synthetic_practice_fixture' for r in rows): cfg['source_kind']='synthetic_practice_fixture'
            if synthetic or cfg.get('data_kind')==SYNTHETIC:
                if np.any(xy<0) or xy[:,0].max()>cfg['x_max']+1e-9 or xy[:,1].max()>cfg['y_max']+1e-9:
                    parser.error('Render limits would clip synthetic coordinates')
            out=Path(args.out); out.mkdir(parents=True,exist_ok=True); render_chart(xy,cfg,out,synthetic=synthetic)

if __name__=='__main__': main()
