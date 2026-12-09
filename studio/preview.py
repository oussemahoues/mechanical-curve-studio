"""Unicode/ASCII terminal plots and pixel-aware scan views."""
from __future__ import annotations
import numpy as np
from PIL import Image,ImageDraw


def chart(xy, limits, width=60,height=17, ascii_only=False):
    width=max(16,width); height=max(6,height)
    xmax,ymax=limits
    # Two columns x four rows per braille cell, rasterize segments including steep transitions.
    w,h=2*(width-9),4*(height-2)
    im=Image.new('1',(w,h)); d=ImageDraw.Draw(im)
    pts=np.asarray(xy)*[(w-1)/xmax,-(h-1)/ymax]+[0,h-1]
    pts=np.clip(pts,-max(w,h)*4,max(w,h)*4).astype(int)
    d.line([tuple(p) for p in pts],fill=1,width=1)
    a=np.asarray(im,dtype=np.uint8); blocks=a.reshape(h//4,4,w//2,2)
    mask=np.sum(blocks*np.array([[1,8],[2,16],[4,32],[64,128]])[None,:,None,:],axis=(1,3))
    lines=[]
    for i,row in enumerate(mask):
        label=f'{ymax*(1-i/max(1,len(mask)-1)):7.2f}' if i in (0,len(mask)//2,len(mask)-1) else ' '*7
        lines.append(label+' |'+''.join(('*' if ascii_only else chr(0x2800+int(c))) if c else ' ' for c in row))
    lines.append(' '*8+'+'+'-'*(w//2))
    end=f'{xmax:g} mm'; lines.append(' '*9+'0'+end.rjust(max(1,w//2-1)))
    return lines


def scan_view(rgb,cursor,zoom,width,height,groups=(),overlay=None):
    """Show dark-ink density, marked points, cursor. Pixel crop follows cursor at zoom > 1."""
    width=max(width,16); height=max(height,6); H,W=rgb.shape[:2]
    cx,cy=cursor
    cw=min(W,max(4,int(W/zoom))); ch=min(H,max(4,int(H/zoom)))
    left=max(0,min(W-cw,int(cx-cw/2))); top=max(0,min(H-ch,int(cy-ch/2)))
    gray=Image.fromarray(rgb[top:top+ch,left:left+cw]).convert('L')
    a=np.asarray(gray.resize((width*2,height*4),Image.Resampling.BOX),dtype=float)
    # High contrast thin lines are more visible in this adaptive-density preview.
    base=np.percentile(a,90); ink=np.clip((base-a)/max(12,(base-np.percentile(a,4))),0,1)
    shade=ink.reshape(height,4,width,2).max(axis=(1,3))
    chars=np.array(list(' .:-=+*#%@'))[np.clip((shade*9).astype(int),0,9)]
    def coord(p):
        x,y=p; return int((x-left)*width/cw),int((y-top)*height/ch)
    if overlay is not None:
        for p in overlay:
            x,y=coord(p)
            if 0<=x<width and 0<=y<height: chars[y,x]='o'
    for g in groups:
        for p in g:
            x,y=coord(p)
            if 0<=x<width and 0<=y<height: chars[y,x]='x'
    x,y=coord(cursor)
    if 0<=x<width and 0<=y<height: chars[y,x]='+'
    return [''.join(row) for row in chars],f'Crop x={left}..{left+cw-1}, y={top}..{top+ch-1} | + cursor / x guide / o trace'
