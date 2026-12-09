"""Keyboard-only calibration, using image-pixel coordinates, no desktop GUI required."""
from __future__ import annotations
import copy
import numpy as np
from digitize import validate_config

STAGES=('Corners BL, BR, TR, TL','Initial rise (manual)','Main curve (increasing X)','Terminal drop (increasing image Y)','Optional tail')

class Calibration:
    def __init__(self,rgb,xmax,ymax):
        self.rgb=rgb; self.h,self.w=rgb.shape[:2]
        self.cursor=[int(self.w*.08),int(self.h*.94)]
        self.step=10; self.zoom=1; self.stage=0; self.groups=[[] for _ in STAGES]
        self.xmax=xmax; self.ymax=ymax; self.index=None
    @classmethod
    def from_config(cls,rgb,cfg):
        c=cls(rgb,cfg['x_max'],cfg['y_max'])
        segments=cfg['segments']
        if [s['mode'] for s in segments] not in (['manual','ridge_x','ridge_y'],['manual','ridge_x','ridge_y','manual']):
            raise ValueError('Existing calibration needs the standard initial/body/drop/optional tail structure')
        c.groups=copy.deepcopy([cfg['corners_px'],segments[0]['points'],segments[1]['points'][1:],segments[2]['points'][1:],segments[3]['points'][1:] if len(segments)==4 else []])
        c.select_point(1)
        return c
    def select_point(self,delta):
        g=self.groups[self.stage]
        if not g: self.index=None; return
        self.index=(self.index+delta)%len(g) if self.index is not None else 0
        self.cursor=[int(round(v)) for v in g[self.index]]
    def replace(self):
        g=self.groups[self.stage]
        if self.index is None or not 0<=self.index<len(g): raise ValueError('Select an existing point using P first')
        p=list(self.cursor)
        if self.stage in (2,3):
            axis=self.stage-2
            prev=g[self.index-1] if self.index else self.groups[self.stage-1][-1]
            if p[axis]<=prev[axis] or (self.index+1<len(g) and p[axis]>=g[self.index+1][axis]):
                raise ValueError('Replacement would violate ordered tracking coordinates')
        g[self.index]=p
    def previous(self):
        self.stage=max(0,self.stage-1); self.index=None
    def move(self,dx,dy):
        self.cursor=[min(self.w-1,max(0,self.cursor[0]+dx*self.step)),min(self.h-1,max(0,self.cursor[1]+dy*self.step))]
    def jump(self,x,y):
        if not 0<=x<self.w or not 0<=y<self.h: raise ValueError('Coordinate outside scan')
        self.cursor=[x,y]
    def add(self):
        g=self.groups[self.stage]; p=list(self.cursor)
        if self.stage==0 and len(g)==4: raise ValueError('Four corners already selected; N to advance')
        prev=g[-1] if g else (self.groups[self.stage-1][-1] if self.stage>=2 else None)
        if prev is not None and p==prev: raise ValueError('Duplicate point')
        if self.stage in (2,3):
            axis=self.stage-2
            if p[axis]<=prev[axis]: raise ValueError('Guide must increase strictly along tracking axis')
        g.append(p); self.index=len(g)-1
    def undo(self):
        g=self.groups[self.stage]
        if g: g.pop(); self.index=None
        elif self.stage>0: self.stage-=1; self.index=None
    def next(self):
        n=len(self.groups[self.stage]); minimum=(4,2,2,1,0)[self.stage]
        if n<minimum: raise ValueError(f'Need at least {minimum} selected points in this stage')
        if self.stage<4: self.stage+=1; self.index=None; return False
        return True
    def config(self):
        corners,initial,body,drop,tail=copy.deepcopy(self.groups)
        if len(corners)!=4 or len(initial)<2 or len(body)<2 or not drop: raise ValueError('Complete the four required stages first')
        segments=[dict(mode='manual',name='initial rise',points=initial),dict(mode='ridge_x',name='main curve',points=[initial[-1]]+body),dict(mode='ridge_y',name='terminal drop',points=[body[-1]]+drop)]
        if tail: segments.append(dict(mode='manual',name='terminal tail',points=[drop[-1]]+tail))
        cfg=dict(corners_px=corners,image_size_px=[self.w,self.h],x_max=self.xmax,y_max=self.ymax,segments=segments)
        validate_config(cfg,self.rgb.shape)
        for seg in segments:
            if seg['mode'] in ('ridge_x','ridge_y'):
                axis=0 if seg['mode']=='ridge_x' else 1
                if not np.all(np.diff(np.asarray(seg['points'],float)[:,axis])>0):
                    raise ValueError('Refined guide must increase strictly along its tracking axis')
        return cfg
