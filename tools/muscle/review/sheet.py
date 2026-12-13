"""
Contact sheet from review frames: python3 sheet.py <out.jpg> --title "..." --row "Label" a.png b.png ... [--row ...]
[--scale 0.45]. Each row is labelled on the left; frames keep their order.
"""
import sys
from PIL import Image, ImageDraw, ImageFont

args = sys.argv[1:]
out = args[0]
title, scale, rows, cur = '', 0.45, [], None
i = 1
while i < len(args):
    a = args[i]
    if a == '--title':
        title = args[i + 1]; i += 2; continue
    if a == '--scale':
        scale = float(args[i + 1]); i += 2; continue
    if a == '--row':
        cur = [args[i + 1], []]; rows.append(cur); i += 2; continue
    cur[1].append(a); i += 1

try:
    font = ImageFont.truetype('DejaVuSans.ttf', 18)
    big = ImageFont.truetype('DejaVuSans-Bold.ttf', 24)
except OSError:
    font = big = ImageFont.load_default()
LW, GAP, TOP = 170, 8, 44 if title else 8
built = []
for label, files in rows:
    ims = [Image.open(f).convert('RGB') for f in files]
    ims = [im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS) for im in ims]
    h = max(im.height for im in ims)
    w = LW + sum(im.width for im in ims) + GAP * (len(ims) - 1)
    row = Image.new('RGB', (w, h), (18, 19, 21))
    d = ImageDraw.Draw(row)
    d.multiline_text((10, 10), label.replace(' | ', '\n'), fill=(230, 230, 230), font=font)
    x = LW
    for im in ims:
        row.paste(im, (x, 0)); x += im.width + GAP
    built.append(row)
W = max(r.width for r in built)
H = TOP + sum(r.height for r in built) + GAP * (len(built) - 1)
sheet = Image.new('RGB', (W, H), (18, 19, 21))
if title:
    ImageDraw.Draw(sheet).text((10, 10), title, fill=(255, 255, 255), font=big)
y = TOP
for r in built:
    sheet.paste(r, (0, y)); y += r.height + GAP
sheet.save(out, quality=88)
print('wrote', out, sheet.size)
