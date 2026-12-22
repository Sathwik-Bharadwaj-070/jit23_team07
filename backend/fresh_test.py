import glob, sys
sys.path.insert(0, 'image_processing')
import cv2
import seed_validator as v
from cnn_classifier import classify_crop_type_cnn
for own in ['Rice', 'Wheat', 'Ragi', 'Chana Dal', 'NOT_SEED']:
    want = 'Not_Seed' if own == 'NOT_SEED' else own
    print(f'--- {own}')
    for p in sorted(glob.glob(f'C:/seeds/fresh/{own}/*.*')):
        try:
            v.assert_seed_image(cv2.imread(p)); vok = 'ok'
        except v.NotASeedImageError:
            vok = 'BLOCKED'
        crop, conf = classify_crop_type_cnn(p)
        mark = 'right' if crop == want else 'WRONG'
        print(f'{p.split("/")[-1][:30]:30s} model={crop:10s} {conf:5.1f}%  {mark:5s}  validator={vok}')
