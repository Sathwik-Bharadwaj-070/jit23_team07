import glob, sys
sys.path.insert(0, 'image_processing')
import cv2
import numpy as np
import seed_validator as v
folders = {'Rice': 'datasets/seed_images/Rice', 'Wheat': 'datasets/seed_images/Wheat',
           'Ragi': 'datasets/seed_images/Ragi', 'Chana Dal': 'datasets/seed_images/Chana Dal',
           'NOT_SEED': 'C:/seeds/not_seed'}
for name, folder in folders.items():
    files = sorted(glob.glob(f'{folder}/*.jpg') + glob.glob(f'{folder}/*.jpeg') + glob.glob(f'{folder}/*.png'))[:60]
    scores, paths = [], []
    for p in files:
        r = v.check_seed_image(cv2.imread(p))
        if r['score'] is not None:
            scores.append(r['score']); paths.append(r['path'])
    s = np.array(scores)
    print(f'{name:10s} n={len(s):2d}  min={s.min():6.2f}  p25={np.percentile(s,25):6.2f}  median={np.median(s):6.2f}  p75={np.percentile(s,75):6.2f}  max={s.max():6.2f}')
