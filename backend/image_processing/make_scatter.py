r"""Build 'many grains on white paper' photos from single-grain photos (no new photography needed).

Your Rice photos show ONE grain each. This cuts each grain out and scatters/piles many of them on a clean
paper background, from a few grains up to a dense pile, so the crop model also learns what a handful looks like.

Run from backend, in the (venv312) window:
  python image_processing\make_scatter.py datasets\seed_images\Rice datasets\seed_images\Rice 300

Arguments: folder of single-grain photos, folder to write the new photos to, how many to make (default 300).
New files are named scatter_0000.jpg ... Originals are not touched. Look at 5-10 of the results before training!
"""
import math
import os
import random
import sys

import cv2
import numpy as np

EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
W, H = 640, 480
random.seed(7)
np.random.seed(7)


def cut_grain(img):
    """Return (rgb crop, alpha mask 0..1, clean paper image) for a single-grain photo, or None if segmentation looks wrong."""
    h, w = img.shape[:2]
    scale = 640.0 / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        h, w = img.shape[:2]
    hsv = cv2.cvtColor(cv2.GaussianBlur(img, (5, 5), 0), cv2.COLOR_BGR2HSV)
    sat = hsv[:, :, 1]
    thr, mask = cv2.threshold(sat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n < 2:
        return None
    big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    mask = (labels == big).astype(np.uint8) * 255
    frac = mask.mean() / 255.0
    if not 0.01 < frac < 0.5:
        return None
    ys, xs = np.where(mask > 0)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    if x0 <= 1 or y0 <= 1 or x1 >= w - 2 or y1 >= h - 2:      # grain touches the border: cut off
        return None
    paper = clean_paper(img, mask)
    if paper is None:
        return None
    m = 8
    x0, y0, x1, y1 = max(x0 - m, 0), max(y0 - m, 0), min(x1 + m, w - 1), min(y1 + m, h - 1)
    alpha = cv2.GaussianBlur(mask, (5, 5), 0).astype(np.float32) / 255.0
    return img[y0:y1 + 1, x0:x1 + 1].copy(), alpha[y0:y1 + 1, x0:x1 + 1].copy(), paper


def clean_paper(img, mask):
    """Pick the cleanest corner of the photo (far from the grain and its shadow) as a paper texture tile."""
    h, w = img.shape[:2]
    ch, cw = int(h * 0.3), int(w * 0.3)
    near = cv2.dilate(mask, np.ones((int(0.25 * max(h, w)) | 1,) * 2, np.uint8))     # grain + shadow zone
    best, best_score = None, None
    for ys, xs in ((0, 0), (0, w - cw), (h - ch, 0), (h - ch, w - cw)):
        if near[ys:ys + ch, xs:xs + cw].any():
            continue
        tile = img[ys:ys + ch, xs:xs + cw]
        gray = cv2.cvtColor(tile, cv2.COLOR_BGR2GRAY)
        score = float(gray.std())                  # flat, shadow-free paper has the lowest spread
        if best is None or score < best_score:
            best, best_score = tile.copy(), score
    if best is None or cv2.cvtColor(best, cv2.COLOR_BGR2HSV)[:, :, 1].mean() > 60:   # not plain paper
        return None
    return best


def paper_canvas(tile):
    """Fill the canvas by mirror-tiling the tile so there are no hard seams."""
    row = np.concatenate([tile, tile[:, ::-1]], axis=1)
    block = np.concatenate([row, row[::-1]], axis=0)
    reps_y, reps_x = H // block.shape[0] + 2, W // block.shape[1] + 2
    big = np.tile(block, (reps_y, reps_x, 1))
    return big[:H, :W].astype(np.float32)


def rotate(rgb, alpha, angle):
    h, w = rgb.shape[:2]
    c = math.hypot(h, w)
    size = int(c) + 4
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    M[0, 2] += (size - w) / 2
    M[1, 2] += (size - h) / 2
    r = cv2.warpAffine(rgb, M, (size, size), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    a = cv2.warpAffine(alpha, M, (size, size), flags=cv2.INTER_LINEAR)
    ys, xs = np.where(a > 0.02)
    if len(ys) == 0:
        return None
    return r[ys.min():ys.max() + 1, xs.min():xs.max() + 1], a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def paste(canvas, rgb, alpha, x, y):
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0:
        return
    sub_a = alpha[y0 - y:y1 - y, x0 - x:x1 - x][..., None]
    sub_c = rgb[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    # soft shadow first: blur a padded copy so the shadow is not clipped at the bounding box
    pad = int(max(h, w) * 0.5) + 4
    pa = cv2.copyMakeBorder(alpha, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
    sh = cv2.GaussianBlur(pa, (0, 0), max(2.0, w / 12.0))
    dx, dy = int(w * 0.10) + 2, int(h * 0.12) + 2
    ox, oy = x + dx - pad, y + dy - pad
    sx0, sy0, sx1, sy1 = max(ox, 0), max(oy, 0), min(ox + sh.shape[1], W), min(oy + sh.shape[0], H)
    if sx1 > sx0 and sy1 > sy0:
        s_ = sh[sy0 - oy:sy1 - oy, sx0 - ox:sx1 - ox][..., None]
        canvas[sy0:sy1, sx0:sx1] = canvas[sy0:sy1, sx0:sx1] * (1 - 0.30 * s_)
    canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1 - sub_a) + sub_c * sub_a


def make_one(grains, papers, dense):
    paper = random.choice(papers)
    canvas = paper_canvas(paper)
    canvas *= random.uniform(215, 240) / max(float(canvas.mean()), 1.0)       # paper brightness varies between photos
    if dense:
        length = random.uniform(22, 42)                       # a full pile: small grains covering the whole frame
        coverage = random.uniform(1.3, 2.2)
        n = int(coverage * W * H / (0.165 * length * length))
    else:
        length = random.uniform(38, 75)
        n = random.randint(6, 30)
        cx, cy = random.randint(W // 4, 3 * W // 4), random.randint(H // 4, 3 * H // 4)
        spread = random.uniform(90, 250)
    for _ in range(n):
        rgb, alpha = random.choice(grains)
        scale = length * random.uniform(0.8, 1.2) / max(rgb.shape[:2])
        r = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        a = cv2.resize(alpha, (r.shape[1], r.shape[0]), interpolation=cv2.INTER_AREA)
        out = rotate(r, a, random.uniform(0, 360))
        if out is None:
            continue
        r, a = out
        if dense:
            x, y = random.randint(-r.shape[1] // 2, W - r.shape[1] // 2), random.randint(-r.shape[0] // 2, H - r.shape[0] // 2)
        else:
            ang, rad = random.uniform(0, 2 * math.pi), spread * math.sqrt(random.random())
            x = int(cx + rad * math.cos(ang)) - r.shape[1] // 2
            y = int(cy + rad * math.sin(ang) * 0.75) - r.shape[0] // 2
            x, y = min(max(x, 0), W - r.shape[1]), min(max(y, 0), H - r.shape[0])     # keep whole grains inside the frame
        paste(canvas, r, a, x, y)
    # whole-photo lighting variation
    gain, bias = random.uniform(0.75, 1.15), random.uniform(-25, 10)
    canvas = canvas * gain + bias
    canvas *= np.array([random.uniform(0.94, 1.04), 1.0, random.uniform(0.96, 1.06)], dtype=np.float32)   # slight colour cast (B,G,R)
    canvas += np.random.normal(0, 3, canvas.shape)
    out = np.clip(canvas, 0, 255).astype(np.uint8)
    if random.random() < 0.4:
        out = cv2.GaussianBlur(out, (0, 0), random.uniform(0.5, 1.5))
    return out


def main(src, dst, count):
    files = sorted(os.path.join(r, f) for r, _, fs in os.walk(src) for f in fs
                   if f.lower().endswith(EXT) and not f.startswith('scatter_'))
    random.shuffle(files)
    grains, papers = [], []
    for f in files[:max(count * 2, 200)]:
        img = cv2.imread(f)
        if img is None:
            continue
        got = cut_grain(img)
        if got is None:
            continue
        rgb, alpha, paper = got
        grains.append((rgb, alpha))
        papers.append(paper)
        if len(grains) >= 150:
            break
    if len(grains) < 2:
        raise SystemExit('Could not cut out enough single grains (need photos of ONE grain on a light plain background).')
    print(f'cut out {len(grains)} single grains')
    os.makedirs(dst, exist_ok=True)
    for i in range(count):
        cv2.imwrite(os.path.join(dst, f'scatter_{i:04d}.jpg'), make_one(grains, papers, dense=(i % 2 == 1)), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f'wrote {count} photos to {dst} (half sparse, half dense). Open a few and check they look like paddy on paper.')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 300)
