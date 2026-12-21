"""Original high contrast type target for the private signal preview."""
from PIL import Image, ImageDraw, ImageFont
import numpy as np

def ident():
    y,x=np.mgrid[-216:216,-384:384]
    r=np.hypot(x*.8,y)
    a=np.arctan2(y,x)
    tone=28+108*(.5+.5*np.cos(.145*r+5*a))**2
    img=Image.fromarray(tone.astype('uint8'))
    text=Image.new('L',(1600,500))
    draw=ImageDraw.Draw(text)
    font=ImageFont.truetype('DejaVuSans-Bold.ttf',310)
    draw.text((0,0),'CLUB66',font=font,fill=255,stroke_width=3)
    mask=text.crop(text.getbbox()).resize((728,234),Image.Resampling.LANCZOS)
    img.paste(0,(24,109),mask)
    img.paste(237,(19,98),mask)
    return img.convert('RGB')
