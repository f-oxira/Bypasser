"""Optional regeneration only: python3 with Pillow and DejaVu Sans installed."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

base = Path(__file__).resolve().parent
with (base/'ui.bin').open('wb') as data:
    for scale, style in [(1, ''), (2, '-Bold')]:
        font = ImageFont.truetype(f'DejaVuSans{style}.ttf', 14*scale)
        for code in range(32,127):
            char = chr(code)
            size = 16*scale, 20*scale
            glyph = Image.new('L',size)
            ImageDraw.Draw(glyph).text((0,0),char,fill=255,font=font)
            data.write(bytes([round(font.getlength(char))]))
            data.write(glyph.tobytes())
    mark = Image.open(base/'assets'/'logo.png').convert('RGB').getchannel('R')
    mark = mark.crop(mark.point(lambda p: 255 if p>60 else 0).getbbox())
    data.write(mark.resize((80,80),Image.Resampling.LANCZOS).tobytes())
    # Small monochrome symbols, supersampled and tinted by the framebuffer.
    for name in ['install','lock','folder','terminal','notes','system','network','settings','home','power','user']:
        icon = Image.new('L',(96,96))
        d = ImageDraw.Draw(icon)
        def line(*points): d.line(points,fill=255,width=8,joint='curve')
        def box(coords): d.rounded_rectangle(coords,10,outline=255,width=8)
        if name=='install':
            line(48,8,48,59); line(26,39,48,61,70,39); line(12,57,12,81,84,81,84,57)
        if name=='lock':
            d.arc((26,5,70,55),180,360,fill=255,width=8)
            line(30,29,30,42); line(66,29,66,42); box((15,37,81,87)); line(48,55,48,71)
        if name=='folder':
            line(10,35,10,17,38,17,51,30,82,30); box((6,30,90,80))
        if name=='terminal':
            line(13,19,38,46,13,73); line(43,74,84,74)
        if name=='notes':
            box((15,6,81,90)); line(29,30,68,30); line(29,48,68,48); line(29,66,56,66)
        if name=='system':
            box((5,11,91,70)); line(48,68,48,84); line(28,84,68,84)
        if name=='network':
            for i in range(4): line(14+i*22,84,14+i*22,62-i*18)
        if name=='settings':
            for y,x in [(18,28),(48,66),(78,38)]:
                line(7,y,89,y); d.ellipse((x-11,y-11,x+11,y+11),fill=0,outline=255,width=7)
        if name=='home':
            line(5,47,48,9,91,47); line(19,36,19,84,77,84,77,36)
        if name=='power':
            d.arc((10,10,86,86),-60,240,fill=255,width=9); line(48,2,48,46)
        if name=='user':
            d.ellipse((29,9,67,47),fill=255); d.ellipse((13,55,83,115),fill=255)
        data.write(icon.resize((20,20),Image.Resampling.LANCZOS).tobytes())
    mono = ImageFont.truetype('DejaVuSansMono.ttf',13)
    for code in range(32,127):
        glyph = Image.new('L',(8,16))
        ImageDraw.Draw(glyph).text((0,0),chr(code),fill=255,font=mono)
        data.write(glyph.tobytes())
