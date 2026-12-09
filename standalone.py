#!/usr/bin/env python3
"""Entry point for the frozen console application and source smoke testing."""
from __future__ import annotations
import csv
import json
import math
import sys
import tempfile
import traceback
from pathlib import Path
from studio import __version__
from studio.runtime import app_root, frozen


def verify(condition, message):
    if not condition:
        raise RuntimeError(message)


def self_test(require_frozen=False, report_path=None):
    """Headless actual numerical/rendering round trip; no network or external Python."""
    import numpy as np
    import scipy
    import PIL
    from PIL import Image
    import matplotlib
    import prompt_toolkit
    from studio.core import Workspaces, EX, load_json
    from studio.tui import Studio  # noqa: F401: include expert UI imports in the test
    from studio.guided import GuidedStudio  # noqa: F401: include guided UI imports in the test
    from synthesize import SYNTHETIC
    if require_frozen:
        verify(frozen(), 'Expected a bundled executable, not a source interpreter.')
        internal = Path(sys._MEIPASS).resolve()
        for mod in (np, scipy, PIL, matplotlib, prompt_toolkit):
            verify(Path(mod.__file__).resolve().is_relative_to(internal), f'{mod.__name__} loaded outside bundled runtime')
    verify(EX.is_dir(), 'Missing examples folder beside the application.')
    from studio.tensile import calculator_path, read_scenarios, transfer
    calculator=calculator_path()
    html=calculator.read_text(encoding='utf-8')
    verify('plate-tensile-job/1.0' in html and 'Export specimen to Curve Studio' in html,
           'Bundled calculator does not support editable jobs and curve transfer.')
    job_exchange=calculator.parent/'job_exchange'
    for name in ('README.md','plate_tensile_job.schema.json','plate_tensile_job_template.json',
                 'example_calculation_review.json','tensile_job_llm_prompt.txt','example_curve_handoff.json'):
        verify((job_exchange/name).is_file(),f'Missing job exchange resource: {name}')
    example=transfer(read_scenarios(job_exchange/'example_curve_handoff.json'),0)
    verify(math.isclose(example['maximum_load_kN'],145.5,abs_tol=1e-8),'Tensile calculator specimen transfer failed')
    details=[]
    with tempfile.TemporaryDirectory(prefix='curve-studio-selftest-') as tmp:
        base=Path(tmp)
        w=Workspaces()
        w.style.update(dpi='100')
        for n in (1,2):
            w.example(n,'digitize')
            w.d['output']=str(base/f'digitized_{n}')
            d=w.export('digitize')
            quality=load_json(d/'quality.json')
            verify(quality['points']>1000, 'Too few digitized points')
            verify(quality['status']=='review_required', 'Source review status lost')
            w.g.update(template=str(d/'points.csv'),config=str(d/'calibration.json'),
                       mode='anchors',load='165',peak='22',fracture='38',xmax='42.5',ymax='180',
                       output=str(base/f'generated_{n}'))
            g=w.export('generate')
            meta=load_json(g/'generation.json')
            for k,v in {'peak_load_kN':165.,'peak_displacement_mm':22.,'fracture_onset_displacement_mm':38.}.items():
                verify(math.isclose(meta['model_anchors'][k],v,abs_tol=1e-8),f'Target mismatch: {k}')
            verify(meta['axes']=={'x_max_mm':42.5,'y_max_kN':180.0},'Axis target mismatch')
            verify(meta['data_kind']==SYNTHETIC,'Generated provenance lost')
            with (g/'points.csv').open(encoding='utf-8',newline='') as f:
                rows=list(csv.DictReader(f))
            verify(bool(rows) and all(r['provenance']==SYNTHETIC for r in rows),'CSV provenance lost')
            verify('Template-generated curve (not measured data)' in (g/'curve.svg').read_text(encoding='utf-8'),'SVG provenance caption missing')
            for image in (d/'curve.png',d/'overlay.png',g/'curve.png'):
                with Image.open(image) as im:
                    im.verify()
            details.append({'example':n,'digitized_points':quality['points'],'generated_points':len(rows),'result':'PASS'})
    report={'result':'PASS','version':__version__,'frozen':frozen(),
                      'app_root':str(app_root()),'runtime':sys.version.split()[0],
                      'dependencies':{m.__name__:m.__version__ for m in (np,scipy,PIL,matplotlib,prompt_toolkit)},
                      'examples':details, 'tensile_job_exchange':{'result':'PASS','calculator':'4.1','sample_maximum_load_kN':example['maximum_load_kN']}}
    text=json.dumps(report,indent=2)
    if report_path is not None:
        Path(report_path).write_text(text,encoding='utf-8')
    print(text)
    return 0


def main(argv=None):
    args=list(sys.argv[1:] if argv is None else argv)
    if args==['--version']:
        print(f'Mechanical Curve Studio {__version__}')
        return 0
    if args and args[0]=='--self-test':
        import argparse
        p=argparse.ArgumentParser(description='Run the bundled-runtime round trip')
        p.add_argument('--require-frozen',action='store_true')
        p.add_argument('--report',type=Path)
        opts=p.parse_args(args[1:])
        try:
            return self_test(opts.require_frozen,opts.report)
        except Exception:
            traceback.print_exc()
            return 1
    if args and args[0]=='--cli':
        if frozen() and len(args)>1 and args[1]=='calibrate':
            print('Desktop mouse calibration is not bundled. Open the TUI, choose Reproduce a scanned chart, then mark corners and guide points.',file=sys.stderr)
            return 2
        from digitize import main as cli_main
        sys.argv=[sys.argv[0]+' --cli',*args[1:]]
        cli_main()
        return 0
    from studio.tui import main as tui_main
    sys.argv=[sys.argv[0],*args]
    tui_main()
    return 0


if __name__=='__main__':
    sys.exit(main())
