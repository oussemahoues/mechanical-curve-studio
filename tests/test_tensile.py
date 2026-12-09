"""Tensile scenario transfer is separate from measured/digitized curves."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from prompt_toolkit.input import create_pipe_input
from studio.tensile import SCHEMA, STATUS, read_scenarios, transfer, calculator_path
from studio.guided import GuidedStudio
from test_studio import SizeOutput


def sample():
    def val(v,u,mode='fixed'): return {'value':v,'unit':u,'mode':mode}
    return {'schema_version':SCHEMA,'data_status':STATUS,'material':{'name':'Training plate'},'specimens':[
        {'id':'T01','values':{'s':val(300,'mm²'),'rm':val(485,'MPa'),'fm':val(145.5,'kN','calculated'),'a':val(30,'%'),'lu':val(127,'mm')},'checks':{'errors':[]}}]}

class TensileTests(unittest.TestCase):
    def fixture(self,p,d=None):
        p.write_text(json.dumps(sample() if d is None else d),encoding='utf-8');return p
    def test_bundle_and_valid_transfer(self):
        self.assertIn('Export specimen to Curve Studio',calculator_path().read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as tmp:
            p=self.fixture(Path(tmp)/'training.json'); c=transfer(read_scenarios(p),0)
            self.assertEqual(c['maximum_load_kN'],145.5); self.assertEqual(len(c['source_sha256']),64)
            self.assertNotIn('fracture_displacement',c)
    def test_calculator_job_exchange_bundle_and_browser_export(self):
        p=calculator_path(); html=p.read_text(encoding='utf-8')
        self.assertIn('plate-tensile-job/1.0',html)
        self.assertIn('id="jobValidate"',html)
        folder=p.parent/'job_exchange'
        for name in ('plate_tensile_job.schema.json','plate_tensile_job_template.json','example_calculation_review.json','tensile_job_llm_prompt.txt','README.md'):
            self.assertTrue((folder/name).is_file(),name)
        template=json.loads((folder/'plate_tensile_job_template.json').read_text(encoding='utf-8'))
        self.assertEqual(template['schema_version'],'plate-tensile-job/1.0')
        self.assertAlmostEqual(transfer(read_scenarios(folder/'example_curve_handoff.json'),0)['maximum_load_kN'],145.5)
    def test_bad_schema_diagnostics_units_and_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bad.json'
            d=sample();d['data_status']='MEASURED';self.fixture(p,d)
            with self.assertRaises(ValueError): read_scenarios(p)
            for edit in (lambda r:r['checks']['errors'].append('Conflict'),lambda r:r['values']['fm'].update(unit='N'),lambda r:r['values']['fm'].update(value=200),lambda r:r['values']['fm'].update(value=True)):
                d=sample();edit(d['specimens'][0]);self.fixture(p,d)
                with self.assertRaises(ValueError): transfer(read_scenarios(p),0)
    def test_explicit_application_keeps_digitization_and_exports_context(self):
        with tempfile.TemporaryDirectory() as tmp,create_pipe_input() as inp:
            root=Path(tmp);s=GuidedStudio(input=inp,output=SizeOutput(120,35));s.sample_scan(1)
            original=copy.deepcopy(s.ws.d);s.ws.g['load']='200';s.open_tensile();s.import_tensile(self.fixture(root/'scenario.json'))
            self.assertEqual(s.ws.g['load'],'200');self.assertEqual(s.page,'tensile_select')
            s.apply_tensile(0);self.assertEqual(s.page,'g_template');self.assertEqual(s.ws.d,original)
            self.assertEqual(s.ws.g['load'],'145.5');self.assertEqual(s.ws.g['peak'],'');self.assertEqual(s.ws.g['fracture'],'')
            s.select_template(1);s.ws.style['dpi']='100';s.ws.g['output']=str(root/'curve')
            dest=s.ws.export('generate');meta=json.loads((dest/'generation.json').read_text())
            self.assertAlmostEqual(meta['model_anchors']['peak_load_kN'],145.5)
            self.assertEqual(meta['tensile_scenario_context']['specimen_id'],'T01')
            self.assertIn('Template-generated curve (not measured data)',(dest/'curve.svg').read_text())
            s.new_job('generate');self.assertIsNone(s.ws.tensile_context)
