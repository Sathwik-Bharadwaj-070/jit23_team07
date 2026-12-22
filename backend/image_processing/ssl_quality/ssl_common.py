"""Shared code for the wheat-quality experiments (PyTorch)."""
import os
import random

import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import Dataset
from torchvision import models
from torchvision import transforms as T

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA = os.path.abspath(os.path.join(HERE, '..', '..', 'datasets', 'wheat_quality'))
MODELS_DIR = os.path.abspath(os.path.join(HERE, '..', '..', 'models'))
CLASSES = ['Good', 'Poor']
EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]


def list_images(folder):
    out = []
    for root, _, files in os.walk(folder):
        out += [os.path.join(root, f) for f in files if f.lower().endswith(EXT)]
    return sorted(out)


class RandomRot90:
    """Rotate a square image by 0/90/180/270 degrees (grain piles have no 'up')."""
    def __call__(self, img):
        k = random.randint(0, 3)
        return img.rotate(90 * k) if k else img


def eval_tf(size):
    return T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(MEAN, STD)])


def train_tf(size):
    # brightness/contrast only: NO hue or grayscale, because discolouration is the signal we want to keep
    return T.Compose([
        T.RandomResizedCrop(size, scale=(0.5, 1.0)), T.RandomHorizontalFlip(), T.RandomVerticalFlip(),
        RandomRot90(), T.ColorJitter(brightness=0.2, contrast=0.2),
        T.ToTensor(), T.Normalize(MEAN, STD)])


def byol_tf(size):
    """Mild augmentation for BYOL: colour jitter is weak and has no hue shift or grayscale."""
    return T.Compose([
        T.RandomResizedCrop(size, scale=(0.35, 1.0)), T.RandomHorizontalFlip(), T.RandomVerticalFlip(),
        RandomRot90(),
        T.RandomApply([T.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.1, hue=0.0)], p=0.8),
        T.RandomApply([T.GaussianBlur(5, sigma=(0.1, 1.5))], p=0.3),
        T.ToTensor(), T.Normalize(MEAN, STD)])


class LabeledFolder(Dataset):
    """root/Good/*.jpg and root/Poor/*.jpg. `fraction` keeps only part of the labels (to test few-label learning)."""
    def __init__(self, root, transform, fraction=1.0, seed=0):
        self.items = []
        for idx, cls in enumerate(CLASSES):
            files = list_images(os.path.join(root, cls))
            if not files:
                raise SystemExit(f'No images in {os.path.join(root, cls)}. Run prepare_quality_data.py first.')
            if fraction < 1.0:
                random.Random(seed).shuffle(files)
                files = files[:max(2, int(len(files) * fraction))]
            self.items += [(f, idx) for f in files]
        self.transform = transform

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        path, y = self.items[i]
        return self.transform(Image.open(path).convert('RGB')), y


class TwoViews(Dataset):
    def __init__(self, files, transform):
        self.files, self.transform = files, transform

    def __len__(self):
        return len(self.files)

    def __getitem__(self, i):
        img = Image.open(self.files[i]).convert('RGB')
        return self.transform(img), self.transform(img)


def make_backbone(init='random'):
    weights = models.ResNet18_Weights.DEFAULT if init == 'imagenet' else None
    m = models.resnet18(weights=weights)
    dim = m.fc.in_features
    m.fc = nn.Identity()
    return m, dim


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    cm = [[0, 0], [0, 0]]                      # rows = true, columns = predicted
    for x, y in loader:
        pred = model(x.to(device)).argmax(1).cpu().tolist()
        for t, p in zip(y.tolist(), pred):
            cm[t][p] += 1
    recalls = [cm[i][i] / max(sum(cm[i]), 1) for i in range(2)]
    total = sum(map(sum, cm))
    return {'acc': (cm[0][0] + cm[1][1]) / max(total, 1), 'bal_acc': sum(recalls) / 2, 'recalls': recalls, 'cm': cm}


def describe(name, m):
    print(f'{name}: accuracy {m["acc"]*100:.1f}%  balanced {m["bal_acc"]*100:.1f}%  '
          f'Good recall {m["recalls"][0]*100:.1f}%  Poor recall {m["recalls"][1]*100:.1f}%  confusion {m["cm"]}')
