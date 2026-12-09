import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from digitize import homography,transform,trace_segment,reconstruct,image_rgb
import json

class DigitizerTests(unittest.TestCase):
    def test_projective_calibration(self):
        corners=[[12,212],[304,208],[301,10],[10,15]]
        result=transform(np.array(corners),homography(corners,30,150))
        np.testing.assert_allclose(result,[[0,0],[30,0],[30,150],[0,150]],atol=1e-8)

    def test_ridge_x(self):
        yy,xx=np.indices((200,200)); truth=lambda x: 36+0.003*(x-100)**2
        f=25*np.exp(-((yy-truth(xx))**2)/(2*.9**2))
        p,_,_,m=trace_segment(f,{'mode':'ridge_x','points':[[20,truth(20)],[100,40],[180,truth(180)]],'band_px':8})
        self.assertLess(np.sqrt(np.mean((p[:,1]-truth(p[:,0]))**2)),.6)
        self.assertEqual(m['band_edge_points'],0)

    def test_vertical_ridge(self):
        yy,xx=np.indices((200,200)); truth=lambda y: 120+.01*y
        f=25*np.exp(-((xx-truth(yy))**2)/(2*.9**2))
        p,_,_,_=trace_segment(f,{'mode':'ridge_y','points':[[truth(10),10],[truth(180),180]],'band_px':3})
        self.assertLess(np.max(np.abs(p[:,0]-truth(p[:,1]))),.4)

    def test_example_scans(self):
        base=Path(__file__).resolve().parents[1]/'examples'
        for i in (1,2):
            cfg=json.loads((base/f'curve_{i}.json').read_text())
            p,xy,labels,contrast,metrics=reconstruct(image_rgb(base/f'scan_{i}.webp'),cfg)
            self.assertEqual(len(p),len(labels)); self.assertTrue(np.isfinite(xy).all())
            self.assertAlmostEqual(xy[:,1].max(), (143.59 if i==1 else 175.98), delta=1.0)
            self.assertTrue(all(m.get('band_edge_points',0)==0 for m in metrics))
            self.assertIn('estimated_manual',labels)

if __name__=='__main__': unittest.main()
