"""Guided TUI: behavioral checks with actual key bindings, no desktop required."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.key_binding.key_processor import KeyPress
from prompt_toolkit.keys import Keys
from prompt_toolkit.formatted_text import fragment_list_to_text
from prompt_toolkit.mouse_events import MouseEvent, MouseEventType, MouseButton
from prompt_toolkit.data_structures import Point
from studio.guided import GuidedStudio
from studio.core import EX, load_json
from test_studio import SizeOutput


class GuidedStateTests(unittest.TestCase):
    def make(self, inp, width=112, height=32):
        return GuidedStudio(input=inp,output=SizeOutput(width,height))

    def test_new_job_and_back_preserve_current_values(self):
        with create_pipe_input() as inp:
            s=self.make(inp)
            self.assertEqual(s.page,'home'); self.assertEqual(s.ws.d['scan'],''); self.assertEqual(s.ws.g['template'],'')
            s.enter_mode('generate'); s.select_template(1); s.ws.g['load']='165.5'; s.open_style(); s.style_preset('fine lab'); s.back()
            self.assertEqual(s.page,'g_values'); self.assertEqual(s.ws.g['load'],'165.5'); self.assertEqual(s.ws.style['line'],'.25')
            s.goto('home'); s.enter_mode('generate'); self.assertEqual(s.ws.g['load'],'165.5')
            s.goto('home'); s.request_new('generate'); self.assertEqual(s.page,'confirm_new'); s.back(); self.assertEqual(s.ws.g['load'],'165.5')
            s.request_new('generate'); s.selected=1; s.activate(); self.assertEqual(s.page,'g_template'); self.assertEqual(s.ws.g['load'],'')
            self.assertEqual(s.ws.style['line'],'.25')

    def test_browse_new_scan_requires_calibration_and_cancel_is_safe(self):
        with tempfile.TemporaryDirectory() as tmp, create_pipe_input() as inp:
            from shutil import copyfile
            folder=Path(tmp); image=folder/'scan with spaces.webp'; copyfile(EX/'scan_1.webp',image)
            (folder/'other.txt').write_text('not an image')
            s=self.make(inp); s.enter_mode('digitize'); s.file_picker('Image',s.select_scan,('.webp',),start=folder)
            labels=[x.label for x in s.items()]; self.assertIn(image.name,labels); self.assertNotIn('other.txt',labels)
            s.choose_path(image); self.assertEqual(s.page,'d_axes'); self.assertEqual(s.ws.d['scan'],str(image.resolve())); self.assertFalse(s.ready_cal())
            self.assertFalse(any(x.label=='Reconstruct and review' for x in s.items()))
            with self.assertRaises(ValueError): s.calculate('digitize')
            s.set_number(s.ws.d,'xmax','Rightmost axis value','40,0',.001,1e6,mode='digitize'); s.set_number(s.ws.d,'ymax','Top axis value','160.0',.001,1e6,mode='digitize'); s.start_cal()
            s.cal.add(); s.cancel_cal(); self.assertFalse(s.ready_cal()); self.assertEqual(float(s.ws.d['xmax']),40.0)
            s.import_calibration(EX/'curve_1.json'); self.assertTrue(s.ready_cal()); self.assertEqual(s.ws.d['ymax'],'160.0')
            s.file_picker('Image',s.select_scan,('.webp',),start=folder); s.close_browser(); self.assertTrue(s.ready_cal()); self.assertEqual(s.page,'d_axes')

    def test_invalid_numbers_keep_prior_value(self):
        with create_pipe_input() as inp:
            s=self.make(inp); s.select_template(1); s.ws.g['load']='165'; s.selected=2; s.activate(); s.buffer.text='bad'; s.finish_edit(True)
            self.assertIsNotNone(s.edit); self.assertTrue(s.error); self.assertEqual(s.ws.g['load'],'165')
            s.buffer.text='172,5'; s.finish_edit(True); self.assertIsNone(s.edit); self.assertEqual(s.ws.g['load'],'172.5')
            s.toggle_mode(); self.assertEqual(s.ws.g['mode'],'axes'); self.assertTrue(s.ws.g['xmax']); self.assertTrue(s.ws.g['ymax'])
            s.toggle_mode(); self.assertEqual(s.ws.g['load'],'172.5')

    def test_layout_focus_and_mouse_callbacks(self):
        for w,h in ((120,35),(100,28),(80,24),(60,20),(48,16)):
            with create_pipe_input() as inp:
                s=self.make(inp,w,h)
                for page in ('home','appearance','help','confirm_exit'):
                    s.goto(page); s.selected=len(s.items())-1
                    text=fragment_list_to_text(s.screen()); lines=text.splitlines(); self.assertLessEqual(len(lines),h); self.assertTrue(all(len(l)<w for l in lines))
                    self.assertIn('STATUS','\n'.join(lines[-2:])); self.assertIn('> ',text)
                s.goto('home'); fragments=s.screen()
                fragment=next(f for f in fragments if len(f)==3 and 'Create an illustrative curve' in f[1])
                fragment[2](MouseEvent(Point(x=1,y=0),MouseEventType.MOUSE_UP,MouseButton.LEFT,frozenset()))
                self.assertEqual(s.page,'g_template')
                s.sample_scan(1); s.start_cal(); text=fragment_list_to_text(s.screen()); self.assertLessEqual(len(text.splitlines()),h)
                self.assertTrue('Step 1 of 5' in text or 'Enlarge terminal' in text)

    def test_calibration_menu_keyboard_and_exact_points(self):
        with create_pipe_input() as inp:
            s=self.make(inp); s.sample_scan(1); s.start_cal(); c=s.cal
            cfg=load_json(EX/'curve_1.json'); pts=[cfg['corners_px'],cfg['segments'][0]['points'],cfg['segments'][1]['points'][1:],cfg['segments'][2]['points'][1:],cfg['segments'][3]['points'][1:]]
            for group in pts:
                for pt in group:
                    c.jump(*map(round,pt)); c.add()
                s.cal_actions=True; s.cal_sel=1; s.activate()
            self.assertIsNone(s.cal); self.assertTrue(s.ready_cal()); self.assertEqual(s.ws.custom['corners_px'],cfg['corners_px']); self.assertEqual(s.page,'d_axes')

    def test_mouse_positions_calibration_cursor_without_marking(self):
        with create_pipe_input() as inp:
            s=self.make(inp,120,35); s.sample_scan(1); s.start_cal(); s.color_scan=True
            fragments=s.screen(); c=s.cal; old=tuple(c.cursor)
            # Locate the first image cell callback (not a navigation/action row).
            frag=next(f for f in fragments if len(f)==3 and f[0].startswith('bg:'))
            frag[2](MouseEvent(Point(x=20,y=10),MouseEventType.MOUSE_UP,MouseButton.LEFT,frozenset()))
            self.assertNotEqual(tuple(c.cursor),old); self.assertEqual(len(c.groups[0]),0)
            self.assertFalse(s.cal_actions)

    def test_model_preview_cannot_export_changed_targets(self):
        with create_pipe_input() as inp:
            s=self.make(inp); s.select_template(1); s.ws.g['load']='165'; s.ws.refresh('generate'); s.preview_model=s.model_signature()
            s.ws.g['load']='170'
            with self.assertRaisesRegex(ValueError,'changed'): s.open_export('generate')
            self.assertIsNone(s.ws.preview['generate']); self.assertEqual(s.page,'g_values')

    def test_export_requires_review_and_rejects_unsafe_names(self):
        with create_pipe_input() as inp:
            s=self.make(inp); s.sample_scan(1); s.ws.refresh('digitize')
            with self.assertRaisesRegex(ValueError,'Review'): s.open_export('digitize')
            s.preview_source=s.source_signature(); s.confirm_review(); self.assertEqual(s.page,'export')
            for name in ('..','CON','a/b','a\\b','a:','trail.',''):
                with self.assertRaises(ValueError): s.name_export(name)
            with tempfile.TemporaryDirectory() as tmp:
                s.output_parent=Path(tmp); s.name_export('already exists'); (Path(tmp)/s.output_name).mkdir()
                with self.assertRaisesRegex(ValueError,'already exists'): s.export()
                s.name_export('valid'); s.ws.d['xmax']='36';
                with self.assertRaisesRegex(ValueError,'changed'): s.export()
                self.assertEqual(s.page,'d_axes'); self.assertIsNone(s.reviewed)


class GuidedKeyboardTests(unittest.IsolatedAsyncioTestCase):
    async def wait_until(self,s,task,predicate,stage,timeout=90):
        loop=asyncio.get_running_loop(); end=loop.time()+timeout
        while not predicate():
            if task.done(): await task; self.fail(stage+': exited unexpectedly')
            if s.error: self.fail(stage+': '+s.status)
            if loop.time()>end: self.fail(stage+': timeout; '+s.status)
            await asyncio.sleep(.05)

    @asynccontextmanager
    async def running(self,s):
        ready=asyncio.Event(); s.app.after_render+=lambda app:ready.set()
        task=asyncio.create_task(s.app.run_async())
        try:
            await self.wait_until(s,task,ready.is_set,'First render',30); yield task
        finally:
            if not task.done():
                if s.app.is_running: s.app.exit()
                await asyncio.wait({task},timeout=10)
                if not task.done(): task.cancel()
            await asyncio.gather(task,return_exceptions=True)

    async def test_guided_roundtrip_with_bound_keys(self):
        with tempfile.TemporaryDirectory() as tmp, create_pipe_input() as inp:
            s=GuidedStudio(input=inp,output=SizeOutput(120,35)); s.ws.style['dpi']='100'; s.output_parent=Path(tmp)
            async with self.running(s) as task:
                def dispatch(*keys):
                    for k in keys: s.app.key_processor.feed(KeyPress(k))
                    s.app.key_processor.process_keys()
                async def select(label,check,stage):
                    # Navigate using bound keys, not direct method dispatch.
                    target=next(i for i,o in enumerate(s.items()) if o.label==label)
                    for _ in range((target-s.selected)%len(s.items())): dispatch(Keys.Down)
                    dispatch(Keys.Enter)
                    await self.wait_until(s,task,check,stage)
                await select('Reproduce a scanned chart',lambda:s.page=='d_source','Start reproduction')
                await select('Practice with sample 1',lambda:s.page=='d_axes','Load sample')
                await select('Reconstruct and review',lambda:s.page=='d_review' and not s.busy,'Reconstruct')
                self.assertTrue(s.overlay_path.is_file()); original=s.ws.preview['digitize'].xy.copy()
                await select('Chart appearance',lambda:s.page=='appearance','Appearance')
                await select('Fine laboratory lines',lambda:s.ws.style['line']=='.25','Preset')
                await select('Back',lambda:s.page=='d_review','Back to review')
                np.testing.assert_array_equal(s.ws.preview['digitize'].xy,original)
                await select('I checked the trace - continue to save',lambda:s.page=='export','Review confirmation')
                await select('Save chart and data',lambda:s.page=='done' and not s.busy,'Export source')
                d=s.last_export; self.assertTrue((d/'overlay.png').is_file())
                await select('Use this reconstruction as a template',lambda:s.page=='g_values','Reuse digitized source')
                await select('Maximum load',lambda:s.edit is not None,'Enter physical target')
                dispatch('1','6','5',Keys.Enter); await self.wait_until(s,task,lambda:s.edit is None and s.ws.g['load']=='165','Save target')
                await select('Calculate illustrative curve',lambda:s.page=='g_review' and not s.busy,'Calculate model')
                self.assertAlmostEqual(s.ws.preview['generate'].xy[:,1].max(),165)
                await select('Continue to save',lambda:s.page=='export','Save model setup')
                await select('Save chart and data',lambda:s.page=='done' and not s.busy,'Export illustrative curve')
                g=s.last_export; self.assertNotEqual(g,d); self.assertTrue((g/'generation.json').is_file()); self.assertIn('Template-generated curve (not measured data)',(g/'curve.svg').read_text(encoding='utf-8'))
                await select('Close application',lambda:s.page=='confirm_exit','Exit dialog')
                target=next(i for i,o in enumerate(s.items()) if o.label=='Close application')
                for _ in range((target-s.selected)%len(s.items())): dispatch(Keys.Down)
                dispatch(Keys.Enter); done,_=await asyncio.wait({task},timeout=30); self.assertTrue(done); await task

    async def test_calibration_cursor_menu_enter_uses_selected_action(self):
        with create_pipe_input() as inp:
            s=GuidedStudio(input=inp,output=SizeOutput(120,35)); s.sample_scan(1); s.start_cal()
            async with self.running(s) as task:
                def key(k): s.app.key_processor.feed(KeyPress(k)); s.app.key_processor.process_keys()
                key(Keys.Enter); self.assertEqual(len(s.cal.groups[0]),1)
                key(Keys.Tab); self.assertTrue(s.cal_actions)
                key(Keys.Down); key(Keys.Down); key(Keys.Enter)  # Undo last point via menu.
                self.assertEqual(len(s.cal.groups[0]),0)
                key(Keys.Escape); self.assertFalse(s.cal_actions)
                key(Keys.Escape); self.assertIsNone(s.cal)
                key(Keys.ControlC); self.assertEqual(s.page,'confirm_exit')
                key(Keys.Down); key(Keys.Enter); done,_=await asyncio.wait({task},timeout=30); self.assertTrue(done); await task
