"""Task-oriented, offline console UI. The numerical engine remains unchanged."""
from __future__ import annotations
import asyncio
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.completion import PathCompleter
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, HSplit, Window, ConditionalContainer
from prompt_toolkit.layout.controls import FormattedTextControl, BufferControl
from prompt_toolkit.mouse_events import MouseEventType, MouseButton
from prompt_toolkit.output.color_depth import ColorDepth
from digitize import save_overlay, image_rgb
from . import __version__
from .core import Workspaces, path, number
from .appearance import PRESETS, check_style
from .calibration import Calibration
from .preview import chart, scan_view
from .runtime import work_root
from .theme import terminal_style
from .tensile import calculator_path, read_scenarios, transfer


@dataclass
class Item:
    label: str
    run: Callable
    hint: str = ''
    value: str = ''
    adjust: Callable | None = None
    primary: bool = False


TITLES = {
 'home': ('What would you like to do?', 'Choose a task. No commands or technical file names to remember.'),
 'tensile': ('Tensile calculator', 'Open the offline calculator or import a hypothetical specimen for curve modelling.'),
 'tensile_select': ('Choose the specimen', 'Review the exported specimen and choose which maximum load to transfer.'),
 'd_source': ('Choose the source chart', 'Reproduce a real curve from an image of the laboratory chart.'),
 'd_axes': ('Set up the source', 'Read the two largest axis values printed on the original chart.'),
 'd_review': ('Check the reconstruction', 'Compare the traced curve with the original scan before saving.'),
 'd_advanced': ('Fine-tune curve tracking', 'Only change these settings if the trace misses the source curve.'),
 'g_template': ('Choose a curve shape', 'Use a digitized reference shape. This does not create measured data.'),
 'g_values': ('Enter the values you know', 'Enter one or more physical targets, or scale the entire reference to new axes.'),
 'g_review': ('Check the illustrative curve', 'The shape comes from the reference, not from a new laboratory test.'),
 'appearance': ('Chart appearance', 'Applies to both workflows. These controls never change the curve coordinates.'),
 'export': ('Save your chart', 'Choose a destination. A new folder keeps all report files together.'),
 'done': ('Your chart is saved', 'Open the report image or the folder containing the complete export.'),
 'help': ('Help and preferences', 'Use arrow keys or Tab to move, Enter to choose, or click a row.'),
 'browse': ('Choose a file or folder', 'Open a folder to navigate. Choose a file with Enter or a click.'),
 'confirm_new': ('Start a new task?', 'Current unsaved inputs will be cleared. Saved files and chart appearance are kept.'),
 'confirm_exit': ('Close Mechanical Curve Studio?', 'Exported files are safe. Unsaved inputs are kept only during this session.'),
}
STEPS = {'d_source':('REPRODUCE A SCAN',1,4),'d_axes':('REPRODUCE A SCAN',2,4),
 'd_review':('REPRODUCE A SCAN',3,4),'g_template':('CREATE AN ILLUSTRATION',1,4),
 'g_values':('CREATE AN ILLUSTRATION',2,4),'g_review':('CREATE AN ILLUSTRATION',3,4)}
CAL_STEPS = ('Plot corners','Initial rise','Main curved section','Final vertical drop','Optional tail')
CAL_HELP = (
 'Mark the four grid corners: bottom-left, bottom-right, top-right, top-left.',
 'Mark the start and end of the initial steep rise. Add visible bends in between.',
 'Mark a few points along the curve from left to right, ending where the drop starts.',
 'Mark points down the final steep drop. Finish near the baseline.',
 'Mark the short tail at the bottom, if present. Otherwise choose Finish.')


def safe_label(value):
    # A filename or error message must not introduce terminal control sequences.
    return ''.join(c if c.isprintable() else ' ' for c in str(value))


def short(value, length):
    s = safe_label(value)
    return s if len(s) <= length else ('...' + s[-max(0,length-3):]) if length>3 else s[:length]


def open_local(p):
    p=Path(p).resolve()
    if not p.exists(): raise ValueError('File no longer exists. Regenerate the preview or export.')
    if os.name=='nt': os.startfile(str(p)); return
    if sys.platform=='darwin': subprocess.Popen(['open',str(p)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); return
    if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        raise ValueError('No desktop viewer is available. Open this path on your computer: '+str(p))
    subprocess.Popen(['xdg-open',str(p)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


class GuidedStudio:
    def __init__(self,input=None,output=None,workspace=None,ascii_only=True):
        self.ws=workspace or Workspaces()
        # Do not silently use sample scan data or example target values for new work.
        if workspace is None:
            self.ws.d.update(scan='',config='',xmax='',ymax='')
            self.ws.g.update(template='',config='',load='',peak='',fracture='',xmax='',ymax='')
        self.page='home'; self.mode='digitize'; self.selected=0; self.scroll=0
        self.status='Ready. Select a task to begin.'; self.error=False; self.busy=False
        self.edit=None; self.cal=None; self.cal_actions=False; self.cal_sel=0
        self.cal_refining=False; self.cal_return='d_axes'; self.reviewed=None; self.overlay_path=None; self.preview_source=None; self.show_overlay=False
        self.template_label='Not chosen'; self.scan_label='Not chosen'; self.last_digitized=None; self.last_export=None
        self.style_return='home'; self.help_return='home'; self.export_return='home'; self.exit_return='home'
        self.style_advanced=False; self.axis_advanced=False; self.ascii_only=ascii_only; self.preview_model=None; self.color_scan=True
        self.preview_dir=Path(tempfile.mkdtemp(prefix='curve-studio-preview-'))
        self.tensile_doc=None; self.browser=None; self.output_parent=work_root()/'output'; self.output_name=''; self._style_example=None
        self._task=None; self.kb=KeyBindings(); self.pending_new=None; self._reference_previews={}
        self.main_control=FormattedTextControl(self.screen,focusable=True,show_cursor=False)
        self.main_window=Window(self.main_control,wrap_lines=False,always_hide_cursor=True)
        self.buffer=Buffer(multiline=False); self.editor_control=BufferControl(buffer=self.buffer)
        self.editor_row=ConditionalContainer(HSplit([
            Window(FormattedTextControl(lambda:[('class:accent',self.edit[0] if self.edit else '')]),height=1),
            Window(self.editor_control,height=1,style='class:input')]),filter=Condition(lambda:self.edit is not None))
        self.layout=Layout(HSplit([self.main_window,self.editor_row]),focused_element=self.main_window)
        self.bind()
        args={}
        if input is not None: args['input']=input
        if output is not None: args['output']=output
        self.app=Application(layout=self.layout,key_bindings=self.kb,full_screen=True,mouse_support=True,style=terminal_style(),**args)
        self.color_scan=self.app.output.get_default_color_depth() in (ColorDepth.DEPTH_8_BIT,ColorDepth.DEPTH_24_BIT)

    def say(self,msg,error=False): self.status=safe_label(msg); self.error=error
    def guard(self,fn):
        if self.busy: return
        try: fn()
        except (ValueError,OSError,KeyError,TypeError) as e: self.say(str(e).strip("'"),True)
        except Exception as e: self.say('Could not complete this action: '+str(e),True)
        self.app.invalidate()

    def goto(self,page):
        self.page=page; self.selected=0; self.scroll=0
        if page.startswith('d_'): self.mode='digitize'
        elif page.startswith('g_'): self.mode='generate'
        self.say('Ready. Select an action below.')

    def enter_mode(self,mode):
        if mode=='digitize': page='d_review' if self.ws.preview['digitize'] is not None else ('d_axes' if self.ws.d['scan'] else 'd_source')
        else: page='g_review' if self.ws.preview['generate'] is not None else ('g_values' if self.ws.g['template'] and self.ws.g['config'] else 'g_template')
        self.goto(page)

    def request_new(self,mode): self.pending_new=mode; self.goto('confirm_new')

    def new_job(self,mode):
        if mode=='digitize':
            self.ws.d.update(scan='',config='',xmax='',ymax='',band='7',drop_band='3',smooth='15',drop_smooth='31'); self.ws.custom=None; self.scan_label='Not chosen'
        else:
            self.ws.g.update(template='',config='',mode='anchors',load='',peak='',fracture='',xmax='',ymax=''); self.ws._template_cache=None; self.template_label='Not chosen'; self.axis_advanced=False; self.ws.tensile_context=None
        self.invalidate_data(mode); self.enter_mode(mode)

    def open_style(self):
        if self.page=='appearance': return
        self.style_return=self.page; self.goto('appearance')

    def open_help(self):
        if self.page=='help': return
        self.help_return=self.page; self.goto('help')

    def back(self):
        if self.cal:
            if self.cal_actions: self.cal_actions=False; self.say('Cursor controls active.'); return
            self.cancel_cal(); return
        if self.page=='browse': self.close_browser(); return
        if self.page=='appearance': self.goto(self.style_return); return
        if self.page=='help': self.goto(self.help_return); return
        if self.page=='export': self.goto(self.export_return); return
        if self.page=='confirm_exit': self.goto(self.exit_return); return
        if self.page=='confirm_new': self.pending_new=None; self.goto('home'); return
        if self.page=='tensile_select': self.goto('tensile'); return
        target={'d_axes':'d_source','d_review':'d_axes','d_advanced':'d_review','g_values':'g_template','g_review':'g_values','done':'home'}.get(self.page,'home')
        self.goto(target)

    def exit_confirm(self): self.exit_return=self.page; self.goto('confirm_exit')
    def quit(self): self.app.exit()

    def begin_edit(self,label,value,callback,paths=False):
        self.buffer.completer=PathCompleter(expanduser=True) if paths else None
        self.edit=(label,callback)
        self.buffer.set_document(Document(str(value),len(str(value))),bypass_readonly=True)
        self.layout.focus(self.editor_control)

    def finish_edit(self,commit):
        if not self.edit: return
        info=self.edit; value=self.buffer.text.strip()
        if commit:
            try: info[1](value)
            except Exception as e: self.say(str(e),True); self.app.invalidate(); return
        else: self.say('Edit cancelled. Previous value kept.')
        self.edit=None; self.layout.focus(self.main_window); self.app.invalidate()

    def invalidate_data(self,mode):
        self.ws.preview[mode]=None
        if mode=='digitize': self.reviewed=None; self.overlay_path=None; self.preview_source=None; self.show_overlay=False
        else: self.preview_model=None

    def set_number(self,bag,key,label,value,low,high,optional=False,integer=False,mode=None):
        if optional and (not value or value.lower()=='auto'): value=''
        else:
            value=value.replace(',','.')
            try: f=number(value,label,low,high)
            except ValueError: raise ValueError(f'{label}: enter a number from {low:g} to {high:g}.') from None
            if integer and f!=int(f): raise ValueError(label+': enter a whole number.')
            value=format(f,'.10g')
        if bag[key]==value: return
        if bag is self.ws.style: self.ws.set_style(key,value)
        else: bag[key]=value
        if mode: self.invalidate_data(mode)
        self.say(label+' updated.'+(' Recalculate before saving.' if mode else ' Applies to both tasks.'))

    def num_item(self,label,bag,key,unit='',step=.1,lo=.001,hi=1e6,optional=False,integer=False,mode=None,hint='',default=None):
        value=bag[key]
        def setv(v): self.set_number(bag,key,label,v,lo,hi,optional,integer,mode)
        def adjust(d):
            current=number(bag[key],label,lo,hi) if bag[key] else (default if default is not None else lo)
            setv(format(max(lo,min(hi,current+d*step)),'.10g'))
        return Item(label,lambda:self.begin_edit(label+' '+unit+'  |  Enter saves; Esc cancels',bag[key],setv),hint,
                    (value+' '+unit).strip() if value else ('Automatic' if key in ('xmax','ymax') and mode=='generate' else 'Not entered'),adjust)

    def text_item(self,label,bag,key,hint=''):
        def setv(v):
            if bag is self.ws.style: self.ws.set_style(key,v)
            else: bag[key]=v
            self.say(label+' updated.')
        return Item(label,lambda:self.begin_edit(label+'  |  Enter saves; Esc cancels',bag[key],setv),hint,bag[key] or '(none)')

    def file_picker(self,title,callback,extensions=(),folder=False,start=None):
        initial=Path(start or Path.home()/'Downloads').expanduser()
        if not initial.is_dir(): initial=Path.home()
        self.browser={'title':title,'callback':callback,'extensions':tuple(extensions),'folder':folder,'dir':initial.resolve(),'return':self.page,'children':None}
        self.goto('browse')

    def close_browser(self):
        old=self.browser['return']; self.browser=None; self.goto(old)

    def browser_dir(self,p):
        q=path(p)
        if not q.is_dir(): raise ValueError('Choose an existing folder.')
        # Verify directory is readable before committing state.
        children=list(q.iterdir()); self.browser['dir']=q; self.browser['children']=children; self.selected=0; self.scroll=0; self.say('Folder opened.')

    def choose_path(self,p):
        b=self.browser; q=path(p)
        if b['folder'] and not q.is_dir(): raise ValueError('Choose an existing folder.')
        if not b['folder'] and (not q.is_file() or q.suffix.lower() not in b['extensions']):
            raise ValueError('Choose an existing file of the requested type.')
        self.page=b['return']
        try: b['callback'](q)
        except Exception:
            self.page='browse'; raise
        self.browser=None; self.selected=0; self.scroll=0

    def browser_items(self):
        b=self.browser; d=b['dir']; items=[]
        if b['folder']: items.append(Item('Use this folder',lambda:self.choose_path(d),'Save new export folders here.',primary=True))
        items.extend([Item('Go up one folder',lambda:self.browser_dir(d.parent),'Go to the parent folder.'),
                      Item('Home folder',lambda:self.browser_dir(Path.home()),'Find Desktop, Downloads or Documents.'),
                      Item('Refresh this folder',lambda:self.browser_dir(d),'Refresh the list after adding or moving a file.'),
                      Item('Enter path directly',lambda:self.begin_edit('Folder or file path',str(d),lambda v:self.browser_dir(v) if path(v).is_dir() else self.choose_path(v),True),'Paste a path if the file is on another drive.')])
        try:
            if b['children'] is None: b['children']=list(d.iterdir())
            children=sorted(b['children'],key=lambda x:(not x.is_dir(),x.name.casefold()))
        except OSError as e: children=[]; self.say('Cannot list this folder: '+str(e),True)
        for p in children:
            if p.name.startswith('.'): continue
            if p.is_dir(): items.append(Item('[Folder] '+p.name,lambda p=p:self.browser_dir(p),str(p)))
            elif not b['folder'] and p.is_file() and p.suffix.lower() in b['extensions']:
                items.append(Item(p.name,lambda p=p:self.choose_path(p),str(p)))
        items.append(Item('Cancel',self.close_browser,'Return without changing the selection.'))
        return items

    def select_scan(self,p):
        image_rgb(p)  # Decode before changing the selected source.
        self.ws.d.update(scan=str(p),config='',xmax='',ymax='',band='7',drop_band='3',smooth='15',drop_smooth='31')
        self.ws.custom=None; self.scan_label=p.name; self.invalidate_data('digitize'); self.goto('d_axes'); self.say('Image selected. Enter the printed axis maxima.')

    def sample_scan(self,n):
        self.ws.example(n,'digitize'); self.scan_label=f'Practice sample {n}'; self.invalidate_data('digitize'); self.goto('d_axes'); self.say('Practice example with matching guide points loaded.')

    def import_calibration(self,p):
        self.ws.import_config(p); self.invalidate_data('digitize'); self.say('Saved guide loaded. Check that it matches this exact image.')

    def ready_cal(self): return bool(self.ws.d['config'] or self.ws.custom is not None)

    def start_cal(self,refine=False):
        rgb=image_rgb(path(self.ws.d['scan']))
        if refine: self.cal=Calibration.from_config(rgb,self.ws.digit_config())
        else: self.cal=Calibration(rgb,number(self.ws.d['xmax'],'Rightmost axis value (mm)',1e-9),number(self.ws.d['ymax'],'Top axis value (kN)',1e-9))
        self.cal_return=self.page; self.cal_refining=refine; self.cal_actions=False; self.cal_sel=0
        self.say('Move the cursor to the requested point. Enter marks it. Tab selects the action menu.')

    def cancel_cal(self):
        self.cal=None; self.cal_actions=False; self.goto(self.cal_return); self.say('Point editing cancelled. Previous guide kept.')

    def finish_stage(self):
        c=self.cal
        if c.next():
            cfg=c.config(); self.ws.custom=cfg; self.ws.d['config']='[guide created in this session]'
            self.cal=None; self.cal_actions=False; self.invalidate_data('digitize'); self.goto('d_axes'); self.say('Guide ready. Choose Reconstruct and review.')
        else: self.cal_actions=False; self.cal_sel=0; self.say('Next: '+CAL_STEPS[c.stage]+'.')

    def jump(self,v):
        a=v.replace(',',' ').split()
        if len(a)!=2: raise ValueError('Enter two whole numbers: horizontal and vertical pixel positions.')
        self.cal.jump(*map(int,a))

    def zoom(self,f): self.cal.zoom=max(1,min(32,self.cal.zoom*f))
    def step_cal(self,f): self.cal.step=max(1,min(100,int(self.cal.step*f)))
    def cal_menu(self):
        c=self.cal
        return [Item('Mark point',c.add),Item('Next step' if c.stage<4 else 'Finish guide',self.finish_stage,primary=True),
                Item('Undo last point',c.undo),Item('Previous step',c.previous),Item('Zoom in',lambda:self.zoom(2)),Item('Zoom out',lambda:self.zoom(.5)),
                Item('Finer cursor movement',lambda:self.step_cal(.5)),Item('Faster cursor movement',lambda:self.step_cal(2)),
                Item('Select an existing point',lambda:c.select_point(1)),Item('Replace selected point',c.replace),
                Item('Enter exact pixel position',lambda:self.begin_edit('Pixel position X,Y',','.join(map(str,c.cursor)),self.jump)),
                Item('Open original image',lambda:open_local(self.ws.d['scan'])),Item('Cancel guide editing',self.cancel_cal)]

    def open_tensile(self):
        self.goto('tensile')

    def import_tensile(self,p):
        self.tensile_doc=read_scenarios(p); self.goto('tensile_select')
        self.say('Scenario loaded. Choose a specimen to start a new illustration.')

    def apply_tensile(self,index):
        context=transfer(self.tensile_doc,index)
        # Applying explicitly starts a new illustrative job; never modifies a digitization.
        self.new_job('generate')
        self.ws.tensile_context=context
        self.ws.g['load']=format(context['maximum_load_kN'],'.15g')
        self.say('Maximum load transferred. Choose a reference shape; displacement remains independent.')

    def import_tensile_picker(self):
        downloads=Path.home()/'Downloads'
        self.file_picker('Tensile scenario JSON',self.import_tensile,('.json',),start=downloads if downloads.is_dir() else Path.home())

    def navigation_menu(self):
        self.goto('home'); self.say('Choose any workspace from the home menu. Existing inputs are retained.')

    def select_template(self,n):
        self.ws.example(n,'generate'); self.template_label=f'Reference shape {n}'; self.invalidate_data('generate'); self.goto('g_values'); self.selected=2 if self.ws.g['mode']=='anchors' else 2

    def use_template_folder(self,p):
        a,b=p/'points.csv',p/'calibration.json'
        from synthesize import read_template
        read_template(a,b)  # validate both files before mutation
        self.ws.g.update(template=str(a),config=str(b)); self.ws._template_cache=None
        self.template_label=p.name; self.invalidate_data('generate'); self.goto('g_values'); self.selected=2; self.say('Digitized template loaded.')

    def toggle_mode(self):
        g=self.ws.g
        if g['mode']=='anchors':
            _,cfg,_,_=self.ws.template(); g['mode']='axes'; self.axis_advanced=True
            for k in ('xmax','ymax'):
                if not g[k]: g[k]=str(cfg['x_max' if k=='xmax' else 'y_max'])
        else: g['mode']='anchors'
        self.invalidate_data('generate'); self.selected=0; self.say('Scaling method changed. Enter values and calculate again.')

    def task(self,fn,after,message):
        if self.busy: return
        self.busy=True; self.say(message); self.app.invalidate()
        async def work():
            try:
                result=await asyncio.to_thread(fn)
                after(result)
            except Exception as e: self.say(str(e),True)
            finally: self.busy=False; self.app.invalidate()
        self._task=self.app.create_background_task(work())

    def source_signature(self):
        cfg=self.ws.digit_config()
        # Geometry and source only: appearance is independent.
        import json
        return (hashlib.sha256(path(self.ws.d['scan']).read_bytes()).hexdigest(),
                json.dumps({k:cfg[k] for k in ('corners_px','segments','x_max','y_max')},sort_keys=True))

    def model_signature(self):
        import json
        return (tuple(hashlib.sha256(path(self.ws.g[k]).read_bytes()).hexdigest() for k in ('template','config')),
                json.dumps(self.ws.gen_targets(),sort_keys=True))

    def calculate(self,mode):
        if mode=='digitize':
            if not self.ready_cal(): raise ValueError('Mark the chart corners and guide points first, or load a matching saved guide.')
            self.reviewed=None; self.preview_source=None; self.overlay_path=None; self.show_overlay=False
        else: self.preview_model=None
        def work():
            before=self.source_signature() if mode=='digitize' else self.model_signature()
            p=self.ws.refresh(mode)
            if mode=='digitize':
                if before!=self.source_signature(): raise ValueError('Source changed during reconstruction. Calculate again.')
                folder=Path(tempfile.mkdtemp(prefix='source-',dir=self.preview_dir))
                save_overlay(p.rgb,p.pixels,p.labels,folder)
                return before,folder/'overlay.png'
            if before!=self.model_signature(): raise ValueError('Reference changed during calculation. Calculate again.')
            return before,None
        def done(result):
            if mode=='digitize': self.preview_source,self.overlay_path=result
            else: self.preview_model=result[0]
            self.goto('d_review' if mode=='digitize' else 'g_review')
            self.say('Trace calculated. Open the original/trace comparison to check it.' if mode=='digitize' else 'Illustrative curve calculated. Check the displayed targets.')
        self.task(work,done,'Reconstructing source and preparing comparison...' if mode=='digitize' else 'Calculating illustrative curve...')

    def confirm_review(self):
        if self.ws.preview['digitize'] is None or self.preview_source is None or self.source_signature()!=self.preview_source:
            self.invalidate_data('digitize'); raise ValueError('Source or settings changed. Reconstruct and review again.')
        self.reviewed=self.preview_source; self.open_export('digitize')

    def open_export(self,mode):
        if self.ws.preview[mode] is None: raise ValueError('Calculate the curve before saving.')
        if mode=='digitize' and (self.reviewed is None or self.reviewed!=self.source_signature()):
            raise ValueError('Review the current source comparison before saving.')
        if mode=='generate' and (self.preview_model is None or self.preview_model!=self.model_signature()):
            self.invalidate_data('generate'); self.goto('g_values'); raise ValueError('Reference or values changed. Calculate again.')
        self.mode=mode; self.export_return='d_review' if mode=='digitize' else 'g_review'
        self.output_name=('digitized' if mode=='digitize' else 'illustration')+'_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:18]
        self.goto('export')

    def name_export(self,v):
        if not v or v in ('.','..') or v[-1] in '. ' or re.search(r'[<>:"/\\|?*\x00-\x1f]',v) or len(v)>80:
            raise ValueError('Enter a simple folder name, without slashes or special characters (max 80).')
        if v.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
            raise ValueError('That name is reserved by Windows. Choose another.')
        self.output_name=v; self.say('Folder name updated.')

    def export(self):
        self.name_export(self.output_name)
        mode=self.mode; dest=self.output_parent/self.output_name
        if self.ws.preview[mode] is None: raise ValueError('Calculate again before saving.')
        if dest.exists(): raise ValueError('A folder with that name already exists. Change the name; nothing was overwritten.')
        if mode=='digitize' and (self.reviewed is None or self.reviewed!=self.source_signature()):
            self.invalidate_data('digitize'); self.goto('d_axes'); raise ValueError('Source or guide changed. Reconstruct and review again.')
        if mode=='generate' and (self.preview_model is None or self.preview_model!=self.model_signature()):
            self.invalidate_data('generate'); self.goto('g_values'); raise ValueError('Reference or values changed. Calculate again.')
        bag=self.ws.d if mode=='digitize' else self.ws.g; bag['output']=str(dest)
        def done(p):
            self.last_export=p
            if mode=='digitize': self.last_digitized=p
            self.goto('done'); self.say('Saved successfully: '+str(p))
        self.task(lambda:self.ws.export(mode),done,'Saving SVG, PNG, data and verification files...')

    def render_preview(self):
        mode=self.mode
        sample=self.ws.preview[mode] is None
        if sample and self.page!='appearance': raise ValueError('Calculate the current curve before opening a preview.')
        def work():
            if self.ws.preview[mode] is not None: return self.ws.appearance_preview(mode)/'curve.png'
            # Independent demo; never fills the active inputs or creates an export.
            demo=Workspaces(); demo.style=dict(self.ws.style); demo.refresh('generate')
            return demo.appearance_preview('generate')/'curve.png'
        def done(p):
            self.full_preview_path=p
            kind='Sample style preview (not your current job)' if sample else 'Full-size chart preview'
            try: open_local(p); self.say(kind+' opened: '+str(p))
            except Exception: self.say(kind+' saved: '+str(p))
        self.task(work,done,'Rendering the actual chart (not the terminal sketch)...')

    def style_preview_action(self): return Item('Open full-size chart preview',self.render_preview,'Shows the real stroke weights in the image viewer. Uses a labelled sample if no curve is ready.')

    def style_save(self):
        def save(p): self.ws.save_style(p); self.say('Saved appearance settings: '+str(p))
        self.begin_edit('Save appearance settings as a new .json file',str(work_root()/'appearance.json'),save,True)

    def style_load(self,p): self.ws.load_style(p); self.say('Appearance settings loaded for both tasks.')

    def style_preset(self,name): self.ws.apply_preset(name); self.say(name.title()+' applied. Preview to see exact line weights.')

    def save_guide(self):
        self.begin_edit('Save guide as a new .json file',str(work_root()/'calibration.json'),lambda v:self.say('Guide saved: '+str(self.ws.save_calibration(v))),True)

    def items(self):
        a=Item; back=a('Back',self.back,'Return to the previous step; values are kept.')
        appearance=a('Chart appearance',self.open_style,'Change the title, line weights, grid or image size.')
        help_item=a('Help and preferences',self.open_help,'Controls, explanation and troubleshooting.')
        d=self.ws.d; g=self.ws.g; s=self.ws.style; p=self.page
        if p=='home':
            items=[a('Reproduce a scanned chart' if not d['scan'] else 'Resume reconstruction',lambda:self.enter_mode('digitize'),'Recover the visible curve from a source image.',self.scan_label if d['scan'] else '',primary=True),a('Create an illustrative curve' if not g['template'] else 'Resume illustration',lambda:self.enter_mode('generate'),'Create from a reference shape; not measured test data.',self.template_label if g['template'] else '')]
            if d['scan']: items.append(a('Start a new reconstruction',lambda:self.request_new('digitize'),'Clear the current reconstruction inputs, not saved files.'))
            if g['template']: items.append(a('Start a new illustration',lambda:self.request_new('generate'),'Clear current targets and template, not saved files.'))
            return [a('Tensile calculator',self.open_tensile,'Calculate hypothetical specimen values or import them for curve modelling.',primary=True)]+items+[appearance,help_item,a('Close application',self.exit_confirm)]
        if p=='tensile': return [a('Open tensile calculator',lambda:open_local(calculator_path()),'Opens the bundled HTML in your browser. Works offline.',primary=True),a('Import tensile scenario',self.import_tensile_picker,'Select a JSON exported by the calculator. Your current curve is not changed yet.'),a('Continue to curve modelling',lambda:self.enter_mode('generate'),'Enter targets directly instead of importing.'),back]
        if p=='tensile_select':
            opts=[]
            for i,r in enumerate(self.tensile_doc['specimens']):
                try:
                    c=transfer(self.tensile_doc,i); opts.append(a('Start new illustration from '+r['id'],lambda i=i:self.apply_tensile(i),'Replaces the current unsaved illustration; saved results are preserved.',format(c['maximum_load_kN'],'.6g')+' kN'))
                except ValueError as e:
                    def fail(msg=str(e)): raise ValueError(msg)
                    opts.append(a(r['id']+' - needs correction',fail,str(e)))
            return opts+[back]
        if p=='d_source': return [a('Browse for source image',lambda:self.file_picker('Source image',self.select_scan,('.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff')),'Choose a clear scan with all four plot corners visible.',primary=True),a('Practice with sample 1',lambda:self.sample_scan(1),'Bundled example with prepared guide points.'),a('Practice with sample 2',lambda:self.sample_scan(2),'Second bundled example.'),back]
        if p=='d_axes': return [*([a('Reconstruct and review',lambda:self.calculate('digitize'),'Uses the current source and guide.',primary=True)] if self.ready_cal() else []),
            self.num_item('Rightmost axis value',d,'xmax','mm',.1,mode='digitize',hint='Enter the largest displacement label printed on the source.'),
            self.num_item('Top axis value',d,'ymax','kN',.5,mode='digitize',hint='Enter the largest load label printed on the source.'),
            a('Open original image',lambda:open_local(d['scan']),'Read the printed axes and see the original curve.'),
            a('Mark corners and guide points',self.start_cal,'Guided five-step point placement. No JSON editing.', 'Ready' if self.ready_cal() else 'Required',primary=not self.ready_cal()),
            a('Load a previously saved guide',lambda:self.file_picker('Saved guide',self.import_calibration,('.json',)),'Only reuse the guide for the same source image.'),
            *([a('Adjust existing guide points',lambda:self.start_cal(True),'Correct existing points without starting over.'),a('Save guide for reuse',self.save_guide)] if self.ready_cal() else []),
            a('Choose another source image',lambda:self.goto('d_source'),'Current settings are kept until you select another image.'),back]
        if p=='d_review': return [a('Open original / trace comparison',lambda:open_local(self.overlay_path) if self.overlay_path else self.calculate('digitize'),'Red = traced curve; amber = estimated or weak points.',primary=True),
            a('View trace in terminal',self.toggle_overlay,'Approximate text overlay: o = extracted curve. Use full-size comparison for verification.'),
            a('I checked the trace - continue to save',self.confirm_review,'Only proceed if the trace follows the visible original. This is not laboratory acceptance.'),
            a('Correct guide points',lambda:self.start_cal(True),'If a corner or the curve is off, correct it here.'),a('Fine-tune tracking',lambda:self.goto('d_advanced'),'Advanced search and smoothing controls.'),appearance,self.style_preview_action(),back]
        if p=='d_advanced': return [a('Recalculate and review',lambda:self.calculate('digitize'),primary=True),
            self.num_item('Main search distance',d,'band','px',1,1,25,mode='digitize',hint='Smaller values keep tracking closer to the guide.'),
            self.num_item('Drop search distance',d,'drop_band','px',1,1,25,mode='digitize'),
            self.num_item('Main smoothing window',d,'smooth','px',2,3,101,integer=True,mode='digitize',hint='Larger values may erase real local details.'),
            self.num_item('Drop smoothing window',d,'drop_smooth','px',2,3,101,integer=True,mode='digitize'),back]
        if p=='g_template': return [a('Reference shape 1',lambda:self.select_template(1),'First digitized load-deformation shape.',primary=True),a('Reference shape 2',lambda:self.select_template(2),'Second digitized load-deformation shape.'),
            *([a('Use my last reconstructed curve',lambda:self.use_template_folder(self.last_digitized),'Reuse the latest digitized export.')] if self.last_digitized else []),
            a('Browse for a digitized export folder',lambda:self.file_picker('Digitized export folder',self.use_template_folder,folder=True),'Choose a folder created by Reproduce a scanned chart.'),back]
        if p=='g_values':
            items=[a('Calculate illustrative curve',lambda:self.calculate('generate'),'Calculate from the chosen reference and your targets.',primary=True),a('Scaling method',self.toggle_mode,'Physical targets change anchors; axis scaling changes both coordinates proportionally.','Physical values' if g['mode']=='anchors' else 'Scale to axes')]
            try: xy,cfg,pi,di=self.ws.template(); defaults={'load':xy[pi,1],'peak':xy[pi,0],'fracture':xy[di,0],'xmax':cfg['x_max'],'ymax':cfg['y_max']}
            except Exception: defaults={}
            if g['mode']=='anchors':
                for label,key,unit,st,hint in [('Maximum load','load','kN',.5,'Highest force. Leave blank to retain the reference load.'),('Displacement at maximum load','peak','mm',.1,'Horizontal position of the highest force. Optional.'),('Displacement when drop begins','fracture','mm',.1,'Where the steep final drop starts. Optional; must follow the peak.')]:
                    items.append(self.num_item(label,g,key,unit,st,optional=True,mode='generate',hint=hint,default=defaults.get(key)))
                items.append(a('Axis limits',lambda:self.toggle_axes(),'Automatic axes fit the entire curve. Manual axes must not clip it.','Manual controls shown' if self.axis_advanced else ('Custom values / edit' if g['xmax'] or g['ymax'] else 'Automatic / edit')))
            if self.axis_advanced or g['mode']=='axes':
                for label,k,u,st in [('Rightmost axis value','xmax','mm',.1),('Top axis value','ymax','kN',.5)]: items.append(self.num_item(label,g,k,u,st,optional=g['mode']=='anchors',mode='generate',hint='Leave blank for automatic fitting in physical-values mode.',default=defaults.get(k)))
            items.extend([a('Choose another reference shape',lambda:self.goto('g_template')),a('Import tensile scenario',self.import_tensile_picker,'Start a new illustration from calculator results.'),back]); return items
        if p=='g_review': return [a('Continue to save',lambda:self.open_export('generate'),'Save this explicitly illustrative chart and its provenance.',primary=True),a('Change target values',lambda:self.goto('g_values'),'Keep the reference shape and modify the targets.'),appearance,self.style_preview_action(),back]
        if p=='appearance':
            items=[a('Fine laboratory lines',lambda:self.style_preset('fine lab'),'Thin weights for laboratory-style charts.',primary=True),a('Standard report lines',lambda:self.style_preset('standard')),a('Bold printing lines',lambda:self.style_preset('bold print')),
                self.num_item('Curve line',s,'line','pt',.05,.05,5,hint='Thickness of the actual curve.'),
                self.num_item('Plot border',s,'axis','pt',.05,.05,5),self.num_item('Main gridlines',s,'major_grid','pt',.05,0,5,hint='Zero hides the main gridlines.'),
                self.num_item('Smaller gridlines',s,'minor_grid','pt',.05,0,5,hint='Zero hides the smaller gridlines.'),self.num_item('Tick marks',s,'tick','pt',.05,0,5,hint='Zero hides marks, not numbers.'),
                self.style_preview_action(),self.text_item('Chart title',s,'title','Does not remove the source or illustrative caption.'),a('Size and export quality',self.toggle_style_advanced,'Set width, height, axis subdivisions and PNG resolution.','Expanded' if self.style_advanced else 'More settings')]
            if self.style_advanced:
                items.extend([self.num_item('Axis divisions',s,'divisions','',1,2,10,integer=True),self.num_item('Chart width',s,'width','in',.1,3,15),self.num_item('Chart height',s,'height','in',.1,3,15),self.num_item('PNG resolution',s,'dpi','DPI',50,72,1200,integer=True)])
            items.extend([a('Save appearance settings',self.style_save,'Save a reusable settings file.'),a('Load appearance settings',lambda:self.file_picker('Appearance settings file',self.style_load,('.json',))),back]); return items
        if p=='export': return [a('Save chart and data',self.export,'Writes all output formats together; never overwrites a folder.',primary=True),a('Choose destination folder',lambda:self.file_picker('Save in folder',self.choose_output,folder=True,start=self.output_parent.parent),'Choose where the new folder will be created.',str(self.output_parent)),a('Name of new folder',lambda:self.begin_edit('Name of new export folder',self.output_name,self.name_export),'Use a unique name for this result.',self.output_name),appearance,back]
        if p=='done': return [a('Open chart image',lambda:open_local(self.last_export/'curve.png'),'View the PNG for reports.',primary=True),a('Open export folder',lambda:open_local(self.last_export),'Find the SVG, PNG, CSV and verification files.'),*([a('Use this reconstruction as a template',lambda:self.use_template_folder(self.last_digitized),'Start an illustrative curve from the digitized shape.')] if self.mode=='digitize' and self.last_digitized else []),a('Return to home',lambda:self.goto('home')),a('Revise and save another copy',lambda:self.goto(self.export_return)),a('Close application',self.exit_confirm)]
        if p=='help': return [a('Reproduce a scan: how it works',lambda:self.say('Choose image, enter axis values, mark guide points, calculate, check trace, save.'),'Use a clear scan with zero-based linear axes; inspect the source overlay.'),a('Create a similar curve: how it works',lambda:self.say('Choose a reference shape, enter a known load or displacement, calculate, save.'),'The resulting curve is an illustration, not measured data.'),a('Keyboard and mouse controls',lambda:self.say('Up/Down or Tab selects; Enter opens; Left/Right adjusts; Esc returns.'),'Click a row if mouse is supported. Keyboard works without mouse.'),a('Switch plot characters',self.toggle_ascii,'Use plain ASCII if the chart font is unclear.','ASCII' if self.ascii_only else 'Braille'),a('Switch scan display',self.toggle_scan_color,'Use character-only scan preview on limited terminals.','Shaded' if self.color_scan else 'Characters'),a('Return to task',self.back,primary=True),a('Return to home',lambda:self.goto('home')),a('Close application',self.exit_confirm)]
        if p=='browse': return self.browser_items()
        if p=='confirm_new': return [a('Keep current task',self.back,primary=True),a('Start new task',lambda:self.new_job(self.pending_new),'Clears only the selected workflow inputs, not saved output files.') ]
        if p=='confirm_exit': return [a('Keep working',self.back,primary=True),a('Close application',self.quit,'Discard unsaved session settings; existing files are untouched.')]
        return [back]

    def toggle_overlay(self):
        self.show_overlay=not self.show_overlay; self.say('Showing '+('source overlay.' if self.show_overlay else 'curve preview.'))

    def toggle_axes(self): self.axis_advanced=not self.axis_advanced; self.say('Axis controls '+('shown.' if self.axis_advanced else 'hidden; existing values retained.'))
    def toggle_style_advanced(self): self.style_advanced=not self.style_advanced
    def toggle_scan_color(self): self.color_scan=not self.color_scan; self.say('Scan display changed.')
    def toggle_ascii(self): self.ascii_only=not self.ascii_only; self.say('Plot character mode changed.')
    def choose_output(self,p): self.output_parent=p; self.say('Destination folder selected.')

    def activate(self,index=None):
        options=self.cal_menu() if self.cal and self.cal_actions else self.items()
        if index is not None:
            if self.cal: self.cal_sel=index
            else: self.selected=index
        i=self.cal_sel if self.cal and self.cal_actions else self.selected
        if options: options[max(0,min(i,len(options)-1))].run()

    def navigate(self,d):
        if self.cal and not self.cal_actions: return
        opts=self.cal_menu() if self.cal else self.items()
        if self.cal: self.cal_sel=(self.cal_sel+d)%len(opts)
        else: self.selected=(self.selected+d)%len(opts)

    def adjust(self,d):
        opts=self.items(); i=max(0,min(self.selected,len(opts)-1)); item=opts[i]
        if item.adjust: item.adjust(d)
        else: self.say('Press Enter to choose this action.')

    def bind(self):
        normal=Condition(lambda:self.edit is None and not self.busy and self.cal is None)
        cal=Condition(lambda:self.edit is None and not self.busy and self.cal is not None)
        cursor=cal & Condition(lambda:not self.cal_actions); menu=cal & Condition(lambda:self.cal_actions)
        editing=Condition(lambda:self.edit is not None)
        def key(k,fn,fil=normal):
            @self.kb.add(k,filter=fil)
            def run(e): self.guard(fn)
        for k,d in [('up',-1),('s-tab',-1),('down',1),('tab',1)]: key(k,lambda d=d:self.navigate(d),normal|menu)
        key('enter',self.activate,normal|menu); key('left',lambda:self.adjust(-1)); key('right',lambda:self.adjust(1))
        key('escape',self.back,normal|cal)
        key('enter',lambda:self.finish_edit(True),editing); key('escape',lambda:self.finish_edit(False),editing)
        key('c-u',lambda:self.buffer.reset(),editing)
        key('f4',self.open_tensile); key('f12',self.navigation_menu); key('f1',lambda:self.enter_mode('digitize')); key('f2',lambda:self.enter_mode('generate')); key('f3',self.open_style); key('f9',self.open_help); key('f10',self.exit_confirm)
        key('f5',lambda:self.calculate(self.mode),Condition(lambda:self.edit is None and not self.busy and self.cal is None and self.page in ('d_axes','d_review','d_advanced','g_values','g_review')))
        for k,dx,dy in [('up',0,-1),('down',0,1),('left',-1,0),('right',1,0)]: key(k,lambda dx=dx,dy=dy:self.cal.move(dx,dy),cursor)
        key('tab',lambda:setattr(self,'cal_actions',True),cursor); key('s-tab',lambda:setattr(self,'cal_actions',True),cursor)
        key('enter',lambda:self.cal.add(),cursor)
        for k,fn in [('n',self.finish_stage),('u',lambda:self.cal.undo()),('b',lambda:self.cal.previous()),('p',lambda:self.cal.select_point(1)),('r',lambda:self.cal.replace()),('[',lambda:self.step_cal(.5)),(']',lambda:self.step_cal(2)),('+',lambda:self.zoom(2)),('=',lambda:self.zoom(2)),('-',lambda:self.zoom(.5)),('j',lambda:self.begin_edit('Pixel position X,Y',','.join(map(str,self.cal.cursor)),self.jump))]: key(k,fn,cal)
        key('c-c',self.exit_confirm,normal)
        key('c-c',lambda:self.finish_edit(False),editing)
        key('c-c',self.cancel_cal,cal)
        @self.kb.add('c-c',filter=Condition(lambda:self.busy))
        def wait(e): self.say('Saving or calculating. Wait for completion before closing.'); self.app.invalidate()

    def mouse(self,fn):
        def action(event):
            if event.event_type==MouseEventType.MOUSE_UP and event.button==MouseButton.LEFT and not self.edit and not self.busy:
                self.guard(fn)
        return action

    def rail(self,width,height):
        if self.page=='tensile': return ['START WITH A SPECIMEN','1. Open the calculator.','2. Choose a material and inputs.','3. Export a selected specimen.','4. Return here and import JSON.','','Only Fmax is transferred.','Data are illustrative, not measured.']
        if self.page=='tensile_select': return ['IMPORTED SCENARIO',str(self.tensile_doc['material'].get('name','')),self.tensile_doc['filename'],'','Selecting a specimen starts a new','illustration. Existing saved files','are not changed.','','No displacement is inferred.']
        if self.page=='home': return ['START HERE','','1  Select a task','2  Follow the on-screen steps','3  Check the chart','4  Save the report files','','YOU RECEIVE','SVG  - sharp graphic for Word','PNG  - high-resolution image','CSV  - numerical coordinates','JSON - source / settings records','','Works offline after installation.']
        if self.page=='browse': return ['LOCATION',*textwrap.wrap(str(self.browser['dir']),width=width,break_long_words=True), '', 'Choose a folder to open it.', 'Use Enter path directly for', 'another drive.']
        if self.page=='help': return ['HOW TO WORK','','Reproduce: image -> guide -> review -> save.','Create: reference -> values -> review -> save.','','Use Enter to edit a value.','Left/Right changes a number.','Esc goes back or cancels an edit.','F1/F2/F3/F4/F9 are optional shortcuts.','F12 opens the workspace menu.','','A generated curve is illustrative.','Digitized traces need source review.','Terminal plots are coarse previews.']
        if self.page=='done': return ['SAVED FILES','curve.svg   - report vector','curve.png   - report image','points.csv  - coordinates','JSON files  - traceability',*(['overlay.png - source comparison'] if self.mode=='digitize' else []),'','LOCATION',*textwrap.wrap(str(self.last_export),width=width,break_long_words=True)]
        if self.page=='export': return ['OUTPUT LOCATION',*textwrap.wrap(str(self.output_parent/self.output_name),width=width,break_long_words=True),'','SVG + PNG + CSV + JSON','Existing folders are protected.','', 'Digitized source reconstruction.' if self.mode=='digitize' else 'Illustration - not measured data.']
        if self.page=='d_source': return ['SUPPORTED SOURCES','PNG / JPG / WebP / TIFF / BMP','','Use a clear crop containing:','- the entire chart','- both numerical axes','- the visible curve','','PDF: first export the plot image.','Axes must be linear, start at zero.']
        if self.page=='g_template':
            if self.selected in (0,1):
                n=self.selected+1
                if n not in self._reference_previews:
                    sample=Workspaces(); sample.example(n,'generate'); self._reference_previews[n]=sample.template()
                xy,cfg,pi,di=self._reference_previews[n]
                return [f'REFERENCE SHAPE {n}',f'Original peak: {xy[pi,1]:.2f} kN',f'Displacement at peak: {xy[pi,0]:.2f} mm',f'Drop begins: {xy[di,0]:.2f} mm','','Reference reconstructed from source scan.']+chart(xy,(cfg['x_max'],cfg['y_max']),width=max(16,width),height=max(6,height-6),ascii_only=self.ascii_only)
            return ['REFERENCE SHAPES','Select a bundled shape or a','previous digitized export.','','The template supplies the shape.','New values scale its coordinates.','','ILLUSTRATIVE - NOT MEASURED DATA']
        p=self.ws.preview[self.mode]
        intro=[]
        if self.page.startswith('d_'): intro=['SOURCE: '+self.scan_label,'Guide: '+('ready' if self.ready_cal() else 'not marked')]
        if self.page.startswith('g_'): intro=['REFERENCE: '+self.template_label,'ILLUSTRATIVE - NOT MEASURED DATA']+(['Imported Fmax: '+format(self.ws.tensile_context['maximum_load_kN'],'.6g')+' kN ('+self.ws.tensile_context['specimen_id']+')'] if self.ws.tensile_context else [])
        if self.page=='appearance':
            intro=['SHARED REPORT STYLE','Curve / border / main / small grid (pt)',f"{self.ws.style['line']} / {self.ws.style['axis']} / {self.ws.style['major_grid']} / {self.ws.style['minor_grid']}",'Open full-size preview for exact weights.']
        if self.page=='d_axes' and p is None: return intro+['','WHAT TO DO','Enter axis values from the image.','Mark guide points or load a saved guide.','Reconstruct and review.']
        if self.page=='g_values' and p is None:
            try:
                xy,cfg,pi,di=self.ws.template()
                reference=['REFERENCE VALUES',f'Maximum load: {xy[pi,1]:.2f} kN',f'Displacement at peak: {xy[pi,0]:.2f} mm',f'Drop begins: {xy[di,0]:.2f} mm']
            except Exception: reference=[]
            return intro+['','Enter the values you have.','At least one physical value is required,','or both axes in axis-scaling mode.','']+reference+['','Blank axis values fit automatically.']
        if p is None and self.page=='appearance':
            if self._style_example is None: self._style_example=Workspaces().refresh('generate')
            p=self._style_example; intro+=['Sample shape - illustration']
        if p is None: return intro+['','No current chart. Calculate first.']
        extra=p.summary[1:3]
        if self.page=='d_review':
            if self.show_overlay and p.rgb is not None:
                view,_=scan_view(p.rgb,(-1,-1),1,width,max(6,height-len(intro)-2),overlay=p.pixels)
                return intro+['TERMINAL SOURCE OVERLAY / o = trace']+view
            extra+=['Check full-size overlay; amber = uncertain.']
        room=max(6,height-len(intro)-len(extra)-2)
        return intro+extra+['','SHAPE PREVIEW (approximate)']+chart(p.xy,p.limits,width=max(16,width),height=room,ascii_only=self.ascii_only)

    def screen(self):
        size=self.app.output.get_size() if hasattr(self,'app') else type('S',(),{'columns':116,'rows':32})()
        w=max(25,size.columns-1); h=max(8,size.rows-(2 if self.edit else 0)); rows=[]
        prefix='WORKING' if self.busy else 'CHECK' if self.error else 'STATUS'
        status_lines=textwrap.wrap('  '+prefix+'  '+self.status,width=w,break_long_words=True,replace_whitespace=False) or ['  '+prefix]
        status_lines=status_lines[:2] if h>=20 else status_lines[:1]
        status_extra=len(status_lines)-1; content_h=h-status_extra
        def line(text='',style='',handler=None):
            frag=(style,safe_label(text)[:w]); rows.append([(*frag,handler)] if handler else [frag])
        def row(frags): rows.append(frags)
        brand='  MECHANICAL CURVE STUDIO  /  '+__version__; badge='OFFLINE  |  GUIDED MODE  '
        line(brand.ljust(max(len(brand),w-len(badge)))+badge if len(brand)+len(badge)<=w else brand,'class:title')
        nav=[(' Home (F12) ',self.navigation_menu),(' Tensile (F4) ',self.open_tensile),(' Reproduce ',lambda:self.enter_mode('digitize')),(' Create ',lambda:self.enter_mode('generate')),(' Appearance ',self.open_style),(' Help ',self.open_help)]
        if not self.cal:
            total=0; n=[]
            for label,action in nav:
                if total+len(label)>w: break
                active=(label.strip().lower()==self.page or label.startswith(' Home') and self.page=='home' or label.startswith(' Tensile') and self.page.startswith('tensile') or label.strip()=='Reproduce' and self.page.startswith('d_') or label.strip()=='Create' and self.page.startswith('g_'))
                n.append(('class:active' if active else 'class:nav',label,self.mouse(action))); total+=len(label)
            n.append(('class:nav',' '*max(0,w-total))); row(n)
        else: line('  REPRODUCE / MARK GUIDE POINTS','class:nav')
        if self.cal:
            if content_h<18 or w<45:
                line('  Enlarge terminal for point editing.','class:warn')
                line('  Esc cancels guide editing safely.','class:muted')
            else: self.cal_screen(rows,line,row,w,content_h)
        else:
            title,sub=TITLES[self.page]
            if self.page in STEPS:
                name,step,count=STEPS[self.page]; line(f'  {name}  /  [{"="*step}{"-"*(count-step)}]  Step {step} of {count}','class:accent')
            elif self.page=='export': line('  SAVE / Step 4 of 4','class:accent')
            else: line('  '+('WORKSPACE' if self.page=='home' else self.page.replace('_',' ').upper()),'class:accent')
            line('  '+title,'class:title')
            if self.page=='browse': sub='Location: '+str(self.browser['dir'])
            line('  '+sub,'class:muted')
            opts=self.items(); self.selected=max(0,min(self.selected,len(opts)-1)); cur=opts[self.selected]
            wide=w>=94; left=min(57,max(44,w//2+2)) if wide else w; right=max(16,w-left-3)
            # Status, help, and selected field remain visible; scroll only the action list.
            cap=max(1,content_h-12); self.scroll=max(0,min(self.scroll,max(0,len(opts)-cap)))
            if self.selected<self.scroll: self.scroll=self.selected
            elif self.selected>=self.scroll+cap: self.scroll=self.selected-cap+1
            visible=opts[self.scroll:self.scroll+cap]
            # Give short, decision-oriented menus breathing room and show descriptions
            # without making the operator focus each row to discover its purpose.
            spacious=self.page in ('home','d_source','g_template','d_review','g_review','export','done','confirm_new','confirm_exit') and wide and cap>=2*len(opts)
            stride=3 if spacious and cap>=3*len(opts) else 2 if spacious else 1
            if spacious: self.scroll=0; visible=opts
            display=[]
            for i,opt in enumerate(visible,self.scroll):
                display.append((i,opt,'action'))
                if stride>=2: display.append((i,opt,'hint'))
                if stride>=3: display.append((i,opt,'blank'))
            column_title=('  CHOOSE AN ACTION' if self.page not in ('appearance','g_values','d_axes','d_advanced','export') else '  SETTINGS / ACTIONS')
            if wide: row([('class:section',column_title.ljust(left)),('class:border',' | '),('class:paneltitle','  CONTEXT / PREVIEW'.ljust(right))])
            else: line(column_title,'class:section')
            rail=self.rail(right,cap) if wide else []
            for j in range(cap):
                fr=[]
                if j<len(display):
                    i,opt,kind=display[j]; selected=i==self.selected
                    if kind=='blank': fr.append(('', ' '*left))
                    elif kind=='hint':
                        text='     '+opt.hint
                        if len(text)>left: text=text[:left-3]+'...'
                        text=text.ljust(left)
                        fr.append(('class:muted',text,self.mouse(lambda i=i:self.activate(i))))
                    else:
                        mark=' > ' if selected else '   '; lab=opt.label
                        if opt.value:
                            val=short(opt.value,max(9,min(22,left//3)))
                            if opt.adjust: val='< '+val+' >'
                            space=max(8,left-len(mark)-len(val)-3)
                            lab=(lab if len(lab)<=space else lab[:space-3]+'...').ljust(space)+'  '+val
                        tx=(mark+lab)[:left].ljust(left)
                        fr.append(('class:primary' if selected and opt.primary else 'class:selected' if selected else 'class:accent' if opt.primary else '',tx,self.mouse(lambda i=i:self.activate(i))))
                else: fr.append(('', ' '*left))
                if wide:
                    rt=rail[j] if j<len(rail) else ''
                    fr.append(('class:border',' | ')); fr.append(('class:paneltitle' if j==0 else 'class:panelplot' if rt.lstrip().startswith(('|','+','*')) else 'class:panel',safe_label(rt)[:right].ljust(right)))
                row(fr)
            line(f'  {self.selected+1}/{len(opts)}  '+cur.label+('  [scroll for more]' if len(opts)>cap else ''),'class:section')
            line('  '+(('Value: '+cur.value+' | ') if cur.value else '')+(cur.hint or 'Press Enter to choose.'),'class:muted')
            if not wide and self.page in ('g_review','d_review'):
                p=self.ws.preview[self.mode]; line('  '+(p.summary[1] if p else 'No current curve; calculate again.'),'class:warn')
            line('  F12: workspaces | Up/Down: select | Enter: choose | Left/Right: adjust | Esc: back','class:nav')
        rows=rows[:max(1,content_h-2)]
        while len(rows)<max(1,content_h-2): rows.append([('', '')])
        line('-'*w,'class:border')
        for status_line in status_lines: line(status_line,'class:error' if self.error else 'class:success' if self.page=='done' else 'class:accent')
        out=[]
        for i,r in enumerate(rows):
            out.extend(r)
            if i<len(rows)-1: out.append(('', '\n'))
        return out

    def cal_screen(self,rows,line,row,w,h):
        c=self.cal; line(f'  Step {c.stage+1} of 5 / {CAL_STEPS[c.stage]}','class:title')
        line('  '+CAL_HELP[c.stage],'class:muted')
        if c.stage==0:
            corner=['bottom-left','bottom-right','top-right','top-left','all four marked'][min(4,len(c.groups[0]))]
            line('  Next corner: '+corner+(' - choose Next step, or adjust points' if len(c.groups[0])==4 else ''),'class:accent')
        else: line(f'  Points marked: {len(c.groups[c.stage])}  |  Selected: {c.index+1 if c.index is not None else "none"}','class:accent')
        line(f'  Cursor ({c.cursor[0]}, {c.cursor[1]})   Move {c.step} px   Zoom {c.zoom:g}x   '+('ACTION MENU' if self.cal_actions else 'CURSOR ACTIVE'),'class:section')
        opts=self.cal_menu(); wide=w>=90; menu_w=29 if wide else 0; vw=w-menu_w-3 if wide else w-2
        vh=max(6,h-11 if wide else h-14)
        view,_=scan_view(c.rgb,c.cursor,c.zoom,vw,vh,c.groups)
        # In the low-resolution terminal image, a click positions the cursor;
        # arrow keys / zoom give pixel-level precision before committing a point.
        W,H=c.w,c.h; cw=min(W,max(4,int(W/c.zoom))); ch=min(H,max(4,int(H/c.zoom)))
        left=max(0,min(W-cw,int(c.cursor[0]-cw/2))); top=max(0,min(H-ch,int(c.cursor[1]-ch/2)))
        def scan_click(event):
            if event.event_type==MouseEventType.MOUSE_UP and event.button==MouseButton.LEFT and not self.edit and not self.busy:
                # Position is relative to the control; determine the displayed row.
                j=event.position.y-6
                x=event.position.x
                if wide: x-=0
                if 0<=j<vh and 0<=x<vw:
                    def move():
                        c.jump(min(W-1,left+int((x+.5)*cw/vw)),min(H-1,top+int((j+.5)*ch/vh))); self.cal_actions=False
                    self.guard(move)
        start=max(0,min(self.cal_sel-vh+1,len(opts)-vh)) if self.cal_actions else 0
        for j,s in enumerate(view):
            fr=self.scan_fragments(s,scan_click,cursor_x=int((c.cursor[0]-left)*vw/cw) if j==int((c.cursor[1]-top)*vh/ch) else -1)
            if wide:
                fr.append(('class:border',' | '))
                i=start+j
                if i<len(opts):
                    fr.append(('class:selected' if self.cal_actions and i==self.cal_sel else 'class:accent',('> ' if self.cal_actions and i==self.cal_sel else '  ')+opts[i].label[:menu_w-2],self.mouse(lambda i=i:self.click_cal(i))))
            row(fr)
        if not wide:
            i=self.cal_sel; line('  Menu: '+opts[i].label if self.cal_actions else '  Tab opens the action menu.','class:selected' if self.cal_actions else 'class:accent')
        line('  + cursor / x marked points  |  Click or move cursor; zoom for precision','class:muted')
        line('  Arrows: move  Enter: mark  Tab: action menu  N: next  U: undo  Esc: cancel','class:nav')
        line('  +/- zoom  [ ] cursor step  P select point  R replace  B previous','class:nav')

    def scan_fragments(self,s,handler,cursor_x=-1):
        if not self.color_scan: return [('class:plot',s,handler)]
        chars=' .:-=+*#%@'; shades=['#f0f3f4','#e1e6e8','#cdd6d9','#b9c5c9','#9aabb0','#7d8e94','#5c7077','#45575f','#30434b','#192d35']
        fr=[]
        for k,c in enumerate(s):
            if k==cursor_x: st='bg:#ffcf89 #172737 bold'; t='+'
            elif c=='x': st='bg:#8be4cf #172737 bold'; t='x'
            else:
                i=chars.index(c) if c in chars else 0
                st='bg:'+shades[i]+(' #101923' if i<5 else ' #ffffff'); t=' '
            if fr and fr[-1][0]==st: fr[-1]=(st,fr[-1][1]+t,handler)
            else: fr.append((st,t,handler))
        return fr

    def click_cal(self,i): self.cal_actions=True; self.cal_sel=i; self.activate(i)
    def run(self):
        try: self.app.run()
        finally:
            # Source/appearance previews remain accessible until the user closes their viewers.
            # Do not delete exported artifacts or attempt to close external viewers.
            pass
