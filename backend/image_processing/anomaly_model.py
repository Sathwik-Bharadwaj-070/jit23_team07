"""Generic 'does this look typical for this crop?' check, run with onnxruntime.

Works for any crop with a backend/models/<crop>_anomaly_stats.json file (produced by
compute_anomaly_stats.py) and the shared backend/models/feature_extractor.onnx
(produced once by export_feature_extractor.py).

No Good/Poor labels needed - just learns what 'normal' embeddings look like for a
crop from ordinary photos, and flags anything far from that as unusual.
"""
import json
import os

import numpy as np

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'models')
FEATURE_EXTRACTOR_PATH = os.path.join(MODELS_DIR, 'feature_extractor.onnx')
IMG_SIZE = 128
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

_extractor_session = 'unloaded'   # sentinel: distinguishes "not tried yet" from "tried and failed" (None)
_stats_cache = {}   # crop_key -> dict (parsed json) or None if missing/failed


def _crop_key(crop_name):
    return crop_name.strip().lower().replace(' ', '_')


def _load_extractor():
    global _extractor_session
    if _extractor_session != 'unloaded':
        return _extractor_session
    if not os.path.isfile(FEATURE_EXTRACTOR_PATH):
        _extractor_session = None
        return None
    try:
        import onnxruntime as ort
        _extractor_session = ort.InferenceSession(FEATURE_EXTRACTOR_PATH, providers=['CPUExecutionProvider'])
    except Exception as e:
        print(f'[anomaly_model] could not load feature extractor ({e})')
        _extractor_session = None
    return _extractor_session


def _load_stats(crop_name):
    key = _crop_key(crop_name)
    if key in _stats_cache:
        return _stats_cache[key]
    path = os.path.join(MODELS_DIR, f'{key}_anomaly_stats.json')
    if not os.path.isfile(path):
        _stats_cache[key] = None
        return None
    try:
        with open(path) as f:
            data = json.load(f)
        data['centroid'] = np.array(data['centroid'], dtype=np.float32)
        _stats_cache[key] = data
        print(f'[anomaly_model] Loaded anomaly stats for {crop_name} ({data["n_photos"]} reference photos)')
    except Exception as e:
        print(f'[anomaly_model] could not load stats for {crop_name} ({e})')
        _stats_cache[key] = None
    return _stats_cache[key]


def is_available(crop_name):
    return _load_extractor() is not None and _load_stats(crop_name) is not None


def check(crop_name, image_path):
    """Returns (is_unusual: bool, distance_ratio: float). distance_ratio is the sample's
    distance from 'normal', divided by the threshold - so 1.0 is right at the boundary,
    under 1.0 is typical, and higher means further outside what was seen in training."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(image_path)).convert('RGB').resize((IMG_SIZE, IMG_SIZE), Image.BILINEAR)
    x = (np.asarray(img, dtype=np.float32) / 255.0 - MEAN) / STD
    x = np.transpose(x, (2, 0, 1))[None].astype(np.float32)
    sess = _load_extractor()
    stats = _load_stats(crop_name)
    emb = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
    dist = float(np.linalg.norm(emb - stats['centroid']))
    ratio = dist / stats['threshold'] if stats['threshold'] > 0 else 0.0
    return ratio >= 1.0, ratio
