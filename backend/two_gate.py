import glob, sys
sys.path.insert(0, 'image_processing')
import cv2
import seed_validator as v
from cnn_classifier import classify_crop_type_cnn
folders = {'Rice': ('datasets/seed_images/Rice', 'Rice'),
           'Wheat': ('datasets/seed_images/Wheat', 'Wheat'),
           'Ragi': ('datasets/seed_images/Ragi', 'Ragi'),
           'Chana Dal': ('datasets/seed_images/Chana Dal', 'Chana Dal'),
           'NOT_SEED': ('C:/seeds/not_seed', 'Not_Seed')}
print(f"{'folder':10s} {'n':>3s} {'validator ok':>13s} {'model=Not_Seed':>15s} {'model=own':>10s}")
for name, (folder, own) in folders.items():
    files = sorted(glob.glob(f'{folder}/*.jpg') + glob.glob(f'{folder}/*.jpeg') + glob.glob(f'{folder}/*.png'))[:60]
    val_ok = ns = right = 0
    for p in files:
        try:
            v.assert_seed_image(cv2.imread(p)); val_ok += 1
        except v.NotASeedImageError:
            pass
        crop, _ = classify_crop_type_cnn(p)
        ns += crop == 'Not_Seed'
        right += crop == own
    n = len(files)
    print(f'{name:10s} {n:3d} {val_ok/n*100:12.0f}% {ns/n*100:14.0f}% {right/n*100:9.0f}%')
