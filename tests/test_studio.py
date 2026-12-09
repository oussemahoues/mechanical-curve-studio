import asyncio
from contextlib import asynccontextmanager
import csv
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.key_binding.key_processor import KeyPress
from prompt_toolkit.keys import Keys
from prompt_toolkit.output import DummyOutput
from prompt_toolkit.data_structures import Size
from prompt_toolkit.formatted_text import fragment_list_to_text
from studio.core import Workspaces, EX, image_rgb, load_json
from studio.calibration import Calibration
from studio.preview import chart, scan_view
from studio.tui import Studio
from synthesize import SYNTHETIC

class SizeOutput(DummyOutput):
    def __init__(self,columns,rows): self.sz=Size(rows,columns)
    def get_size(self): return self.sz

class WorkspaceTests(unittest.TestCase):
    def test_two_previews(self):
        w=Workspaces()
        for n in (1,2):
            w.example(n,'digitize'); p=w.refresh('digitize'); self.assertGreater(len(p.xy),1000); self.assertIn('REVIEW REQUIRED',p.summary[0])
            w.example(n,'generate'); p=w.refresh('generate'); self.assertAlmostEqual(p.xy[:,1].max(),165); self.assertIn('NOT MEASURED',p.summary[0])
    def test_export_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspaces(); w.style.update(dpi='100',divisions='7',line='1.1')
            w.d['output']=str(Path(tmp)/'digitized'); d=w.export('digitize')
            self.assertEqual({f.name for f in d.iterdir()},{'curve.svg','curve.png','overlay.png','points.csv','calibration.json','quality.json'})
            self.assertEqual(load_json(d/'quality.json')['config'],'calibration.json')
            self.assertEqual(load_json(d/'calibration.json')['axis_divisions'],7)
            w.g.update(template=str(d/'points.csv'),config=str(d/'calibration.json'),output=str(Path(tmp)/'generated'))
            g=w.export('generate'); meta=load_json(g/'generation.json'); self.assertAlmostEqual(meta['model_anchors']['peak_load_kN'],165)
            self.assertEqual(load_json(g/'render_config.json')['axis_divisions'],7)
            self.assertIn('Template-generated curve (not measured data)',(g/'curve.svg').read_text(encoding='utf-8'))
            with (g/'points.csv').open(encoding='utf-8',newline='') as f: self.assertTrue(all(r['provenance']==SYNTHETIC for r in csv.DictReader(f)))
            with self.assertRaisesRegex(ValueError,'already exists'): w.export('generate')
            w.g['template']=str(g/'points.csv')
            with self.assertRaisesRegex(ValueError,'not a generated'): w.refresh('generate')
    def test_axes_and_style(self):
        w=Workspaces(); w.g.update(mode='axes',xmax='45.22',ymax='183.4'); p=w.refresh('generate'); self.assertEqual(p.limits,(45.22,183.4))
        w.g.update(mode='anchors',load='200',ymax='180'); self.assertRaises(ValueError,w.refresh,'generate'); self.assertIsNone(w.preview['generate'])
        w.style.update(dpi='1200',width='15',height='15'); self.assertRaises(ValueError,w.digit_config)
    def test_calibration(self):
        cfg=load_json(EX/'curve_1.json'); rgb=image_rgb(EX/'scan_1.webp'); c=Calibration(rgb,cfg['x_max'],cfg['y_max'])
        points=[cfg['corners_px'],cfg['segments'][0]['points'],cfg['segments'][1]['points'][1:],cfg['segments'][2]['points'][1:],cfg['segments'][3]['points'][1:]]
        for i,group in enumerate(points):
            for point in group: c.jump(*map(round,point)); c.add()
            self.assertEqual(c.next(),i==4)
        result=c.config(); self.assertEqual(result['corners_px'],cfg['corners_px']); self.assertEqual(len(result['segments']),4)
        c=Calibration.from_config(rgb,cfg); c.stage=2; c.index=None; c.select_point(1); c.move(0,0); c.replace(); self.assertEqual(c.config()['segments'][1]['points'],cfg['segments'][1]['points'])
    def test_calibration_validation_and_cancel(self):
        w=Workspaces(); cfg=w.digit_config(); c=Calibration(image_rgb(EX/'scan_1.webp'),cfg['x_max'],cfg['y_max'])
        self.assertRaises(ValueError,c.next); self.assertRaises(ValueError,c.jump,-1,5)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'cal.json'; w.save_calibration(target); self.assertTrue(target.exists()); self.assertRaises(FileExistsError,w.save_calibration,target)
    def test_preview_dimensions(self):
        w=Workspaces(); p=w.refresh('generate'); rows=chart(p.xy,p.limits,60,12); self.assertTrue(all(len(r)<=60 for r in rows)); self.assertTrue(all(r.isascii() for r in chart(p.xy,p.limits,60,12,ascii_only=True)))
        rgb=image_rgb(EX/'scan_1.webp'); rows,_=scan_view(rgb,(74,795),16,70,15); self.assertEqual((len(rows),len(rows[0])),(15,70)); self.assertIn('+',''.join(rows))
    def test_screen_sizes(self):
        with create_pipe_input() as inp:
            for width,height in ((80,24),(120,32),(100,28),(60,20)):
                s=Studio(input=inp,output=SizeOutput(width,height)); s.switch('generate')
                lines=fragment_list_to_text(s.screen()).splitlines(); self.assertLessEqual(len(lines),height); self.assertTrue(all(len(l)<width for l in lines)); self.assertIn('NOT MEASURED DATA','\n'.join(lines)); self.assertIn('Preview refreshed',lines[-1])

class KeyboardTests(unittest.IsolatedAsyncioTestCase):
    # Keep the native pipe test separate from expensive numerical operations.
    # Windows synthetic input and first-use font discovery can have variable
    # latency; wait for observable state, not an assumed delay.
    async def until(self, studio, task, predicate, stage, timeout=90):
        loop=asyncio.get_running_loop()
        deadline=loop.time()+timeout
        while True:
            if task.done():
                await task  # Preserve any underlying application exception.
                self.fail(f'{stage}: application exited unexpectedly')
            if studio.error:
                self.fail(f'{stage}: {studio.status}')
            if predicate():
                return
            if loop.time()>=deadline:
                self.fail(f'{stage}: timeout after {timeout}s; page={studio.page}; '
                          f'busy={studio.busy}; status={studio.status}')
            await asyncio.sleep(.05)

    @asynccontextmanager
    async def running(self, studio):
        first_render=asyncio.Event()
        def ready(app): first_render.set()
        studio.app.after_render += ready
        task=asyncio.create_task(studio.app.run_async())
        try:
            await self.until(studio,task,first_render.is_set,'Initial render',timeout=30)
            yield task
        finally:
            # Emergency cleanup only. A normal test must still prove that its
            # quit key exits the app. Cleanup must not replace the real failure.
            studio.app.after_render -= ready
            if not task.done():
                try:
                    if studio.app.is_running and studio.app.future and not studio.app.future.done():
                        studio.app.exit()
                    await asyncio.wait({task},timeout=10)
                except Exception:
                    pass
                if not task.done(): task.cancel()
            await asyncio.gather(task,return_exceptions=True)

    async def exited(self, studio, task, stage):
        done,_=await asyncio.wait({task},timeout=30)
        self.assertTrue(done,f'{stage}: quit key did not exit; '
                             f'busy={studio.busy}; status={studio.status}')
        await task

    async def test_navigation_edit_calibration_and_quit(self):
        # Exercise native platform pipe delivery (Win32 or POSIX), parser,
        # key bindings, focus/editing and actual Ctrl+C exit.
        with create_pipe_input() as inp:
            s=Studio(input=inp,output=SizeOutput(120,32))
            async with self.running(s) as task:
                async def keys(b,check,stage):
                    inp.send_bytes(b)
                    await self.until(s,task,check,stage,timeout=30)
                await keys(b'\x1bOQ',lambda:s.page=='generate','F2')
                await keys(b'\x1b[B'*3+b'\x1b[C',lambda:s.ws.g['load']=='165.5','Adjust dial')
                await keys(b'\r',lambda:s.edit is not None,'Open value editor')
                await keys(b'\x15'+b'175\r',lambda:s.ws.g['load']=='175' and s.edit is None,'Commit value')
                await keys(b'\x1bOR',lambda:s.page=='style','F3')
                await keys(b'2',lambda:float(s.ws.style['line'])==.25,'Fine lab preset')
                await keys(b'\x1b[C',lambda:float(s.ws.style['line'])==.30,'Appearance dial')
                await keys(b'\x1bOP',lambda:s.page=='digitize','F1')
                await keys(b'\x1b[19~',lambda:s.cal is not None,'F8')
                await keys(b'\x1b[C\r',lambda:len(s.cal.groups[0])==1,'Place point')
                await keys(b'\x1b',lambda:s.cal is None,'Cancel calibration')
                await keys(b'e',lambda:s.cal is not None and len(s.cal.groups[0])==4,'Refine calibration')
                inp.send_bytes(b'\x03')
                await self.exited(s,task,'Ctrl+C')

    async def test_keyboard_export_roundtrip(self):
        # Run actual bound key actions through prompt_toolkit's key processor
        # while the application is live. Do not rely on native synthetic pipe
        # transport for the long-running I/O round trip (covered above).
        with tempfile.TemporaryDirectory() as tmp, create_pipe_input() as inp:
            s=Studio(input=inp,output=SizeOutput(120,32)); s.ws.style['dpi']='100'
            dest=Path(tmp).resolve(); s.ws.d['output']=str(dest/'d'); s.ws.g['output']=str(dest/'g')
            async with self.running(s) as task:
                def dispatch(key):
                    s.app.key_processor.feed(KeyPress(key))
                    s.app.key_processor.process_keys()
                async def key(k,check,stage):
                    dispatch(k)
                    await self.until(s,task,check,stage)
                await key(Keys.F5,lambda:s.ws.preview['digitize'] is not None and not s.busy
                          and s.status.startswith('Preview refreshed'),'F5 digitize preview')
                await key(Keys.F6,lambda:s.last_digitized==dest/'d' and not s.busy
                          and (dest/'d'/'quality.json').is_file(),'F6 digitized export')
                await key('t',lambda:s.page=='generate' and not s.busy and s.ws.preview['generate'] is not None,
                          'T reuse digitized template')
                self.assertEqual(s.ws.g['template'],str(dest/'d'/'points.csv'))
                await key(Keys.F6,lambda:(dest/'g'/'generation.json').is_file() and not s.busy
                          and s.status.startswith('Exported:'),'F6 generated export')
                self.assertIn('Template-generated curve (not measured data)',
                              (dest/'g'/'curve.svg').read_text(encoding='utf-8'))
                dispatch(Keys.F10)
                await self.exited(s,task,'F10')
