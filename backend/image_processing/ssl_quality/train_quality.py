r"""Train / evaluate the wheat Good-vs-Poor classifier, three ways, on the same labeled photos.

  1) supervised, ImageNet start (the baseline to beat):
       python train_quality.py --init imagenet --tag supervised
  2) BYOL backbone, frozen, only a linear layer trained ("linear probe"):
       python train_quality.py --init byol --freeze --tag byol_linear
  3) BYOL backbone, fine-tuned:
       python train_quality.py --init byol --tag byol_finetune

Add --fraction 0.1 to train with only 10% of the labels (that is where self-supervised learning should help).
Every run appends a line to backend\models\quality_results.csv.
"""
import argparse
import copy
import csv
import os
import random
import time

import torch
import torch.nn as nn
from torch.utils.data import DataLoader

from ssl_common import (DEFAULT_DATA, MODELS_DIR, LabeledFolder, describe, eval_tf, evaluate, make_backbone,
                        train_tf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=DEFAULT_DATA)
    ap.add_argument('--init', choices=['imagenet', 'random', 'byol'], default='imagenet')
    ap.add_argument('--byol-weights', default=os.path.join(MODELS_DIR, 'byol_resnet18.pt'))
    ap.add_argument('--freeze', action='store_true', help='freeze the backbone (linear probe)')
    ap.add_argument('--fraction', type=float, default=1.0, help='share of training labels to use')
    ap.add_argument('--epochs', type=int, default=12)
    ap.add_argument('--batch', type=int, default=64)
    ap.add_argument('--size', type=int, default=128)
    ap.add_argument('--lr-head', type=float, default=1e-3)
    ap.add_argument('--lr-backbone', type=float, default=1e-4)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--tag', default='run')
    a = ap.parse_args()

    random.seed(a.seed)
    torch.manual_seed(a.seed)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    use_amp = device.type == 'cuda'

    train_ds = LabeledFolder(os.path.join(a.data, 'train'), train_tf(a.size), a.fraction, a.seed)
    val_ds = LabeledFolder(os.path.join(a.data, 'val'), eval_tf(a.size))
    test_ds = LabeledFolder(os.path.join(a.data, 'test'), eval_tf(a.size))
    kw = dict(num_workers=a.workers, pin_memory=use_amp, persistent_workers=a.workers > 0)
    train_dl = DataLoader(train_ds, batch_size=a.batch, shuffle=True, drop_last=True, **kw)
    val_dl = DataLoader(val_ds, batch_size=128, **kw)
    test_dl = DataLoader(test_ds, batch_size=128, **kw)
    print(f'[{a.tag}] train {len(train_ds)} (fraction {a.fraction}), val {len(val_ds)}, test {len(test_ds)}, device {device}')

    backbone, dim = make_backbone('imagenet' if a.init == 'imagenet' else 'random')
    if a.init == 'byol':
        backbone.load_state_dict(torch.load(a.byol_weights, map_location='cpu'))
        print('loaded BYOL weights from', a.byol_weights)
    model = nn.Sequential(backbone, nn.Linear(dim, 2)).to(device)
    head, body = model[1], model[0]
    if a.freeze:
        for p in body.parameters():
            p.requires_grad = False
        opt = torch.optim.AdamW(head.parameters(), lr=a.lr_head, weight_decay=1e-4)
    else:
        opt = torch.optim.AdamW([{'params': head.parameters(), 'lr': a.lr_head},
                                 {'params': body.parameters(), 'lr': a.lr_backbone}], weight_decay=1e-4)
    scaler = torch.amp.GradScaler('cuda', enabled=use_amp)
    loss_fn = nn.CrossEntropyLoss()

    best, best_state = -1.0, None
    for epoch in range(a.epochs):
        model.train()
        if a.freeze:
            body.eval()                       # keep BatchNorm statistics fixed
        t0, running = time.time(), 0.0
        for x, y in train_dl:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
                loss = loss_fn(model(x), y)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            running += loss.item()
        m = evaluate(model, val_dl, device)
        if m['bal_acc'] > best:
            best, best_state = m['bal_acc'], copy.deepcopy(model.state_dict())
        print(f'epoch {epoch + 1}/{a.epochs} loss {running / max(len(train_dl), 1):.4f} '
              f'val balanced acc {m["bal_acc"] * 100:.1f}%  ({time.time() - t0:.0f}s)')

    model.load_state_dict(best_state)
    print()
    val_m, test_m = evaluate(model, val_dl, device), evaluate(model, test_dl, device)
    describe(f'[{a.tag}] VAL ', val_m)
    describe(f'[{a.tag}] TEST', test_m)

    os.makedirs(MODELS_DIR, exist_ok=True)
    torch.save({'state_dict': best_state, 'classes': ['Good', 'Poor'], 'size': a.size},
               os.path.join(MODELS_DIR, f'wheat_quality_{a.tag}.pt'))
    csv_path = os.path.join(MODELS_DIR, 'quality_results.csv')
    new = not os.path.exists(csv_path)
    with open(csv_path, 'a', newline='') as f:
        w = csv.writer(f)
        if new:
            w.writerow(['tag', 'init', 'frozen', 'label_fraction', 'train_images', 'test_acc', 'test_balanced_acc',
                        'test_good_recall', 'test_poor_recall'])
        w.writerow([a.tag, a.init, a.freeze, a.fraction, len(train_ds), f'{test_m["acc"]:.4f}',
                    f'{test_m["bal_acc"]:.4f}', f'{test_m["recalls"][0]:.4f}', f'{test_m["recalls"][1]:.4f}'])
    print('appended to', csv_path)


if __name__ == '__main__':
    main()
