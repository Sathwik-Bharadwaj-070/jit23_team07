r"""Learn what 'normal' looks like for one crop, from a folder of ordinary photos.
No Good/Poor sorting needed - just point it at a folder of typical photos of the crop.

Run in the (venv_torch) window, from backend\image_processing\ssl_quality,
AFTER export_feature_extractor.py has been run once:
    python compute_anomaly_stats.py --crop rice --src C:\seeds\rice_all

Writes backend\models\<crop>_anomaly_stats.json (centroid + distance threshold).
"""
import argparse
import json
import os

import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageOps
from torchvision import models, transforms as T

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'models')
EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
TF = T.Compose([T.Resize((128, 128)), T.ToTensor(), T.Normalize(MEAN, STD)])


def photos(folder):
    return sorted(os.path.join(r, f) for r, _, fs in os.walk(folder) for f in fs if f.lower().endswith(EXT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crop', required=True, help='e.g. rice -> backend\\models\\rice_anomaly_stats.json')
    ap.add_argument('--src', required=True, help='folder of ordinary/typical photos of this crop (no sorting needed)')
    ap.add_argument('--percentile', type=float, default=97.0,
                    help='photos further than this percentile of distances seen in training count as unusual')
    a = ap.parse_args()

    files = photos(a.src)
    if len(files) < 20:
        raise SystemExit(f'Only {len(files)} photos found in {a.src} - need at least 20 (hundreds is better).')
    print(f'{len(files)} photos found, computing embeddings...')

    backbone = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
    backbone.fc = nn.Identity()
    backbone.eval()

    embeddings = []
    skipped = 0
    with torch.no_grad():
        for i, f in enumerate(files):
            try:
                img = ImageOps.exif_transpose(Image.open(f)).convert('RGB')
            except Exception:
                skipped += 1
                continue
            emb = backbone(TF(img).unsqueeze(0)).numpy()[0]
            embeddings.append(emb)
            if (i + 1) % 100 == 0:
                print(f'  {i + 1}/{len(files)}')
    embeddings = np.stack(embeddings)
    centroid = embeddings.mean(axis=0)
    dists = np.linalg.norm(embeddings - centroid, axis=1)
    threshold = float(np.percentile(dists, a.percentile))

    out = {
        'crop': a.crop,
        'centroid': centroid.tolist(),
        'threshold': threshold,
        'n_photos': len(embeddings),
        'skipped': skipped,
        'dist_median': float(np.median(dists)),
        'dist_max_seen': float(dists.max()),
    }
    out_path = os.path.join(MODELS_DIR, f'{a.crop}_anomaly_stats.json')
    with open(out_path, 'w') as fh:
        json.dump(out, fh)
    print(f'\n{len(embeddings)} photos used ({skipped} skipped/unreadable)')
    print(f'typical distance: median={out["dist_median"]:.2f}, max seen in training={out["dist_max_seen"]:.2f}')
    print(f'threshold set at {a.percentile:.0f}th percentile = {threshold:.2f}')
    print(f'wrote {out_path}')


if __name__ == '__main__':
    main()
