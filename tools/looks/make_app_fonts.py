#!/usr/bin/env python3
"""The app's fonts (App/Fonts/*.ttf), made from the web viewer's variable fonts (web/vendor/fonts/*.woff2, both under the
SIL Open Font License 1.1, no reserved names): one plain TrueType file a weight, which every iOS version reads.

usage: python3 tools/looks/make_app_fonts.py            (needs fontTools and brotli)
"""
import os
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC, OUT = os.path.join(ROOT, 'web/vendor/fonts'), os.path.join(ROOT, 'App/Fonts')
JOBS = [('unbounded-latin-wght-normal.woff2', 'Unbounded', [('Medium', 500)]),
        ('inter-tight-latin-wght-normal.woff2', 'Inter Tight', [('Regular', 400), ('Medium', 500), ('SemiBold', 600)])]

os.makedirs(OUT, exist_ok=True)
for name, family, weights in JOBS:
    short = family.replace(' ', '')
    for style, weight in weights:
        f = instancer.instantiateVariableFont(TTFont(os.path.join(SRC, name)), {'wght': weight})
        f.flavor = None
        table = f['name']
        for i in {r.nameID for r in table.names} & {1, 2, 3, 4, 6, 16, 17, 21, 22, 25}:
            table.removeNames(nameID=i)
        for i, text in [(1, family if style == 'Regular' else f'{family} {style}'), (2, 'Regular'), (3, f'{short}-{style}-latin'),
                        (4, f'{family} {style}'), (6, f'{short}-{style}'), (16, family), (17, style)]:
            table.setName(text, i, 3, 1, 0x409)
        f['OS/2'].usWeightClass = weight
        path = os.path.join(OUT, f'{short}-{style}.ttf')
        f.save(path)
        print(path, os.path.getsize(path))
