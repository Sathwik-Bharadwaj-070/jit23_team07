
import os
import sys
from PIL import Image, ImageOps

MAX_SIDE = 320
QUALITY = 80
EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.heic')


def main(src, dst):
    done = skipped = 0
    for root, _, files in os.walk(src):
        rel = os.path.relpath(root, src)
        for name in files:
            if not name.lower().endswith(EXT):
                continue
            out_dir = os.path.join(dst, rel)
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, os.path.splitext(name)[0] + '.jpg')
            try:
                img = Image.open(os.path.join(root, name))
                img = ImageOps.exif_transpose(img)   # keep phone photos upright
                img = img.convert('RGB')
                img.thumbnail((MAX_SIDE, MAX_SIDE))
                img.save(out_path, 'JPEG', quality=QUALITY, optimize=True)
                done += 1
            except Exception as e:
                print(f'skipped {name}: {e}')
                skipped += 1
    print(f'Resized {done} photos, skipped {skipped}. Now zip: {dst}')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
