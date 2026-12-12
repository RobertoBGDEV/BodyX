"""Two explanations of one photograph, measured under a second light. NumPy and Pillow."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

size = 220
y, x = np.mgrid[-1:1:complex(size), -1:1:complex(size)]
def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)
height = .028 * np.cos(14*x + 8*y + 1.8*np.sin(3*y)) + .032*np.sin(7*y - 5*x)
dy, dx = np.gradient(height, 2/(size-1))
normal = unit(np.stack([-dx, -dy, np.ones_like(x)], axis=-1))
flat = np.zeros_like(normal)
flat[...,2] = 1
tone = .91 + .07*np.cos(3*x + 2*y)
albedo = tone[...,None] * np.array([.33,.21,.11])
def irradiance(normals, xyz):
    return .12 + .88*np.maximum(0, normals @ unit(np.array(xyz, dtype=float)))
def srgb(linear):
    return np.where(linear<=.0031308,12.92*linear,1.055*np.maximum(linear,0)**(1/2.4)-.055)
left, right = [-.82,.12,.56],[.82,.12,.56]
observed = albedo * irradiance(normal, left)[...,None]
baked = observed / irradiance(flat, left)[...,None]
targets = [observed, albedo * irradiance(normal, right)[...,None]]
predictions = [baked * irradiance(flat, light)[...,None] for light in (left,right)]
errors = [float(np.mean(np.abs(a-b))) for a,b in zip(targets,predictions)]
canvas = Image.new('RGB',(610,266),'#f4f3ef'); draw=ImageDraw.Draw(canvas)
font=ImageFont.truetype('/usr/share/fonts/truetype/open-sans/OpenSans-Semibold.ttf',14)
for j,(lab,im) in enumerate([('Reference', targets[0]),('Flat + baked color',predictions[0])]):
    draw.text((16,65+j*112),lab,font=font,fill='#202828')
for j,items in enumerate([targets,predictions]):
    for i,im in enumerate(items):
        px=(np.clip(srgb(im),0,1)*255+.5).astype('uint8')
        canvas.paste(Image.fromarray(px[60:158]),(136+233*i,36+j*112))
for i,s in enumerate(['Capture light','Held-out light']):
    draw.text((136+i*233,8),s,font=font,fill='#202828')
canvas.save(Path(__file__).with_name('relighting.png'))
print('Mean absolute linear RGB error, capture and held-out:', errors)
