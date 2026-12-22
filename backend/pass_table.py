import glob, sys
sys.path.insert(0, 'image_processing')
import numpy as np
from cnn_classifier import classify_crop_type_cnn
folders = {'Rice': 'datasets/seed_images/Rice', 'Wheat': 'datasets/seed_images/Wheat',
           'Ragi': 'datasets/seed_images/Ragi', 'Chana Dal': 'datasets/seed_images/Chana Dal',
           'NOT_SEED': 'C:/seeds/not_seed'}
cuts = [80, 85, 90, 95]
print('folder     ' + '  '.join(f'>={c}' for c in cuts))
for name, folder in folders.items():
    files = sorted(glob.glob(f'{folder}/*.jpg') + glob.glob(f'{folder}/*.jpeg') + glob.glob(f'{folder}/*.png'))[:60]
    conf = np.array([classify_crop_type_cnn(p)[1] for p in files])
    print(f'{name:10s} ' + '  '.join(f'{np.mean(conf >= c)*100:4.0f}%' for c in cuts))
