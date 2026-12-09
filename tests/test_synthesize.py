import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from synthesize import read_template,model_curve,SYNTHETIC

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.xy,self.cfg,self.p,self.d=read_template(ROOT/'examples/result_1/points.csv',ROOT/'examples/curve_1.json')
    def model(self,**kw):
        return model_curve(self.xy,self.cfg,self.p,self.d,**kw)
    def test_exact_anchors(self):
        a,limits,method=self.model(peak_load=165,peak_displacement=22,fracture_displacement=38,x_max=42.5,y_max=180)
        np.testing.assert_allclose(a[self.p],[22,165],atol=1e-10)
        self.assertAlmostEqual(a[self.d,0],38)
        self.assertEqual(limits,[42.5,180])
        self.assertEqual(len(a),len(self.xy))
        self.assertEqual(np.argmax(a[:,1]),self.p)
        self.assertEqual(method,'two_anchor_piecewise_x_scaling')
    def test_single_value_and_auto_limits(self):
        a,lim,_=self.model(peak_load=200)
        np.testing.assert_allclose(a[:,0],self.xy[:,0])
        self.assertAlmostEqual(a[:,1].max(),200)
        self.assertTrue(np.all(np.array(lim)>=a.max(axis=0)))
    def test_axis_only_scaling(self):
        a,lim,_=self.model(scale_to_axes=True,x_max=45.22,y_max=183.4)
        np.testing.assert_allclose(a/lim,self.xy/[self.cfg['x_max'],self.cfg['y_max']],atol=1e-12)
    def test_single_fracture_anchor(self):
        a,lim,_=self.model(fracture_displacement=39.5)
        self.assertAlmostEqual(a[self.d,0],39.5)
        np.testing.assert_allclose(a[:,1],self.xy[:,1])
    def test_invalid_inputs(self):
        for targets in ({'peak_load':0},{'peak_load':float('nan')},{'peak_load':200,'y_max':180},{'fracture_displacement':20,'peak_displacement':25},{'scale_to_axes':True,'x_max':40},{'scale_to_axes':True,'x_max':40,'y_max':200,'peak_load':150},{}):
            with self.subTest(targets=targets),self.assertRaises(ValueError): self.model(**targets)
    def test_render_retains_synthetic_label(self):
        # Re-render using original calibration, not synthetic render_config:
        # CSV provenance must still force the warning.
        with tempfile.TemporaryDirectory() as tmp:
            cfg=json.loads((ROOT/'examples/generated_demo/render_config.json').read_text()); cfg.pop('data_kind')
            conf=Path(tmp)/'config.json'; conf.write_text(json.dumps(cfg))
            subprocess.run([sys.executable,str(ROOT/'digitize.py'),'render',str(ROOT/'examples/generated_demo/points.csv'),'--config',str(conf),'--out',tmp],check=True,capture_output=True)
            svg=(Path(tmp)/'curve.svg').read_text()
            self.assertIn('Template-generated curve (not measured data)',svg)
            self.assertNotIn('SIMULATED / ILLUSTRATIVE',svg)
            self.assertNotIn('#9c3333',svg)
            self.assertNotIn('>NOT MEASURED DATA<',svg)
            self.assertIn('<desc>Synthetic template-scaled',svg)

if __name__=='__main__': unittest.main()
