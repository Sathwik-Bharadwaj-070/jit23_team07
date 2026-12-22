"""Calibrate the seed-quality thresholds from YOUR photos.

Put photos here (backend/datasets/quality_calibration/):
    Good/   healthy, clean seeds        (any of the 4 crops, 15+ photos)
    Poor/   diseased / mouldy / broken seeds (15+ photos)

Run from backend/:
    python image_processing/calibrate_quality.py

It prints how Good and Poor photos score today and suggests values for the
constants at the top of seed_classifier.py (LOW_DEFECT, LOW_BAD_GRAINS, ...).
"""
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seed_classifier as sc

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'datasets', 'quality_calibration')
EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')


def collect(folder):
    rows = []
    d = os.path.join(ROOT, folder)
    if not os.path.isdir(d):
        raise SystemExit(f'Missing folder: {d}')
    for name in sorted(os.listdir(d)):
        if not name.lower().endswith(EXT):
            continue
        try:
            f = sc.extract_features(os.path.join(d, name))
        except Exception as e:
            print(f'  skipped {name}: {e}')
            continue
        q, s = sc._score_to_quality(f)
        defect = max(f['defect_ratio'], f['dark_spot_ratio'])
        rows.append((name, q, s, defect, f['bad_grain_ratio']))
    return rows


def summarize(label, rows):
    if not rows:
        raise SystemExit(f'No usable photos in {label}/')
    q = [r[1] for r in rows]
    print(f'\n{label}: {len(rows)} photos -> High {q.count("High")}, Medium {q.count("Medium")}, Low {q.count("Low")}')
    for name, qual, score, defect, bad in rows:
        print(f'   {name[:34]:34s} {qual:6s} score={score:5.1f} defect={defect:.3f} bad_grains={bad:.2f}')
    return np.array([r[3] for r in rows]), np.array([r[4] for r in rows])


def main():
    good = collect('Good')
    poor = collect('Poor')
    gd, gb = summarize('Good', good)
    pd_, pb = summarize('Poor', poor)
    print('\n--- Suggested thresholds ---')
    # LOW_*: must sit above nearly all Good photos (95th pct) and below most Poor ones (median)
    low_def = float(np.clip((np.percentile(gd, 95) + np.median(pd_)) / 2, 0.05, 0.5))
    low_bad = float(np.clip((np.percentile(gb, 95) + np.median(pb)) / 2, 0.2, 0.95))
    med_def = float(np.percentile(gd, 75))
    med_bad = float(np.percentile(gb, 75))
    print(f'LOW_DEFECT     = {low_def:.3f}   (now {sc.LOW_DEFECT})')
    print(f'LOW_BAD_GRAINS = {low_bad:.2f}    (now {sc.LOW_BAD_GRAINS})')
    print(f'MED_DEFECT     = {med_def:.3f}   (now {sc.MED_DEFECT})')
    print(f'MED_BAD_GRAINS = {med_bad:.2f}    (now {sc.MED_BAD_GRAINS})')
    overlap = np.percentile(gd, 95) >= np.median(pd_)
    if overlap:
        print('\nWARNING: Good and Poor photos overlap heavily on these measures. Thresholds alone cannot separate them -')
        print('this usually means inconsistent lighting/background between photos. Retake with a plain background and even light.')
    print('\nCopy the values into the constants at the top of seed_classifier.py, then re-run this script to confirm.')


if __name__ == '__main__':
    main()
