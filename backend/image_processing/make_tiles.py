r"""Turn a few photos of a seed pile into many training photos (whole photo + random crops).

Use it when you only have a handful of photos of a crop. Originals are not touched.

Run from the backend folder, in the (venv312) window:
  python image_processing\make_tiles.py C:\seeds\paddy_web datasets\seed_images\Rice paddy 12

Arguments: source folder, destination (the crop's training folder), file-name prefix, crops per photo (default 12).
Keep 1-2 photos OUT of the source folder so you still have something new to test with.
"""
import os
import random
import sys

from PIL import Image, ImageOps

EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
random.seed(1)


def main(src, dst, prefix, n):
    os.makedirs(dst, exist_ok=True)
    files = [os.path.join(r, f) for r, _, fs in os.walk(src) for f in fs if f.lower().endswith(EXT)]
    if not files:
        raise SystemExit(f'No photos found in {src}. Put your photos there first.')
    made = 0
    for path in files:
        try:
            img = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
        except Exception as e:
            print('skipped', os.path.basename(path), e)
            continue
        img.thumbnail((1600, 1600))
        stem = os.path.splitext(os.path.basename(path))[0][:20].replace(' ', '_')
        whole = img.copy()
        whole.thumbnail((1024, 1024))
        whole.save(os.path.join(dst, f'{prefix}_{stem}_full.jpg'), 'JPEG', quality=90)
        made += 1
        w, h = img.size
        for k in range(n):
            side = int(random.uniform(0.35, 0.8) * min(w, h))
            x, y = random.randint(0, w - side), random.randint(0, h - side)
            tile = img.crop((x, y, x + side, y + side)).resize((448, 448), Image.BILINEAR)
            if random.random() < 0.5:
                tile = ImageOps.mirror(tile)
            tile = tile.rotate(90 * random.randint(0, 3))
            tile.save(os.path.join(dst, f'{prefix}_{stem}_{k:02d}.jpg'), 'JPEG', quality=90)
            made += 1
    print(f'{len(files)} photos -> {made} training images in {dst}')


if __name__ == '__main__':
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 12)