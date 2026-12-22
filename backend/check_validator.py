import glob, sys
sys.path.insert(0, 'image_processing')
import cv2
import seed_validator as v
folders = {'Rice': 'datasets/seed_images/Rice', 'Wheat': 'datasets/seed_images/Wheat',
           'Ragi': 'datasets/seed_images/Ragi', 'Chana Dal': 'datasets/seed_images/Chana Dal',
           'NOT_SEED': 'C:/seeds/not_seed'}
for name, folder in folders.items():
    files = sorted(glob.glob(f'{folder}/*.jpg') + glob.glob(f'{folder}/*.jpeg') + glob.glob(f'{folder}/*.png'))[:60]
    rejected = 0
    for p in files:
        try:
            v.assert_seed_image(cv2.imread(p))
        except v.NotASeedImageError:
            rejected += 1
    print(f'{name:10s} {rejected}/{len(files)} rejected')
