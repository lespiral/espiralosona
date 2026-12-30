#!/usr/bin/env python3
"""Genera les imatges de compartir (1200×630) de data/compartir.json a src/img/compartir/.

Ús:  python3 tools/genera-imatges-compartir.py   (cal Pillow, Playwright i Chrome a /usr/bin/google-chrome)

Plantilla: document «107 Plantilla de les imatges de compartir d'El Trabajo», amb el color i les lletres d'Osona.
En canviar una imatge ja publicada, fes servir un nom de fitxer nou (WhatsApp guarda l'antiga).
"""
import json, base64, io, os
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

R = str(Path(__file__).resolve().parent.parent) + "/"
F = R + "src/img/fotos/"
items = [dict(id=v["file"], lab=v["label"], title=v["title"], sec=v["section"], photo=v["photo"], fx=v["focus"])
         for v in json.load(open(R + "data/compartir.json", encoding="utf-8")).values()]
def crop(it):
    im=Image.open(F+it['photo']).convert('RGB');w,h=im.size
    cw=round(h*610/630)
    if cw<=w:
        x=min(max(round(w*it['fx']/100-cw/2),0),w-cw); im=im.crop((x,0,x+cw,h))
    else:
        ch=round(w*630/610);y=round((h-ch)*.4);im=im.crop((0,y,w,y+ch))
    return im.resize((610,630),Image.LANCZOS)
b64=lambda b,m:f'data:{m};base64,'+base64.b64encode(b).decode()
def uri(p,m): return b64(open(p,'rb').read(),m)
def render():
    fonts=''.join(f"@font-face{{font-family:{n};src:url({uri(R+'src/fonts/'+f,'font/woff')});font-weight:{w}}}" for n,f,w in [('P','playfair-display-400-600.woff','400 600'),('I','inter-300-600.woff','300 600')])
    logo=uri(R+'src/img/logo-espiral.png','image/png')
    with sync_playwright() as p:
        br=p.chromium.launch(executable_path='/usr/bin/google-chrome');pg=br.new_page(viewport={'width':1200,'height':630})
        for it in items:
            n=len(it['title']); size=50 if n<40 else 42 if n<60 else 36
            buf=io.BytesIO();crop(it).save(buf,'PNG')
            a='position:absolute;white-space:nowrap;'
            pg.set_content(f"""<meta charset=utf-8><style>{fonts}body{{margin:0;width:1200px;height:630px;background:#173a6b;position:relative;overflow:hidden}}div,img{{position:absolute;box-sizing:border-box}}</style>
<img src="{b64(buf.getvalue(),'image/png')}" style="left:590px;top:0;width:610px;height:630px">
<div style="left:0;top:0;width:590px;height:630px;background:#173a6b"></div>
<div id=lab style="{a}left:52px;top:56px;font:600 19px/1.4 I;letter-spacing:.06em;text-transform:uppercase;color:#c6daf2">{it['lab']}</div>
<div style="left:52px;top:107px;width:72px;height:5px;background:#5aa9e6"></div>
<div id=t style="left:52px;top:144px;width:500px;font:600 {size}px/1.16 P;letter-spacing:-.01em;color:#fff">{it['title']}</div>
<div style="left:52px;top:532px;width:54px;height:54px;border-radius:50%;background:#fff"></div><img src="{logo}" style="left:61px;top:541px;width:36px;height:36px">
<div style="{a}left:124px;top:533px;font:600 23px/1.2 P;color:#fff">L'Espiral d'Osona</div>
<div style="{a}left:124px;top:561px;font:600 18px/1.4 I;color:#c6daf2">{it['sec']}</div>""")
            pg.evaluate('document.fonts.ready')
            assert pg.evaluate("document.getElementById('t').offsetTop+document.getElementById('t').offsetHeight")<500,it['id']
            png=pg.screenshot();im=Image.open(io.BytesIO(png)).convert('RGB');out=R+'src/img/'+it['id']; os.makedirs(os.path.dirname(out),exist_ok=True)
            for q in (88,84,80,76,72):
                im.save(out,quality=q,progressive=True,optimize=True)
                if os.path.getsize(out)<290000: break
            print(out,os.path.getsize(out),im.size)
        br.close()


if __name__ == "__main__":
    render()
