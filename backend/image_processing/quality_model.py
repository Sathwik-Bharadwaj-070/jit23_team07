"""Generic per-crop quality (Good/Poor) model loader, run with onnxruntime.

Works for any crop: looks for backend/models/<crop>_quality.onnx (crop name lowercased,
spaces replaced with underscores, e.g. 'Chana Dal' -> chana_dal_quality.onnx).

If the file or onnxruntime is missing for a crop, is_available(crop) is False and
seed_classifier falls back to 'Not assessed' for that crop.
"""
import os

import numpy as np

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'models')
IMG_SIZE = 128
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
POOR_AT = 0.5       # probability of damage at/above which the sample is called diseased/damaged
HIGH_BELOW = 0.2    # below this = High quality; between the two = Medium

_sessions = {}   # crop_key -> onnxruntime session (or None if load failed/missing)


def _crop_key(crop_name):
    return crop_name.strip().lower().replace(' ', '_')


def _model_path(crop_name):
    return os.path.join(MODELS_DIR, f'{_crop_key(crop_name)}_quality.onnx')


def _load(crop_name):
    key = _crop_key(crop_name)
    if key in _sessions:
        return _sessions[key]
    path = _model_path(crop_name)
    if not os.path.isfile(path):
        _sessions[key] = None
        return None
    try:
        import onnxruntime as ort
        _sessions[key] = ort.InferenceSession(path, providers=['CPUExecutionProvider'])
        print(f'[quality_model] Loaded quality model for {crop_name}')
    except Exception as e:
        print(f'[quality_model] could not load model for {crop_name} ({e}); using "Not assessed" for this crop')
        _sessions[key] = None
    return _sessions[key]


def is_available(crop_name):
    return _load(crop_name) is not None


def predict_poor_probability(crop_name, image_path):
    """Probability (0..1) that this crop's sample is damaged/diseased."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(image_path)).convert('RGB').resize((IMG_SIZE, IMG_SIZE), Image.BILINEAR)
    x = (np.asarray(img, dtype=np.float32) / 255.0 - MEAN) / STD
    x = np.transpose(x, (2, 0, 1))[None].astype(np.float32)
    sess = _load(crop_name)
    logits = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
    e = np.exp(logits - logits.max())
    return float((e / e.sum())[1])        # class order is ['Good', 'Poor']


def to_quality(p_poor):
    score = round((1.0 - p_poor) * 100, 1)
    quality = 'High' if p_poor < HIGH_BELOW else 'Medium' if p_poor < POOR_AT else 'Low'
    return quality, score