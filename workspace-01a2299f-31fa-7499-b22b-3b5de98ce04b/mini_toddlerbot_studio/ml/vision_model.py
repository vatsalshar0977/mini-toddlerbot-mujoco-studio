"""
ML Brain #2 Model: TinyFollowNet (100% From-Scratch CoordConv Vision CNN — ZERO Pre-Trained Weights).
-----------------------------------------------------------------------------------------------------
Input : 48x64 RGB image directly from Mini-ToddlerBot's virtual (or real!) ESP32-S3-CAM.
        Automatically appends normalized (X, Y) coordinate channels (CoordConv -> 5 channels)
        so even a tiny 35k-parameter CNN learns crisp sub-pixel localization from scratch!
Output: [visible_prob (0..1), x_norm (-1..+1), y_norm (-1..+1), size_norm (0..1)]

Architecture (~38k parameters — trains in ~15s on RTX 4050, runs >300 FPS on CPU):
  Conv2d(5  -> 16, k=3, stride=2, pad=1) + ReLU   -> (16, 24, 32)
  Conv2d(16 -> 32, k=3, stride=2, pad=1) + ReLU   -> (32, 12, 16)
  Conv2d(32 -> 48, k=3, stride=2, pad=1) + ReLU   -> (48,  6,  8)
  MaxPool2d(kernel_size=2, stride=2)              -> (48,  3,  4) -> flatten 576
  Linear(576 -> 32) + ReLU -> Linear(32 -> 4)
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import numpy as np

IMG_H = 48
IMG_W = 64

# Precomputed normalized CoordConv grids [-1, +1] for exact (x, y) spatial awareness
_COORD_X = np.broadcast_to(np.linspace(-1.0, 1.0, IMG_W, dtype=np.float32)[None, :], (IMG_H, IMG_W)).copy()
_COORD_Y = np.broadcast_to(np.linspace(-1.0, 1.0, IMG_H, dtype=np.float32)[:, None], (IMG_H, IMG_W)).copy()


def build_torch_model():
    """Create a fresh randomly initialized TinyFollowNet PyTorch module (CoordConv)."""
    import torch
    import torch.nn as nn

    class TinyFollowNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.register_buffer("cx", torch.from_numpy(_COORD_X).unsqueeze(0).unsqueeze(0))
            self.register_buffer("cy", torch.from_numpy(_COORD_Y).unsqueeze(0).unsqueeze(0))
            self.conv1 = nn.Conv2d(5, 16, kernel_size=3, stride=2, padding=1)
            self.conv2 = nn.Conv2d(16, 32, kernel_size=3, stride=2, padding=1)
            self.conv3 = nn.Conv2d(32, 48, kernel_size=3, stride=2, padding=1)
            self.pool = nn.MaxPool2d(kernel_size=2, stride=2)
            self.fc1 = nn.Linear(48 * 3 * 4, 32)
            self.fc2 = nn.Linear(32, 4)

        def forward(self, rgb: torch.Tensor) -> torch.Tensor:
            b = rgb.size(0)
            cx = self.cx.expand(b, -1, -1, -1)
            cy = self.cy.expand(b, -1, -1, -1)
            x = torch.cat([rgb, cx, cy], dim=1)  # (B, 5, 48, 64)
            x = torch.relu(self.conv1(x))
            x = torch.relu(self.conv2(x))
            x = torch.relu(self.conv3(x))
            x = self.pool(x)
            x = x.reshape(b, -1)
            x = torch.relu(self.fc1(x))
            raw = self.fc2(x)
            vis_logit = raw[:, 0:1]
            xy = torch.tanh(raw[:, 1:3])
            size = torch.sigmoid(raw[:, 3:4])
            return torch.cat([vis_logit, xy, size], dim=1)

    return TinyFollowNet()


def _conv2d_s2_p1_relu(x: np.ndarray, w: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Exact NumPy equivalent of Conv2d(k=3, stride=2, padding=1) + ReLU."""
    c_in, h, w_in = x.shape
    c_out = w.shape[0]
    h_out, w_out = h // 2, w_in // 2
    x_pad = np.pad(x, ((0, 0), (1, 1), (1, 1)), mode="constant")
    cols = np.empty((c_in * 9, h_out * w_out), dtype=np.float32)
    idx = 0
    for ky in range(3):
        for kx in range(3):
            patch = x_pad[:, ky : ky + 2 * h_out : 2, kx : kx + 2 * w_out : 2]
            cols[idx : idx + c_in, :] = patch.reshape(c_in, -1)
            idx += c_in
    w_reordered = w.transpose(0, 2, 3, 1).reshape(c_out, -1)
    out = (w_reordered @ cols + b[:, None]).reshape(c_out, h_out, w_out)
    return np.maximum(out, 0.0)


class NumpyVisionCNN:
    """Fast (~1.2 ms) pure-NumPy inference engine for TinyFollowNet (.npz)."""

    def __init__(self, npz_path: str | Path) -> None:
        d = np.load(str(npz_path))
        self.c1_w, self.c1_b = d["conv1_w"].astype(np.float32), d["conv1_b"].astype(np.float32)
        self.c2_w, self.c2_b = d["conv2_w"].astype(np.float32), d["conv2_b"].astype(np.float32)
        self.c3_w, self.c3_b = d["conv3_w"].astype(np.float32), d["conv3_b"].astype(np.float32)
        self.fc1_w, self.fc1_b = d["fc1_w"].astype(np.float32), d["fc1_b"].astype(np.float32)
        self.fc2_w, self.fc2_b = d["fc2_w"].astype(np.float32), d["fc2_b"].astype(np.float32)

    def predict(self, rgb_uint8: np.ndarray) -> Tuple[float, float, float, float]:
        """
        Run forward pass on an RGB image (H=48, W=64, 3).
        Returns (visible_prob, x_norm [-1..1], y_norm [-1..1], size_norm [0..1]).
        """
        img = rgb_uint8
        if img.shape[0] != IMG_H or img.shape[1] != IMG_W:
            ys = np.linspace(0, img.shape[0] - 1, IMG_H).astype(int)
            xs = np.linspace(0, img.shape[1] - 1, IMG_W).astype(int)
            img = img[np.ix_(ys, xs)]

        rgb = (img.astype(np.float32) / 255.0).transpose(2, 0, 1)  # (3, 48, 64)
        x = np.concatenate([rgb, _COORD_X[None, :, :], _COORD_Y[None, :, :]], axis=0)  # (5, 48, 64)
        x = _conv2d_s2_p1_relu(x, self.c1_w, self.c1_b)  # (16, 24, 32)
        x = _conv2d_s2_p1_relu(x, self.c2_w, self.c2_b)  # (32, 12, 16)
        x = _conv2d_s2_p1_relu(x, self.c3_w, self.c3_b)  # (48,  6,  8)
        x = x.reshape(48, 3, 2, 4, 2).max(axis=(2, 4)).reshape(-1)  # MaxPool(2,2) -> (576,)
        h = np.maximum(self.fc1_w @ x + self.fc1_b, 0.0)
        raw = self.fc2_w @ h + self.fc2_b

        vis_prob = float(1.0 / (1.0 + np.exp(-np.clip(raw[0], -20.0, 20.0))))
        x_norm = float(np.tanh(raw[1]))
        y_norm = float(np.tanh(raw[2]))
        size_norm = float(1.0 / (1.0 + np.exp(-np.clip(raw[3], -20.0, 20.0))))
        return vis_prob, x_norm, y_norm, size_norm


def export_torch_vision_to_npz(model, out_npz: Path) -> None:
    """Save TinyFollowNet PyTorch state dict to pure-NumPy .npz bundle."""
    sd: Dict[str, np.ndarray] = {
        "conv1_w": model.conv1.weight.detach().cpu().numpy().astype(np.float32),
        "conv1_b": model.conv1.bias.detach().cpu().numpy().astype(np.float32),
        "conv2_w": model.conv2.weight.detach().cpu().numpy().astype(np.float32),
        "conv2_b": model.conv2.bias.detach().cpu().numpy().astype(np.float32),
        "conv3_w": model.conv3.weight.detach().cpu().numpy().astype(np.float32),
        "conv3_b": model.conv3.bias.detach().cpu().numpy().astype(np.float32),
        "fc1_w": model.fc1.weight.detach().cpu().numpy().astype(np.float32),
        "fc1_b": model.fc1.bias.detach().cpu().numpy().astype(np.float32),
        "fc2_w": model.fc2.weight.detach().cpu().numpy().astype(np.float32),
        "fc2_b": model.fc2.bias.detach().cpu().numpy().astype(np.float32),
    }
    np.savez(out_npz, **sd)
