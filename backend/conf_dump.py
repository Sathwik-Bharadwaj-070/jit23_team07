import glob, sys
sys.path.insert(0, 'image_processing')
import cv2
import numpy as np
from cnn_classifier import classify_crop_type_cnn
folders = {'Rice': 'datasets/seed_images/Rice', 'Wheat': 'datasets/seed_images/Wheat',
           'Ragi': 'datasets/seed_images/Ragi', 'Chana Dal': 'datasets/seed_images/Chana Dal',
           'NOT_SEED': 'C:/seeds/not_seed'}
for name, folder in folders.items():
    files = sorted(glob.glob(f'{folder}/*.jpg') + glob.glob(f'{folder}/*.jpeg') + glob.glob(f'{folder}/*.png'))[:60]
    conf = []
    for p in files:
        _, c = classify_crop_type_cnn(p)
        conf.append(c)
    c = np.array(conf)
    print(f'{name:10s} n={len(c):2d}  min={c.min():6.1f}  p25={np.percentile(c,25):6.1f}  median={np.median(c):6.1f}  max={c.max():6.1f}')
