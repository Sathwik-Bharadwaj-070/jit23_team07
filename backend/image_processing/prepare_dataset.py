r"""Build backend\datasets\seed_images\{Rice,Wheat,Ragi,Chana Dal} from the downloaded datasets
and from your own photo folders. Originals are NOT touched (files are copied, shrunk to max 1024 px).

Run from the backend folder, inside the venv312 window:

  python image_processing\prepare_dataset.py ^
      --rice  C:\seeds\rice ^
      --wheat C:\seeds\wheat_unzipped ^
      --ragi  C:\seeds\ragi_photos ^
      --chana C:\seeds\chana_photos ^
      --n 350

(In PowerShell use a backtick ` instead of ^, or put it all on one line.)
Any of --rice/--wheat/--ragi/--chana may be left out; the script reports what is missing.
Optional: --calib 40 also writes Good/Poor wheat photos to datasets\quality_calibration
          for calibrate_quality.py (healthy = Good; damage/insect/stain/shrivelled = Poor).
"""
import argparse
import os
import random
import shutil
from collections import defaultdict

try:
    from PIL import Image, ImageOps
except ImportError:      # fall back to plain copying
    Image = None

EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
CROPS = ['Rice', 'Wheat', 'Ragi', 'Chana Dal']
WHEAT_SKIP = {'objects', 'unknown'}                 # not clean wheat grains
WHEAT_POOR = {'damage', 'insectdamage', 'staindamage', 'shriveledseed'}
MAX_SIDE = 1024
random.seed(42)


def images_in(folder):
    out = []
    for root, _, files in os.walk(folder):
        out += [os.path.join(root, f) for f in files if f.lower().endswith(EXT)]
    return out


def balanced_pick(groups, n):
    """Take n files spread evenly across groups (e.g. rice varieties)."""
    groups = {k: random.sample(v, len(v)) for k, v in groups.items() if v}
    picked = []
    while len(picked) < n and any(groups.values()):
        for k in list(groups):
            if groups[k] and len(picked) < n:
                picked.append(groups[k].pop())
    return picked


def rice_files(root):
    groups = defaultdict(list)
    for dirpath, dirs, _ in os.walk(root):
        if os.path.basename(dirpath) == 'Rice_Image':    # originals only, not BGRemove/Augmented
            for variety in dirs:
                groups[variety] = images_in(os.path.join(dirpath, variety))
    return groups


def wheat_files(root):
    groups = defaultdict(list)
    for dirpath, _, files in os.walk(root):
        parts = [p.lower() for p in dirpath.replace('/', os.sep).split(os.sep)]
        if 'images' not in parts or 'annotations' in parts:
            continue
        label = parts[-1]
        if label == 'images' or label in WHEAT_SKIP:
            continue
        groups[label] += [os.path.join(dirpath, f) for f in files if f.lower().endswith(EXT)]
    return groups


def put(src, dst_dir, idx):
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, f'{idx:05d}.jpg')
    if Image is None:
        shutil.copy2(src, dst)
        return
    try:
        img = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        img.save(dst, 'JPEG', quality=88)
    except Exception as e:
        print(f'  skipped {os.path.basename(src)}: {e}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rice'); ap.add_argument('--wheat'); ap.add_argument('--ragi'); ap.add_argument('--chana')
    ap.add_argument('--n', type=int, default=350, help='photos per crop')
    ap.add_argument('--calib', type=int, default=0, help='Good/Poor wheat photos for quality calibration')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'datasets', 'seed_images'))
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)

    stray = [d for d in os.listdir(out) if d not in CROPS]
    if stray:
        raise SystemExit(f'{out} contains other items: {stray}\nMove them out first (e.g. to C:\\seeds), then run again.')
    busy = [c for c in CROPS if os.path.isdir(os.path.join(out, c)) and os.listdir(os.path.join(out, c))]
    if busy:
        raise SystemExit(f'These crop folders already contain files: {busy}. Empty or rename them first so nothing gets mixed.')

    sources = {}
    if a.rice:
        g = rice_files(a.rice)
        if not g: print(f'WARNING: no Rice_Image folder with varieties found under {a.rice}')
        sources['Rice'] = balanced_pick(g, a.n)
    if a.wheat:
        g = wheat_files(a.wheat)
        if not g: print(f'WARNING: no wheat images\\<label> folders found under {a.wheat}')
        sources['Wheat'] = balanced_pick({'all': [f for v in g.values() for f in v]}, a.n)
        if a.calib:
            good = random.sample(g.get('healthy', []), min(a.calib, len(g.get('healthy', []))))
            poor_pool = [f for k in WHEAT_POOR for f in g.get(k, [])]
            poor = random.sample(poor_pool, min(a.calib, len(poor_pool)))
            cal = os.path.abspath(os.path.join(out, '..', 'quality_calibration'))
            for name, files in (('Good', good), ('Poor', poor)):
                for i, f in enumerate(files):
                    put(f, os.path.join(cal, name), i)
            print(f'Quality calibration: {len(good)} Good + {len(poor)} Poor wheat photos -> {cal}')
    for crop, src in (('Ragi', a.ragi), ('Chana Dal', a.chana)):
        if src:
            files = images_in(src)
            sources[crop] = random.sample(files, min(a.n, len(files)))

    print()
    for crop in CROPS:
        files = sources.get(crop, [])
        for i, f in enumerate(files):
            put(f, os.path.join(out, crop), i)
        flag = '' if len(files) >= 60 else ('   <-- TOO FEW (trainer needs 30+, 60+ is better)' if files else '   <-- MISSING')
        print(f'{crop:10s} {len(files):5d} photos{flag}')
    print(f'\nWritten to {out}')


if __name__ == '__main__':
    main()