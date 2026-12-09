"""Regression tests for the independent appearance pane and real exports."""
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np
from studio.appearance import check_style, WEIGHTS, PRESETS, weights
from studio.core import Workspaces
from digitize import render_chart
from synthesize import SYNTHETIC


def strokes(svg, color):
    root=ET.parse(svg).getroot()
    matches=[]
    for elem in root.iter():
        css=dict(part.strip().split(':',1) for part in elem.get('style','').split(';') if ':' in part)
        css={k.strip():v.strip() for k,v in css.items()}
        if css.get('stroke')==color:
            matches.append(float(css.get('stroke-width','1')))
    return matches


class AppearanceTests(unittest.TestCase):
    def test_style_roundtrip_and_validation(self):
        w=Workspaces(); w.apply_preset('fine lab'); w.set_style('major_grid','0.35')
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'appearance.json'
            w.save_style(target); saved=check_style(w.style)
            w.apply_preset('bold print'); w.load_style(target)
            self.assertEqual(check_style(w.style),saved)
            with self.assertRaises(FileExistsError): w.save_style(target)
            for k,v in [('line','0'),('axis','-1'),('major_grid','nan'),('minor_grid','5.1'),('tick','-0.1')]:
                with self.assertRaises(ValueError): w.set_style(k,v)
                self.assertEqual(check_style(w.style),saved)
        self.assertEqual(weights({})['major_grid_width'],.55)

    def test_svg_weights_and_hidden_grid(self):
        w=Workspaces(); p=w.refresh('generate'); w.style.update(dpi='100',line='.37',axis='.63',major_grid='.21',minor_grid='.13',tick='.47')
        cfg={'x_max':p.limits[0],'y_max':p.limits[1],**check_style(w.style),'data_kind':SYNTHETIC}
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp); render_chart(p.xy,cfg,out)
            self.assertIn(.37,strokes(out/'curve.svg','#171717'))
            self.assertIn(.21,strokes(out/'curve.svg','#b9b9b9'))
            self.assertIn(.13,strokes(out/'curve.svg','#dedede'))
            self.assertIn(.63,strokes(out/'curve.svg','#000000'))
            self.assertIn(.47,strokes(out/'curve.svg','#000000'))
            self.assertTrue((out/'curve.png').stat().st_size>0)
            cfg.update(major_grid_width=0,minor_grid_width=0,tick_width=0)
            render_chart(p.xy,cfg,out)
            self.assertFalse(strokes(out/'curve.svg','#b9b9b9'))
            self.assertFalse(strokes(out/'curve.svg','#dedede'))
            self.assertIn('Template-generated curve (not measured data)',(out/'curve.svg').read_text())

    def test_shared_style_exports_preserve_coordinates(self):
        w=Workspaces(); w.style.update(dpi='100'); before_d=w.refresh('digitize'); before_g=w.refresh('generate')
        w.apply_preset('fine lab'); w.set_style('major_grid','0');
        self.assertIs(w.preview['digitize'],before_d); self.assertIs(w.preview['generate'],before_g)
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); w.d['output']=str(base/'d'); w.g['output']=str(base/'g')
            d=w.export('digitize'); g=w.export('generate')
            np.testing.assert_array_equal(w.preview['digitize'].xy,before_d.xy)
            np.testing.assert_array_equal(w.preview['generate'].xy,before_g.xy)
            for folder,config in [(d,'calibration.json'),(g,'render_config.json')]:
                data=json.loads((folder/config).read_text())
                self.assertEqual(data['line_width'],.25); self.assertEqual(data['major_grid_width'],0)
                self.assertIn(.25,strokes(folder/'curve.svg','#171717'))
                self.assertFalse(strokes(folder/'curve.svg','#b9b9b9'))
                self.assertIn(.12,strokes(folder/'curve.svg','#dedede'))
