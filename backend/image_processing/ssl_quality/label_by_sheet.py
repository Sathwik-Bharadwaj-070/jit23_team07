r"""Label a pile of photos as Good/Poor in a few minutes WITHOUT clicking each one.

Step 1 - make numbered contact sheets (20 photos per sheet, each with a big number):
    python label_by_sheet.py sheets --src C:\seeds\rice_all --out C:\seeds\rice_sheets
  Open sheet_01.jpg, sheet_02.jpg ... in any image viewer and write down the numbers of the DAMAGED photos.

Step 2 - sort the photos with those numbers (everything not listed as poor becomes Good; --skip leaves photos out):
    python label_by_sheet.py sort --src C:\seeds\rice_all --dst C:\seeds\rice_quality --poor 3,7,12-15,40 --skip 21,22

Photos are copied, never moved. The numbering comes from sorting the file names, so do not rename or add
files between step 1 and step 2.
"""
import argparse
import os
import shutil

from PIL import Image, ImageDraw, ImageFont, ImageOps

EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
COLS, ROWS, CELL = 5, 4, 300


def photos(src):
    return sorted(os.path.join(r, f) for r, _, fs in os.walk(src) for f in fs if f.lower().endswith(EXT))


def font(size):
    for name in ('arial.ttf', 'DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def sheets(src, out):
    files = photos(src)
    if not files:
        raise SystemExit(f'No photos found in {src}')
    os.makedirs(out, exist_ok=True)
    per = COLS * ROWS
    f = font(44)
    for s in range(0, len(files), per):
        sheet = Image.new('RGB', (COLS * CELL, ROWS * CELL), (30, 30, 30))
        d = ImageDraw.Draw(sheet)
        for j, path in enumerate(files[s:s + per]):
            n = s + j + 1
            try:
                img = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
            except Exception:
                continue
            img.thumbnail((CELL - 6, CELL - 6))
            x, y = (j % COLS) * CELL + 3, (j // COLS) * CELL + 3
            sheet.paste(img, (x, y))
            d.rectangle((x, y, x + 80, y + 52), fill=(0, 0, 0))
            d.text((x + 6, y + 2), str(n), fill=(255, 255, 0), font=f)
        sheet.save(os.path.join(out, f'sheet_{s // per + 1:02d}.jpg'), 'JPEG', quality=90)
    print(f'{len(files)} photos -> {(len(files) + per - 1) // per} sheets in {out}')


def parse(text):
    nums = set()
    for part in (text or '').split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            nums.update(range(int(a), int(b) + 1))
        else:
            nums.add(int(part))
    return nums


def sort(src, dst, poor, skip):
    files = photos(src)
    bad = [n for n in poor | skip if not 1 <= n <= len(files)]
    if bad:
        raise SystemExit(f'Numbers out of range (1-{len(files)}): {sorted(bad)}')
    counts = {'Good': 0, 'Poor': 0, 'skipped': 0}
    for n, path in enumerate(files, 1):
        if n in skip:
            counts['skipped'] += 1
            continue
        label = 'Poor' if n in poor else 'Good'
        os.makedirs(os.path.join(dst, label), exist_ok=True)
        shutil.copy2(path, os.path.join(dst, label, f'{n:04d}_{os.path.basename(path)}'))
        counts[label] += 1
    print(counts, '->', dst)
    if counts['Poor'] < 10:
        print('WARNING: fewer than 10 Poor photos - a quality model needs at least 10 per class (40+ is better).')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    a1 = sub.add_parser('sheets')
    a1.add_argument('--src', required=True)
    a1.add_argument('--out', required=True)
    a2 = sub.add_parser('sort')
    a2.add_argument('--src', required=True)
    a2.add_argument('--dst', required=True)
    a2.add_argument('--poor', default='')
    a2.add_argument('--skip', default='')
    args = ap.parse_args()
    if args.cmd == 'sheets':
        sheets(args.src, args.out)
    else:
        sort(args.src, args.dst, parse(args.poor), parse(args.skip))