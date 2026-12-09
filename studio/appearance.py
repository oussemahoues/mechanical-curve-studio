"""Shared, validated appearance settings; independent of measurement geometry."""
from __future__ import annotations
import math

# UI key -> renderer key, default in points, minimum and maximum.
WEIGHTS = {
    'line': ('line_width', .85, .05, 5.),
    'axis': ('axis_width', .65, .05, 5.),
    'major_grid': ('major_grid_width', .55, 0., 5.),
    'minor_grid': ('minor_grid_width', .4, 0., 5.),
    'tick': ('tick_width', .8, 0., 5.),
}
STYLE = dict(title='Curve Load-Deformation', dpi='600', width='5.8', height='5.2', divisions='5',
             **{k: str(v[1]) for k,v in WEIGHTS.items()})
PRESETS = {
    'standard': {k:str(v[1]) for k,v in WEIGHTS.items()},
    'fine lab': dict(line='.25', axis='.25', major_grid='.20', minor_grid='.12', tick='.25'),
    'bold print': dict(line='1.50', axis='1.00', major_grid='.60', minor_grid='.30', tick='.8'),
}
STYLE_KEYS = ('title','x_label','y_label','figure_inches','dpi','axis_divisions',
              *(v[0] for v in WEIGHTS.values()))


def number(value, name, low=0, high=1e6):
    f=float(value)
    if not math.isfinite(f) or not low <= f <= high:
        raise ValueError(f'{name}: enter a finite value in [{low:g}, {high:g}]')
    return f


def weights(config):
    """Older configuration files use the original rendering defaults."""
    return {key:number(config.get(key,default),key,low,high)
            for key,default,low,high in WEIGHTS.values()}


def check_style(style):
    """Translate TUI fields into validated renderer settings."""
    cfg={'title':str(style['title']), 'dpi':int(number(style['dpi'],'DPI',72,1200)),
         'figure_inches':[number(style['width'],'Width',3,15),number(style['height'],'Height',3,15)],
         'axis_divisions':int(number(style['divisions'],'Axis divisions',2,10))}
    cfg.update(weights({spec[0]:style.get(k,spec[1]) for k,spec in WEIGHTS.items()}))
    if cfg['dpi']**2 * math.prod(cfg['figure_inches']) > 40_000_000:
        raise ValueError('PNG exceeds 40 megapixels: reduce figure dimensions or DPI')
    return cfg


def style_from_config(config, base=None):
    """Import appearance only from a saved style or an older chart config."""
    if not isinstance(config,dict): raise ValueError('Style JSON must contain an object')
    if 'style_schema' in config and config['style_schema'] != 1:
        raise ValueError('Unsupported style schema')
    style=dict(STYLE if base is None else base)
    for key,ui in [('title','title'),('dpi','dpi'),('axis_divisions','divisions')]:
        if key in config: style[ui]=str(config[key])
    if 'figure_inches' in config:
        width,height=config['figure_inches']; style.update(width=str(width),height=str(height))
    for ui,(key,*_) in WEIGHTS.items():
        if key in config: style[ui]=str(config[key])
    check_style(style)
    return style
