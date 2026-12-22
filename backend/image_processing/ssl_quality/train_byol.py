r"""BYOL self-supervised pretraining (ResNet18). Labels are NOT used.

  python train_byol.py --epochs 30
  python train_byol.py --epochs 30 --extra C:\...\backend\datasets\seed_images   (add other crops as unlabeled photos)

Saves the backbone after every epoch to backend\models\byol_resnet18.pt. If you run out of GPU memory, lower --batch.
"""
import argparse
import copy
import math
import os
import time

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader

from ssl_common import DEFAULT_DATA, MODELS_DIR, TwoViews, byol_tf, list_images, make_backbone


def mlp(d_in, hidden=1024, d_out=128):
    return nn.Sequential(nn.Linear(d_in, hidden), nn.BatchNorm1d(hidden), nn.ReLU(inplace=True), nn.Linear(hidden, d_out))


def byol_loss(p, z):
    p, z = F.normalize(p.float(), dim=-1), F.normalize(z.float(), dim=-1)
    return (2 - 2 * (p * z).sum(dim=-1)).mean()


class BYOL(nn.Module):
    def __init__(self, init):
        super().__init__()
        self.backbone, dim = make_backbone(init)
        self.projector = mlp(dim)
        self.predictor = mlp(128)
        self.t_backbone, self.t_projector = copy.deepcopy(self.backbone), copy.deepcopy(self.projector)
        for p in list(self.t_backbone.parameters()) + list(self.t_projector.parameters()):
            p.requires_grad = False

    def online(self, x):
        return self.predictor(self.projector(self.backbone(x)))

    @torch.no_grad()
    def target(self, x):
        return self.t_projector(self.t_backbone(x))

    @torch.no_grad()
    def update_target(self, tau):
        for o, t in zip(list(self.backbone.parameters()) + list(self.projector.parameters()),
                        list(self.t_backbone.parameters()) + list(self.t_projector.parameters())):
            t.data.mul_(tau).add_(o.data, alpha=1 - tau)

    def forward(self, v1, v2):
        loss = byol_loss(self.online(v1), self.target(v2)) + byol_loss(self.online(v2), self.target(v1))
        return loss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=os.path.join(DEFAULT_DATA, 'train'), help='unlabeled photos (labels ignored)')
    ap.add_argument('--extra', nargs='*', default=[], help='more folders of unlabeled photos')
    ap.add_argument('--epochs', type=int, default=30)
    ap.add_argument('--batch', type=int, default=96)
    ap.add_argument('--size', type=int, default=128)
    ap.add_argument('--lr', type=float, default=3e-4)
    ap.add_argument('--init', choices=['random', 'imagenet'], default='random',
                    help='random = pure self-supervised; imagenet = start from ImageNet weights and adapt')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--out', default=os.path.join(MODELS_DIR, 'byol_resnet18.pt'))
    a = ap.parse_args()

    files = list_images(a.data)
    for e in a.extra:
        files += list_images(e)
    if len(files) < a.batch * 2:
        raise SystemExit(f'Only {len(files)} images found - need many more than the batch size.')
    print(f'{len(files)} unlabeled images, epochs={a.epochs}, batch={a.batch}, size={a.size}, init={a.init}')

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    if device.type == 'cpu':
        print('WARNING: no GPU found - this will be very slow.')
    use_amp = device.type == 'cuda'
    loader = DataLoader(TwoViews(files, byol_tf(a.size)), batch_size=a.batch, shuffle=True, drop_last=True,
                        num_workers=a.workers, pin_memory=use_amp, persistent_workers=a.workers > 0)
    model = BYOL(a.init).to(device)
    params = list(model.backbone.parameters()) + list(model.projector.parameters()) + list(model.predictor.parameters())
    opt = torch.optim.Adam(params, lr=a.lr, weight_decay=1.5e-6)
    scaler = torch.amp.GradScaler('cuda', enabled=use_amp)
    total_steps, step = a.epochs * len(loader), 0
    os.makedirs(os.path.dirname(a.out), exist_ok=True)

    for epoch in range(a.epochs):
        model.train()
        t0, running = time.time(), 0.0
        for v1, v2 in loader:
            v1, v2 = v1.to(device, non_blocking=True), v2.to(device, non_blocking=True)
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
                loss = model(v1, v2)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            tau = 1 - (1 - 0.99) * (math.cos(math.pi * step / total_steps) + 1) / 2     # 0.99 -> 1.0
            model.update_target(tau)
            running += loss.item()
            step += 1
        torch.save(model.backbone.state_dict(), a.out)
        print(f'epoch {epoch + 1}/{a.epochs}  loss {running / len(loader):.4f}  {time.time() - t0:.0f}s  (saved {a.out})')


if __name__ == '__main__':
    main()
