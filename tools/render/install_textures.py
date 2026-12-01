"""
Install the baked character textures into the apps' asset folder, at the sizes the phones use.

  install_textures.py <bake dir> <photo out dir> <head dir> <Assets/Anatomy>

  skin_albedo.jpg, face_albedo.jpg      2048 px (colour carries the photographed detail)
  *_normal.png, *_roughness.jpg         1024 px
  eye_brown.png                         MakeHuman's eye with the smaller, warmer iris baked in
                                        (eye_texture.realtime_eye: the studio shader's colour work)
"""
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eye_texture  # noqa: E402

bake, photo, head, dst = sys.argv[1:5]


def put(src, name, size, quality=90):
    im = Image.open(src)
    im = im.convert('RGB')
    if im.width != size:
        im = im.resize((size, size), Image.LANCZOS)
    path = os.path.join(dst, name)
    if name.endswith('.jpg'):
        im.save(path, quality=quality)
    else:
        im.save(path, optimize=True)
    print('installed', path, im.size)


for part in ('skin', 'face'):
    put(os.path.join(bake, part + '_albedo.jpg'), part + '_albedo.jpg', 2048, 92)
    put(os.path.join(bake, part + '_normal.png'), part + '_normal.png', 1024)
    put(os.path.join(bake, part + '_roughness.jpg'), part + '_roughness.jpg', 1024, 90)
eye_texture.realtime_eye(os.path.join(head, 'eye_brown.png'), os.path.join(dst, 'eye_brown.png'))
print('installed', os.path.join(dst, 'eye_brown.png'))
