r"""Copy only the images of ONE class out of a Roboflow export (YOLOv8 or YOLOv4-PyTorch).

Usage (from the backend folder, inside the venv312 window):
  python image_processing\pick_class_from_yolo.py C:\seeds\ragi_roboflow ragi-millet C:\seeds\ragi_photos

An image is copied only if EVERY box in it is that class, so mixed pictures
(e.g. ragi next to sorghum) are left out. Originals are not touched.
"""
import os
import re
import shutil
import sys

EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
BOX = re.compile(r'\d+(?:\.\d+)?,\d+(?:\.\d+)?,\d+(?:\.\d+)?,\d+(?:\.\d+)?,(\d+)')


def names_from_yaml(path):
    text = open(path, encoding='utf-8').read()
    m = re.search(r'names\s*:\s*\[(.*?)\]', text, re.S)
    if m:
        return [s.strip().strip('\'"') for s in m.group(1).split(',') if s.strip()]
    m = re.search(r'names\s*:\s*\n((?:\s+\S.*\n?)+)', text)
    if m:
        names = {}
        for i, line in enumerate(m.group(1).splitlines()):
            line = line.strip()
            if line.startswith('-'):
                names[i] = line[1:].strip().strip('\'"')
            elif ':' in line:
                k, v = line.split(':', 1)
                names[int(k)] = v.strip().strip('\'"')
        return [names[k] for k in sorted(names)]
    return None


def split_dirs(root):
    found = []
    for dirpath, dirs, _ in os.walk(root):
        for d in dirs:
            if d.lower() in ('train', 'valid', 'val', 'test'):
                found.append(os.path.join(dirpath, d))
    return found


def items_v4(split):
    """YOLOv4-PyTorch: _annotations.txt lines look like  'img.jpg 10,20,90,80,3 15,5,40,40,1'."""
    ann, cls = os.path.join(split, '_annotations.txt'), os.path.join(split, '_classes.txt')
    names = [l.strip() for l in open(cls, encoding='utf-8') if l.strip()] if os.path.isfile(cls) else None
    out = []
    for line in open(ann, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        m = re.match(r'^(.*?)\s+(\d[\d.,\s]*)$', line)
        fname = m.group(1) if m else line
        ids = {int(i) for i in BOX.findall(line)}
        out.append((os.path.join(split, fname), ids))
    return names, out


def items_v8(split, names_root):
    img_dir, lbl_dir = os.path.join(split, 'images'), os.path.join(split, 'labels')
    out = []
    for f in sorted(os.listdir(img_dir)):
        if not f.lower().endswith(EXT):
            continue
        lbl = os.path.join(lbl_dir, os.path.splitext(f)[0] + '.txt')
        ids = set()
        if os.path.isfile(lbl):
            ids = {int(float(l.split()[0])) for l in open(lbl) if l.strip()}
        out.append((os.path.join(img_dir, f), ids))
    return out


def main(root, cls, dst):
    splits = split_dirs(root)
    if not splits:
        raise SystemExit(f'No train/valid/test folders found under {root}. Is the zip extracted?')
    yaml_path = next((p for p in (os.path.join(root, 'data.yaml'),) if os.path.isfile(p)), None)
    yaml_names = names_from_yaml(yaml_path) if yaml_path else None
    os.makedirs(dst, exist_ok=True)
    kept = mixed = other = unreadable = 0
    shown = False
    for split in splits:
        label = os.path.basename(split).lower()
        if os.path.isfile(os.path.join(split, '_annotations.txt')):
            names, items = items_v4(split)
        elif os.path.isdir(os.path.join(split, 'images')) and os.path.isdir(os.path.join(split, 'labels')):
            names, items = yaml_names, items_v8(split, root)
        else:
            print(f'  skipped {split}: unknown layout (contents: {os.listdir(split)[:6]})')
            continue
        if not names:
            raise SystemExit('Could not find the class names (_classes.txt or data.yaml).')
        if not shown:
            print('Classes in export:', names)
            shown = True
        if cls not in names:
            raise SystemExit(f'Class "{cls}" not found. Pick one of: {names}')
        cid = names.index(cls)
        for path, ids in items:
            if ids == {cid}:
                if not os.path.isfile(path):
                    unreadable += 1
                    continue
                shutil.copy2(path, os.path.join(dst, f'{label}_{os.path.basename(path)}'))
                kept += 1
            elif cid in ids:
                mixed += 1
            else:
                other += 1
    print(f'Copied {kept} "{cls}" images to {dst}  (left out: {mixed} mixed-class, {other} other classes'
          + (f', {unreadable} image files not found' if unreadable else '') + ')')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])