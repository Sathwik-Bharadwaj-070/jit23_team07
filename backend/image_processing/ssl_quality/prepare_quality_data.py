r"""Build a balanced Good/Poor wheat-quality dataset from the WheatVision photos.

  Good = healthy
  Poor = damage, insectdamage, staindamage, shriveledseed
  skipped = healthy-50-40, healthy-70-60 (ambiguous), objects, unknown

The original train/valid/test split is kept (no photo appears in two splits) and each split
is balanced to the same number of Good and Poor photos. Images are shrunk to max 256 px.

Run (any Python with pillow; the venv_torch window works):
  python prepare_quality_data.py --wheat C:\seeds\wheat_unzipped
Output: backend\datasets\wheat_quality\{train,val,test}\{Good,Poor}\
"""
import argparse
import os
import random

from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
GOOD = {'healthy'}
POOR = {'damage', 'insectdamage', 'staindamage', 'shriveledseed'}
SPLITS = {'train': 'train', 'valid': 'val', 'val': 'val', 'test': 'test'}


def collect(root):
    found = {s: {'Good': [], 'Poor': []} for s in ('train', 'val', 'test')}
    for dirpath, _, files in os.walk(root):
        parts = [p.lower() for p in os.path.normpath(dirpath).split(os.sep)]
        if 'images' not in parts or 'annotations' in parts:
            continue
        split = next((SPLITS[p] for p in parts if p in SPLITS), None)
        label = parts[-1]
        if split is None or label == 'images':
            continue
        cls = 'Good' if label in GOOD else 'Poor' if label in POOR else None
        if cls:
            found[split][cls] += [os.path.join(dirpath, f) for f in files if f.lower().endswith(EXT)]
    return found


def save(src, dst, max_side):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    img = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    img.thumbnail((max_side, max_side))
    img.save(dst, 'JPEG', quality=90)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wheat', required=True, help='folder holding the unzipped WheatVision data')
    ap.add_argument('--out', default=os.path.abspath(os.path.join(HERE, '..', '..', 'datasets', 'wheat_quality')))
    ap.add_argument('--max-side', type=int, default=256)
    a = ap.parse_args()
    random.seed(42)
    found = collect(a.wheat)
    if os.path.isdir(a.out) and os.listdir(a.out):
        raise SystemExit(f'{a.out} is not empty. Delete or rename it first so splits are not mixed.')
    for split, groups in found.items():
        n = min(len(groups['Good']), len(groups['Poor']))
        print(f'{split:5s} found Good={len(groups["Good"])} Poor={len(groups["Poor"])}  -> using {n} of each')
        if n == 0:
            raise SystemExit(f'No images found for split "{split}". Check the --wheat path.')
        for cls, files in groups.items():
            for i, f in enumerate(random.sample(files, n)):
                try:
                    save(f, os.path.join(a.out, split, cls, f'{i:05d}.jpg'), a.max_side)
                except Exception as e:
                    print('  skipped', os.path.basename(f), e)
    print('Written to', a.out)


if __name__ == '__main__':
    main()
