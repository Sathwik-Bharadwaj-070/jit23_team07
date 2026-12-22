r"""Export a frozen, generic ImageNet feature extractor to ONNX. Run this ONCE, ever -
the same file is reused for every crop (rice, ragi, chana dal, ...), since it just
produces a general-purpose embedding; only the per-crop "normal" statistics differ.

Run in the (venv_torch) window, from backend\image_processing\ssl_quality:
    python export_feature_extractor.py

Writes backend\models\feature_extractor.onnx (about 45 MB).
"""
import os

import torch
import torch.nn as nn
from torchvision import models

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'models')


def main():
    backbone = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
    backbone.fc = nn.Identity()
    backbone.eval()
    out_path = os.path.join(MODELS_DIR, 'feature_extractor.onnx')
    dummy = torch.randn(1, 3, 128, 128)
    torch.onnx.export(backbone, dummy, out_path, dynamo=False,
                       input_names=['image'], output_names=['embedding'],
                       dynamic_axes={'image': {0: 'batch'}, 'embedding': {0: 'batch'}}, opset_version=17)
    print('wrote', out_path, f'({os.path.getsize(out_path) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
