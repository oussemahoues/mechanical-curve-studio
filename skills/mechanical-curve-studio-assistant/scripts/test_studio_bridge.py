#!/usr/bin/env python3
"""Test the adapter using actual Studio modules and synthetic examples."""
import argparse, hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
p=argparse.ArgumentParser(); p.add_argument('--studio-root',required=True,type=Path); args,remaining=p.parse_known_args(); ROOT=args.studio_root.resolve(); BRIDGE=Path(__file__).resolve().with_name('studio_bridge.py'); SAMPLE=ROOT/'tools/job_exchange/example_curve_handoff.json'; EDITABLE=ROOT/'tools/job_exchange/example_calculation_review.json'
class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.dir=Path(self.tmp.name); self.job=self.dir/'job.json'; self.job.write_bytes(SAMPLE.read_bytes()); self.out=self.dir/'out'
    def tearDown(self): self.tmp.cleanup()
    def mutate(self,fn):
        d=json.loads(self.job.read_text(encoding='utf-8')); fn(d); self.job.write_text(json.dumps(d),encoding='utf-8')
    def run_bridge(self,*a,job=None,root=ROOT):
        return subprocess.run([sys.executable,str(BRIDGE),'--studio-root',str(root),'--job',str(job or self.job),*map(str,a)],capture_output=True,text=True,timeout=90)
    def generate(self,*flags): return self.run_bridge('generate','--specimen','T01','--reference','1','--out',self.out,*flags)
    def blocked(self,r,word):
        self.assertNotEqual(r.returncode,0,r.stdout); self.assertIn(word,(r.stdout+r.stderr).lower()); self.assertFalse(self.out.exists())
    def test_inspect(self):
        r=self.run_bridge('inspect'); self.assertEqual(r.returncode,0,r.stderr); d=json.loads(r.stdout); self.assertEqual(d['specimens'][0]['transfer']['maximum_load_kN'],145.5); self.assertEqual(d['specimens'][0]['source_review'],'recorded_expectations_agree')
    def test_real_native_export(self):
        r=self.generate('--peak-displacement','20','--fracture-displacement','28','--preset','fine lab'); self.assertEqual(r.returncode,0,r.stderr); d=json.loads(r.stdout); m=json.loads((self.out/'generation.json').read_text()); self.assertEqual(m['tensile_scenario_context']['source_sha256'],hashlib.sha256(self.job.read_bytes()).hexdigest()); self.assertAlmostEqual(m['model_anchors']['peak_load_kN'],145.5); self.assertAlmostEqual(m['model_anchors']['peak_displacement_mm'],20); self.assertAlmostEqual(m['model_anchors']['fracture_onset_displacement_mm'],28); self.assertEqual(json.loads((self.out/'render_config.json').read_text())['line_width'],.25); self.assertEqual(d['selected_specimen'],'T01'); self.assertTrue((self.out/'curve.svg').is_file()); self.assertTrue((self.out/'curve.png').is_file()); original=(self.out/'generation.json').read_bytes(); r2=self.generate('--peak-displacement','20'); self.assertNotEqual(r2.returncode,0); self.assertEqual(original,(self.out/'generation.json').read_bytes())
    def test_reference_geometry(self):
        r=self.generate('--retain-reference-displacement'); self.assertEqual(r.returncode,0,r.stderr); m=json.loads((self.out/'generation.json').read_text()); self.assertAlmostEqual(m['model_anchors']['peak_displacement_mm'],m['template_anchors']['peak_displacement_mm'])
    def test_editable_job_redirect(self): self.blocked(self.run_bridge('inspect',job=EDITABLE),'editable job')
    def test_difference(self):
        self.mutate(lambda d:d['specimens'][0]['job_review']['expectations'][0].update(status='Difference',expected=55)); self.blocked(self.generate('--retain-reference-displacement'),'difference')
    def test_stale_review(self):
        self.mutate(lambda d:d['specimens'][0]['job_review']['expectations'][0].update(actual=500)); self.blocked(self.generate('--retain-reference-displacement'),'inconsistent')
    def test_bad_force(self):
        self.mutate(lambda d:d['specimens'][0]['values']['fm'].update(value=99)); self.blocked(self.generate('--retain-reference-displacement'),'does not agree')
    def test_missing_horizontal_choice(self): self.blocked(self.generate(),'displacement')
    def test_both_horizontal_choices(self): self.blocked(self.generate('--peak-displacement','20','--retain-reference-displacement'),'displacement')
    def test_bad_anchor_order(self): self.blocked(self.generate('--peak-displacement','28','--fracture-displacement','20'),'precede')
    def test_clipped_axis(self): self.blocked(self.generate('--retain-reference-displacement','--y-max','100'),'clip')
    def test_missing_engine(self): self.blocked(self.run_bridge('inspect',root=self.dir),'source checkout')
    def test_legacy_review_absent(self):
        self.mutate(lambda d:d['specimens'][0].pop('job_review')); r=self.run_bridge('inspect'); self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout)['specimens'][0]['source_review'],'not_recorded')
    def test_wrong_id(self): self.blocked(self.run_bridge('generate','--specimen','wrong','--reference','1','--retain-reference-displacement','--out',self.out),'unknown specimen')
    def test_duplicate_json(self):
        self.job.write_text('{"schema_version":"a","schema_version":"b"}'); self.blocked(self.run_bridge('inspect'),'duplicate json key')
if __name__=='__main__': unittest.main(argv=[sys.argv[0],*remaining],verbosity=2)
