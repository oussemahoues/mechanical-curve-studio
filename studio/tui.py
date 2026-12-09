"""Full-screen keyboard TUI. Prompt-toolkit supports Windows and POSIX terminals."""
from __future__ import annotations
import argparse
import json
import math
import os
import sys
from pathlib import Path
from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.completion import PathCompleter
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, HSplit, Window, ConditionalContainer
from prompt_toolkit.layout.controls import FormattedTextControl, BufferControl
from prompt_toolkit.styles import Style
from .core import Workspaces, number, path, image_rgb
from .appearance import PRESETS
from .runtime import work_root
from . import __version__
from .calibration import Calibration, STAGES
from .preview import chart, scan_view
from .theme import terminal_style

# label, field key, increment, min, max, help. None increments indicate text paths.
D_FIELDS=[('Source scan','scan',None,0,0,'PNG / JPEG / WebP; select a matching calibration or create one.'),('Calibration JSON','config',None,0,0,'Enter an existing calibration path. F8 creates a new one.'),('X max (mm)','xmax',.1,.001,1e6,'Read the rightmost axis value from the actual source.'),('Y max (kN)','ymax',.5,.001,1e6,'Read the uppermost axis value from the actual source.'),('Body search (px)','band',1,1,25,'Width on each side of the main guide.'),('Drop search (px)','drop_band',1,1,25,'Width on each side of the terminal drop guide.'),('Body smooth (px)','smooth',2,3,101,'Odd Savitzky-Golay window; larger values may erase details.'),('Drop smooth (px)','drop_smooth',2,3,101,'Odd smoothing window for terminal drop.'),('Export folder','output',None,0,0,'Must not already exist. F6 exports with QA metadata.')]
G_FIELDS=[('Template CSV','template',None,0,0,'Use a digitized CSV paired with its source calibration, never a generated CSV.'),('Reference JSON','config',None,0,0,'Calibration corresponding to the template CSV.'),('Scaling mode','mode','toggle',0,0,'anchors = physical targets; axes = proportional shape scaling.'),('Peak load (kN)','load',.5,.001,1e6,'Optional in anchors mode. Blank retains reference load.'),('Peak disp. (mm)','peak',.1,.001,1e6,'Optional in anchors mode. Blank retains or proportionally scales X.'),('Fracture (mm)','fracture',.1,.001,1e6,'Optional: onset of terminal drop, not maximum tail displacement.'),('X max (mm)','xmax',.1,.001,1e6,'Blank = automatic in anchors mode; required in axes mode.'),('Y max (kN)','ymax',.5,.001,1e6,'Blank = automatic in anchors mode; required in axes mode.'),('Export folder','output',None,0,0,'Must not exist. F6 exports labeled simulated curves.')]
S_FIELDS=[
 ('Curve weight (pt)','line',.05,.05,5,'Visible data trace; points, not pixels.'),
 ('Axis weight (pt)','axis',.05,.05,5,'All four plot borders.'),
 ('Major grid (pt)','major_grid',.05,0,5,'Major gridline weight; 0 hides major grid.'),
 ('Minor grid (pt)','minor_grid',.05,0,5,'Minor gridline weight; 0 hides minor grid.'),
 ('Tick weight (pt)','tick',.05,0,5,'Major tick marks; 0 hides marks, not labels.'),
 ('Axis divisions','divisions',1,2,10,'Number of equal major divisions on each axis.'),
 ('Chart title','title',None,0,0,'Title only; source/model provenance caption remains.'),
 ('Width (in)','width',.1,3,15,'Figure width in inches.'),
 ('Height (in)','height',.1,3,15,'Figure height in inches.'),
 ('DPI','dpi',50,72,1200,'PNG resolution. SVG stays vector.')]


HELP=[
 'WORKFLOW', 'F1 Digitize: load scan and matching calibration. F8 opens keyboard calibration.',
 'F2 Create: select an original digitized template. Edit targets and axis ranges.',
 'F3 Appearance: independent curve, border, tick, major/minor grid weights.',
 'In F3: 1 Standard / 2 Fine lab / 3 Bold print. 0 grid or ticks hides those marks.',
 'S saves a style JSON, L loads it, P renders a full-resolution style preview.',
 'Style applies to both modes. Esc returns to the active numerical workspace.',
 'F4 Review: switch between chart and source-overlay preview (digitization).',
 'F5 Preview: rerun extraction or recompute model. F6 Export to a new folder.',
 'F7 Save calibration to a new JSON. F8 Calibrate from source pixels.',
 'E in Digitize refines an existing calibration (P selects point; R replaces; B previous stage).',
 'F9 Help. F10 or Ctrl+C Quit. Esc cancels an edit, calibration or help.',
 '', 'CONTROLS', 'Up/Down or Tab/Shift-Tab selects a field. Left/Right turns a numeric dial.',
 'Enter edits a field directly; Enter commits, Esc cancels. Blank = auto/retain where noted.',
 'For path fields, Tab completes filesystem paths; Ctrl+U clears the edit buffer.',
 '1 / 2 loads a bundled scan/calibration pair or reference template.',
 'T copies the most recent digitization export into the creation template fields.',
 'Calibration: arrows move cursor; [ / ] changes pixel step; - / + changes zoom.',
 'Enter marks a point. J jumps to exact pixel X,Y. U undoes. N advances a stage.',
 'Calibrate axes and guide segments; zoom to verify fine points. Esc cancels.',
 '', 'PROVENANCE', 'Digitization is approximate; inspect full-resolution overlay.png and quality.json.',
 'Creation is illustrative only. Synthetic labels are embedded in all exports.',
 'The terminal preview is coarse, not a substitute for full-resolution inspection.',
 'Use the PNG/SVG files for visual QA and the original report as measurement evidence.'
]

class Studio:
    def __init__(self, input=None, output=None, workspace=None, ascii_only=False):
        self.ascii_only=ascii_only; self.ws=workspace or Workspaces(); self.page='digitize'; self.last_mode='digitize'
        self.selected=0; self.status='Ready. Choose a workspace, or press F5 to preview the bundled example.'
        self.error=False; self.cal=None; self.overlay=False; self.last_digitized=None
        self.edit=None; self.busy=False; self.help_offset=0
        self.kb=KeyBindings(); self.main_control=FormattedTextControl(self.screen,focusable=True,show_cursor=False)
        self.buffer=Buffer(multiline=False); self.editor_control=BufferControl(buffer=self.buffer)
        self.main_window=Window(self.main_control,wrap_lines=False,always_hide_cursor=True)
        self.input_row=ConditionalContainer(HSplit([Window(FormattedTextControl(lambda:[('class:accent',self.edit[0] if self.edit else '')]),height=1),Window(self.editor_control,height=1,style='class:input')]),filter=Condition(lambda:self.edit is not None))
        self.layout=Layout(HSplit([self.main_window,self.input_row]),focused_element=self.main_window)
        self.bind()
        kwargs={}
        if input is not None: kwargs['input']=input
        if output is not None: kwargs['output']=output
        self.app=Application(layout=self.layout,key_bindings=self.kb,full_screen=True,mouse_support=False,style=terminal_style(),**kwargs)

    def fields(self):
        if self.page=='digitize': return D_FIELDS,self.ws.d
        if self.page=='generate': return [f for f in G_FIELDS if self.ws.g['mode']!='axes' or f[1] not in ('load','peak','fracture')],self.ws.g
        return S_FIELDS,self.ws.style

    def say(self,msg,error=False): self.status=str(msg); self.error=error
    def guard(self,fn):
        try: fn()
        except Exception as e: self.say(f'{type(e).__name__}: {e}',True)
        self.app.invalidate()

    def switch(self,page):
        self.page=page; self.selected=0; self.overlay=False
        if page in ('digitize','generate'): self.last_mode=page
        self.say('Shared appearance settings. 1/2/3 presets, S save, L load, P full preview.' if page=='style' else 'Ready. Enter edits; left/right adjusts numeric values.')
        if page=='generate': self.refresh(auto=True)

    def refresh(self,auto=False):
        mode=self.last_mode
        if mode not in ('digitize','generate'): return
        try:
            self.ws.refresh(mode); self.say('Preview refreshed. Export with F6; inspect QA before report use.')
        except Exception as e:
            self.say(f'{type(e).__name__}: {e}',True)

    def changed(self,key):
        mode=self.last_mode
        if self.page=='digitize' and key=='scan': self.ws.custom=None
        if key!='output':
            if self.page=='style':
                self.say('Appearance updated for both workspaces. P renders actual line weights.')
                return
            else: self.ws.preview[mode]=None
            if mode=='generate': self.refresh(auto=True)
            else: self.say('Settings changed. F5 recomputes the digitization.')
        else: self.say('Export folder updated.')

    def set_field(self,key,value):
        fields,vals=self.fields()
        if key=='mode':
            if value not in ('anchors','axes'): raise ValueError('Enter anchors or axes')
            vals[key]=value
            if value=='axes':
                try:
                    _,cfg,_,_=self.ws.template()
                    for k in ('xmax','ymax'):
                        if not vals[k]: vals[k]=str(cfg['x_max' if k=='xmax' else 'y_max'])
                except Exception: pass
            self.selected=min(self.selected,len(self.fields()[0])-1)
        elif self.page=='digitize' and key=='config':
            self.ws.import_config(value)
        elif self.page=='style': self.ws.set_style(key,value)
        else: vals[key]=value
        self.changed(key)

    def dial(self,delta):
        fields,vals=self.fields(); label,key,step,lo,hi,_=fields[self.selected]
        if step=='toggle': self.set_field(key,'axes' if vals[key]=='anchors' else 'anchors'); return
        if step is None: self.say('Press Enter to edit this text field.'); return
        v=vals[key]
        if not v.strip() or v.lower()=='auto':
            if self.page=='generate':
                p=self.ws.preview['generate']; xy,cfg,pi,di=self.ws.template()
                base={'load':xy[pi,1],'peak':xy[pi,0],'fracture':xy[di,0], 'xmax':p.limits[0] if p else cfg['x_max'],'ymax':p.limits[1] if p else cfg['y_max']}[key]
            else: base=lo
        else: base=float(v)
        self.set_field(key,format(max(lo,min(hi,base+delta*step)),'.10g'))

    def begin_edit(self,label,value,callback,path_entry=False):
        self.buffer.completer=PathCompleter(expanduser=True) if path_entry else None
        self.edit=(label,callback); self.buffer.set_document(Document(str(value),len(str(value))),bypass_readonly=True); self.layout.focus(self.editor_control)
    def end_edit(self,commit):
        info=self.edit; value=self.buffer.text; self.edit=None; self.layout.focus(self.main_window)
        if commit and info: self.guard(lambda:info[1](value))
        else: self.say('Edit cancelled.')
    def field_edit(self):
        f,vals=self.fields(); label,key,*_=f[self.selected]
        self.begin_edit(label+' | Enter commits / Esc cancels',vals[key],lambda v:self.set_field(key,v.strip()),path_entry=key in ('scan','config','template','output'))

    def start_cal(self,existing=False):
        d=self.ws.d; rgb=image_rgb(path(d['scan']))
        if existing:
            from digitize import validate_config
            cfg=self.ws.digit_config(); validate_config(cfg,rgb.shape)
            self.cal=Calibration.from_config(rgb,cfg)
            self.say('Refine existing points: P selects, R replaces, N/B move between stages.')
        else:
            self.cal=Calibration(rgb,number(d['xmax'],'X max',1e-9),number(d['ymax'],'Y max',1e-9))
            self.say('Select plot corners in BL, BR, TR, TL order. Zoom and J jump improve precision.')
    def finish_stage(self):
        if self.cal.next():
            cfg=self.cal.config(); self.ws.custom=cfg; self.ws.d['config']='[unsaved keyboard calibration]'; self.ws.preview['digitize']=None
            self.cal=None; self.say('Calibration created. F7 saves JSON; F5 extracts the curve.')
        else: self.say('Select points for: '+STAGES[self.cal.stage])
    def jump(self,value):
        vals=value.replace(',',' ').split()
        if len(vals)!=2: raise ValueError('Enter two integer pixel coordinates: X,Y')
        self.cal.jump(*map(int,vals))
    def save_config(self):
        self.begin_edit('Save calibration JSON (new file only)',str(work_root()/'calibration.json'),lambda v:self.say(f'Saved: {self.ws.save_calibration(v)}'),path_entry=True)

    def style_preset(self,name):
        self.ws.apply_preset(name)
        self.say('Applied '+name+' preset to both workspaces. P renders actual line weights.')

    def save_appearance(self):
        self.begin_edit('Save appearance JSON (new file only)',str(work_root()/'appearance.json'),
                        lambda v:self.say('Saved: '+str(self.ws.save_style(v))),path_entry=True)

    def load_appearance(self):
        def apply(v):
            self.ws.load_style(v); self.say('Appearance loaded for both workspaces.')
        self.begin_edit('Load appearance JSON',str(work_root()/'appearance.json'),apply,path_entry=True)

    async def preview_appearance(self):
        import asyncio
        self.busy=True; self.say('Rendering appearance preview...'); self.app.invalidate()
        try:
            dest=await asyncio.to_thread(self.ws.appearance_preview,self.last_mode)
            image=dest/'curve.png'
            # Windows uses its default image viewer; other terminals retain the file path.
            if hasattr(os,'startfile'):
                try: os.startfile(str(image))
                except OSError: pass
            self.say('Preview PNG: '+str(image))
        except Exception as e: self.say(f'{type(e).__name__}: {e}',True)
        finally: self.busy=False; self.app.invalidate()

    async def run_task(self,mode,export=False):
        # A worker thread permits UI repaint while extraction/rendering runs.
        import asyncio
        self.busy=True; self.say('Exporting...' if export else 'Extracting preview...'); self.app.invalidate()
        try:
            if export:
                dest=await asyncio.to_thread(self.ws.export,mode)
                if mode=='digitize': self.last_digitized=dest
                self.say('Exported: '+str(dest))
            else:
                await asyncio.to_thread(self.ws.refresh,mode); self.say('Preview refreshed. F6 exports; F4 toggles source overlay.')
        except Exception as e: self.say(f'{type(e).__name__}: {e}',True)
        finally: self.busy=False; self.app.invalidate()

    def bind(self):
        normal=Condition(lambda:self.edit is None and self.cal is None and not self.busy)
        work=Condition(lambda:self.edit is None and self.cal is None and not self.busy and self.page!='help')
        calibrating=Condition(lambda:self.edit is None and self.cal is not None and not self.busy)
        editing=Condition(lambda:self.edit is not None)
        def key(k,fn,fil=normal):
            @self.kb.add(k,filter=fil)
            def action(e): self.guard(fn)
        for k,page in [('f1','digitize'),('f2','generate'),('f3','style'),('f9','help')]: key(k,lambda p=page:self.switch(p))
        for k,d in [('up',-1),('s-tab',-1),('down',1),('tab',1)]:
            key(k,lambda d=d:self.navigate(d))
        key('left',lambda:self.dial(-1),work); key('right',lambda:self.dial(1),work)
        key('enter',self.field_edit,work)
        key('enter',lambda:self.end_edit(True),editing); key('escape',lambda:self.end_edit(False),editing)
        key('escape',lambda:self.switch(self.last_mode),Condition(lambda:self.page in ('help','style') and self.edit is None and not self.busy))
        key('f4',lambda:self.toggle_overlay(),work)
        @self.kb.add('f5',filter=work)
        def preview(e): e.app.create_background_task(self.run_task(self.last_mode))
        @self.kb.add('f6',filter=work)
        def export(e): e.app.create_background_task(self.run_task(self.last_mode,True))
        key('f7',lambda:self.save_config() if self.page=='digitize' else self.say('F7 is available in Digitize.'),work)
        key('f8',lambda:self.start_cal() if self.page=='digitize' else self.say('F8 is available in Digitize.'),work)
        style_page=Condition(lambda:self.page=='style') & work
        numerical=Condition(lambda:self.page in ('digitize','generate')) & work
        for k,n in [('1',1),('2',2)]: key(k,lambda n=n:self.use_example(n),numerical)
        for k,name in zip(('1','2','3'),PRESETS): key(k,lambda n=name:self.style_preset(n),style_page)
        key('s',self.save_appearance,style_page); key('l',self.load_appearance,style_page)
        @self.kb.add('p',filter=style_page)
        def appearance(e): e.app.create_background_task(self.preview_appearance())
        key('t',self.use_export,work)
        key('e',lambda:self.start_cal(True) if self.page=='digitize' else self.say('E is available in Digitize.'),work)
        for k,dx,dy in [('up',0,-1),('down',0,1),('left',-1,0),('right',1,0)]: key(k,lambda dx=dx,dy=dy:self.cal.move(dx,dy),calibrating)
        key('[',lambda:setattr(self.cal,'step',max(1,self.cal.step//2)),calibrating)
        key(']',lambda:setattr(self.cal,'step',min(100,self.cal.step*2)),calibrating)
        for k,f in [('+',2),('=',2),('-',.5)]: key(k,lambda f=f:setattr(self.cal,'zoom',max(1,min(32,self.cal.zoom*f))),calibrating)
        key('enter',lambda:self.cal.add(),calibrating); key('n',self.finish_stage,calibrating); key('u',lambda:self.cal.undo(),calibrating)
        key('p',lambda:self.cal.select_point(1),calibrating); key('r',lambda:self.cal.replace(),calibrating); key('b',lambda:self.cal.previous(),calibrating)
        key('j',lambda:self.begin_edit('Jump to source pixel X,Y',','.join(map(str,self.cal.cursor)),self.jump),calibrating)
        key('escape',lambda:self.cancel_cal(),calibrating)
        for k in ('f10','c-c'):
            @self.kb.add(k,filter=Condition(lambda:not self.busy))
            def quit_app(e): e.app.exit()
        @self.kb.add('c-c',filter=Condition(lambda:self.busy))
        def dont_quit(e): self.say('A file operation is running. Wait for completion before quitting.')

    def navigate(self,d):
        if self.page=='help': self.help_offset=max(0,min(len(HELP)-1,self.help_offset+d)); return
        self.selected=(self.selected+d)%len(self.fields()[0])
    def toggle_overlay(self):
        if self.last_mode!='digitize': self.say('Source overlay is available only for digitized scans.'); return
        self.overlay=not self.overlay
    def cancel_cal(self): self.cal=None; self.say('Calibration cancelled; previous settings retained.')
    def use_example(self,n):
        self.ws.example(n,self.last_mode); self.say(f'Loaded bundled example {n}.')
        if self.last_mode=='generate': self.refresh(auto=True)
    def use_export(self):
        if not self.last_digitized: raise ValueError('Export a digitized curve in this session first')
        self.ws.g.update(template=str(self.last_digitized/'points.csv'),config=str(self.last_digitized/'calibration.json'))
        self.switch('generate')

    def screen(self):
        size=self.app.output.get_size() if hasattr(self,'app') else type('S',(),{'columns':110,'rows':32})()
        width=max(32,size.columns-1); height=max(10,size.rows-(2 if self.edit else 0)); lines=[]
        def put(text='',style=''): lines.append((style,str(text)[:width]))
        put(' MECHANICAL CURVE STUDIO  /  '+__version__,'class:title')
        put(' F1 Digitize   F2 Create   F3 Appearance   F4 Overlay   F9 Help   F10 Quit','class:nav')
        put(' '+('='*(width-1)),'class:muted')
        if self.cal:
            c=self.cal; put(f' CALIBRATION {c.stage+1}/5  |  {STAGES[c.stage]}','class:accent')
            put(f' Cursor: {c.cursor[0]}, {c.cursor[1]} px  |  Step: {c.step}px  |  Zoom: {c.zoom:g}x  |  Marked: {len(c.groups[c.stage])} | Selected: {c.index+1 if c.index is not None else '-'}')
            put(' Arrows move | [ ] step | +/- zoom | J exact pixel | Enter mark | U undo','class:muted')
            put(' P select point | R replace | B previous | N next | Esc cancel','class:nav')
            view,legend=scan_view(c.rgb,c.cursor,c.zoom,min(width-2,110),max(6,height-11),c.groups)
            put(legend,'class:muted')
            for s in view: put(' '+s)
        elif self.page=='help':
            put(' HELP  |  Up/Down scroll; Esc returns','class:accent')
            for line in HELP[self.help_offset:self.help_offset+max(1,height-7)]: put(' '+line)
        else:
            fields,vals=self.fields(); mode=self.last_mode; p=self.ws.preview[mode]
            put(' '+{'digitize':'DIGITIZE / SOURCE RECONSTRUCTION','generate':'CREATE / SIMULATED - NOT MEASURED DATA','style':'APPEARANCE / SHARED SETTINGS | Active: '+mode.upper()}[self.page],'class:warn' if self.page=='generate' else 'class:accent')
            # Reserve two status lines; scroll selected controls into view on small terminals.
            body=max(5,height-10); wide=width>=92
            leftw=min(48,width//2) if wide else width
            maxfields=body if wide else min(len(fields),max(3,body//2))
            first=max(0,min(self.selected-maxfields+1,len(fields)-maxfields)); chosen=fields[first:first+maxfields]
            fl=[]
            for i,(label,k,step,lo,hi,help_text) in enumerate(chosen,first):
                v=vals[k] or ('AUTO / RETAIN' if k not in ('scan','config','template','output') else '(empty)')
                if step is not None and step!='toggle': v='< '+v+' >'
                # Path tails are informative; direct editing reveals the full path.
                capacity=max(8,leftw-23)
                if len(v)>capacity: v='...'+v[-max(1,capacity-3):]
                fl.append(('class:selected' if i==self.selected else '',f'{">" if i==self.selected else " "} {label:<19} {v}'[:leftw]))
            preview=[]
            if p is not None:
                if self.overlay and mode=='digitize' and p.rgb is not None:
                    view,_=scan_view(p.rgb,(-1,-1),1,max(16,(width-leftw-3 if wide else width-2)),max(6,body-5 if wide else 6),overlay=p.pixels)
                    preview=['Source overlay (o = trace)']+view
                else:
                    summary=p.summary[:4] if body>=12 else p.summary[:3]
                    preview=summary+chart(p.xy,p.limits,width=max(16,width-leftw-3 if wide else width-2),height=max(6,body-len(summary)-(3 if self.page=='style' else 0) if wide else 6),ascii_only=self.ascii_only)
            else: preview=['No current preview.','Press F5 to calculate.']
            if self.page=='style':
                preview=['Shared: digitize + create | 0 grid/tick hides','P opens full PNG on Windows','Terminal plot shows geometry only']+preview
            if wide:
                for i in range(min(body,max(len(fl),len(preview)))):
                    st,txt=fl[i] if i<len(fl) else ('',''); r=preview[i] if i<len(preview) else ''
                    # Multiple formatted fragments retain the selection highlight on the left only.
                    lines.append(((st,txt.ljust(leftw)),('class:muted',' | '),('class:warn' if 'NOT MEASURED' in r or 'REVIEW REQUIRED' in r else '',r[:max(1,width-leftw-3)])))
            else:
                lines.extend(fl)
                for r in preview[:max(1,body-len(fl))]: put(r)
            put(' Field: '+fields[self.selected][0]+' - '+fields[self.selected][-1],'class:muted')
            if self.page=='style':
                put(' Up/Down select | Left/Right dial | Enter edit | 1 Standard  2 Fine lab  3 Bold print','class:nav')
                put(' P Actual preview   S Save style   L Load style   F6 Export   Esc Back','class:nav')
            else:
                put(' Up/Down select | Left/Right dial | Enter edit | 1/2 examples | T use latest export','class:nav')
                put(' F5 Preview   F6 Export   F7 Save   F8 Calibrate   E Refine','class:nav')
        # Preserve status and shortcuts at the bottom even on small displays.
        lines=lines[:max(1,height-2)]
        put(' '+('-'*(width-1)),'class:muted'); put(' '+('BUSY | ' if self.busy else '')+self.status,'class:error' if self.error else 'class:accent')
        result=[]
        for i,line in enumerate(lines):
            if line and isinstance(line[0],tuple): result.extend(line)
            else: result.append(line)
            if i<len(lines)-1: result.append(('', '\n'))
        return result

    def run(self): self.app.run()

def main():
    p=argparse.ArgumentParser(description='Mechanical Curve Studio - terminal UI')
    p.add_argument('--workspace',choices=['home','digitize','generate','style'],default='home')
    p.add_argument('--expert',action='store_true',help='Open the compact expert keyboard workspace')
    p.add_argument('--ascii',action='store_true',help='Use ASCII plot characters')
    p.add_argument('--braille',action='store_true',help='Use higher-resolution Braille plot characters')
    args=p.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty(): p.error('An interactive terminal is required. Use the --cli option of the standalone executable or digitize.py for batch execution.')
    if args.expert:
        studio=Studio(ascii_only=not args.braille); studio.switch('digitize' if args.workspace=='home' else args.workspace)
    else:
        from .guided import GuidedStudio
        studio=GuidedStudio(ascii_only=not args.braille)
        if args.workspace in ('digitize','generate'): studio.enter_mode(args.workspace)
        elif args.workspace=='style': studio.open_style()
    studio.run()

if __name__=='__main__': main()
