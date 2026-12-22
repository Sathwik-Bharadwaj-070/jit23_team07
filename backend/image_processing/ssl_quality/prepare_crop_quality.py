r"""Build a train/val/test Good-vs-Poor dataset for ONE crop from your own photos.

Put your photos here (any file names):
    C:\seeds\paddy_quality\Good\*.jpg     clean, healthy paddy
    C:\seeds\paddy_quality\Poor\*.jpg     visibly damaged paddy (discoloured, mouldy, insect-eaten, broken, empty husks...)

Run (venv_torch window works; needs only pillow):
    python prepare_crop_quality.py --src C:\seeds\paddy_quality --crop paddy

What it does
  * splits the PHOTOS (not crops) 70/15/15 into train/val/test, so crops of one photo never land on both sides
  * from each photo makes the whole picture plus random crops/flips/rotations, so each split ends up balanced
  * writes backend\datasets\<crop>_quality\{train,val,test}\{Good,Poor}
"""
import argparse
import math
import os
import random

from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')


def photos(folder):
    return sorted(os.path.join(r, f) for r, _, fs in os.walk(folder) for f in fs if f.lower().endswith(EXT))


def make(path, out_dir, stem, n_crops):
    img = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    img.thumbnail((1200, 1200))
    whole = img.copy()
    whole.thumbnail((512, 512))
    whole.save(os.path.join(out_dir, f'{stem}_full.jpg'), 'JPEG', quality=90)
    w, h = img.size
    for k in range(n_crops):
        side = int(random.uniform(0.4, 0.85) * min(w, h))
        x, y = random.randint(0, w - side), random.randint(0, h - side)
        tile = img.crop((x, y, x + side, y + side)).resize((256, 256), Image.BILINEAR)
        if random.random() < 0.5:
            tile = ImageOps.mirror(tile)
        tile.rotate(90 * random.randint(0, 3)).save(os.path.join(out_dir, f'{stem}_{k:02d}.jpg'), 'JPEG', quality=90)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--crop', required=True, help='e.g. paddy -> backend\\datasets\\paddy_quality')
    ap.add_argument('--out', default=None)
    ap.add_argument('--train-per-class', type=int, default=600)
    ap.add_argument('--eval-per-class', type=int, default=120)
    ap.add_argument('--seed', type=int, default=42)
    a = ap.parse_args()
    random.seed(a.seed)
    out = a.out or os.path.abspath(os.path.join(HERE, '..', '..', 'datasets', f'{a.crop}_quality'))
    if os.path.isdir(out) and os.listdir(out):
        raise SystemExit(f'{out} is not empty. Delete or rename it first.')

    split_photos = {}
    for cls in ('Good', 'Poor'):
        files = photos(os.path.join(a.src, cls))
        if len(files) < 10:
            raise SystemExit(f'Only {len(files)} photos in {os.path.join(a.src, cls)} - need at least 10 per class (40+ is better).')
        random.shuffle(files)
        n_val = max(2, round(0.15 * len(files)))
        n_test = max(2, round(0.15 * len(files)))
        split_photos[cls] = {'val': files[:n_val], 'test': files[n_val:n_val + n_test], 'train': files[n_val + n_test:]}
        print(f'{cls}: {len(files)} photos -> train {len(split_photos[cls]["train"])}, val {n_val}, test {n_test}')

    for split, target in (('train', a.train_per_class), ('val', a.eval_per_class), ('test', a.eval_per_class)):
        for cls in ('Good', 'Poor'):
            files = split_photos[cls][split]
            crops = max(0, math.ceil((target - len(files)) / len(files)))     # both classes end up with ~target images
            d = os.path.join(out, split, cls)
            os.makedirs(d, exist_ok=True)
            for i, f in enumerate(files):
                make(f, d, f'{i:03d}', crops)
            print(f'  {split:5s} {cls}: {len(files)} photos x {crops + 1} = {len(files) * (crops + 1)} images')
    print('Written to', out)


if __name__ == '__main__':
    main()