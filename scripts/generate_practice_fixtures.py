#!/usr/bin/env python3
"""Generate independent, explicitly synthetic practice inputs and derived examples.
No laboratory data, source images or measured traces are used by this script.
"""
from pathlib import Path
import os,sys,json
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from scipy.interpolate import PchipInterpolator
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT)); os.chdir(ROOT)
from digitize import digitize
from synthesize import generate
EX=Path('examples')
S=3; W,H=920,860; L,R,T,B=74,872,54,795

def fixture(n, xmax, ymax, init, main, drop, tail):
    im=Image.new('RGB',(W*S,H*S),'white'); dr=ImageDraw.Draw(im)
    def line(pts,color,width): dr.line([(round(x*S),round(y*S)) for x,y in pts],fill=color,width=max(1,round(width*S)),joint='curve')
    def text(x,y,s,anchor='la',size=15):
        try: font=ImageFont.truetype('DejaVuSans.ttf',size*S)
        except OSError: font=ImageFont.load_default(size=size*S)
        dr.text((round(x*S),round(y*S)),s,font=font,fill='#202020',anchor=anchor)
    for i in range(11):
        x=L+(R-L)*i/10; y=B-(B-T)*i/10; c='#bcbcbc' if i%2==0 else '#dddddd'
        line([(x,T),(x,B)],c,.7); line([(L,y),(R,y)],c,.7)
        if i%2==0: text(x,B+18,f'{xmax*i/10:.2f}','mt'); text(L-8,y,f'{ymax*i/10:.2f}','rm')
    line([(L,T),(R,T),(R,B),(L,B),(L,T)],'#777777',.8)
    text(L,16,'kN'); text(R+8,B+18,'mm'); text((L+R)/2,16,f'SYNTHETIC PRACTICE SCAN {n} - NOT MEASURED DATA','ma',18)
    x=np.linspace(main[0][0],main[-1][0],1800); y=PchipInterpolator(*np.asarray(main).T)(x)
    line(init,'#282828',1.3); line(list(zip(x,y)),'#282828',1.3)
    line(drop,'#282828',1.3); line(tail,'#282828',1.3)
    im=im.resize((W,H),Image.Resampling.LANCZOS); im.save(EX/f'scan_{n}.webp',lossless=True)
    cfg={'source_kind':'synthetic_practice_fixture','image_size_px':[W,H],'corners_px':[[L,B],[R,B],[R,T],[L,T]],'x_max':xmax,'y_max':ymax,'title':f'Synthetic practice curve {n}', 'dpi':160,
        'segments':[{'mode':'manual','name':'initial rise','points':init},{'mode':'ridge_x','name':'main curve','points':main,'band_px':7,'smooth_window_px':15},{'mode':'ridge_y','name':'terminal drop','points':drop,'band_px':5,'smooth_window_px':15},{'mode':'manual','name':'terminal tail','points':tail}]}
    (EX/f'curve_{n}.json').write_text(json.dumps(cfg,indent=2)+'\n')
    digitize(EX/f'scan_{n}.webp',EX/f'curve_{n}.json',EX/f'result_{n}')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=Path('examples-generated'))
    EX=parser.parse_args().out
    if EX.exists() and any(EX.iterdir()): parser.error('Choose a new or empty output directory')
    EX.mkdir(parents=True,exist_ok=True)
    fixture(1,40.,160.,[[L,B],[L+3,445],[L+7,322],[L+20,310]],[[L+20,310],[155,251],[235,202],[340,165],[465,138],[560,130],[640,137],[715,175],[775,240],[820,340]],[[820,340],[821,510],[822,680],[823,791]],[[823,791],[838,791]])
    fixture(2,45.,200.,[[L,B],[L+4,500],[L+8,360],[L+22,350]],[[L+22,350],[165,275],[255,218],[360,167],[470,148],[580,143],[670,164],[745,222],[800,310]],[[800,310],[801,500],[802,680],[804,790]],[[804,790],[825,790]])
    generate(EX/'result_1/points.csv',EX/'curve_1.json',EX/'generated_demo',peak_load=165.,peak_displacement=22.,fracture_displacement=38.,x_max=42.5,y_max=180.)
