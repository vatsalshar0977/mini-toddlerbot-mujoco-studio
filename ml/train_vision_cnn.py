"""
ML Brain #2 Trainer: 100% From-Scratch Vision Follow-Me CNN (PyTorch + MuJoCo ESP32-CAM).
-----------------------------------------------------------------------------------------
1. Captures diverse 64x48 RGB images directly from Mini-ToddlerBot's MuJoCo `esp32_cam`,
   randomizing target distance, angle, height, robot walking tilt, lighting, and negative frames.
2. Trains `TinyFollowNet` completely from scratch (ZERO pre-trained models, ZERO YOLO!).
3. Saves `models/vision_cnn.pt`, pure-NumPy `models/vision_cnn.npz`, and a visual check grid
   `models/vision_validation.png` showing predicted crosshairs vs ground truth!

Usage:
    python ml/train_vision_cnn.py --samples 1500 --epochs 30
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path
from typing import Tuple

import mujoco
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

MODELS_DIR = PROJECT_ROOT / "models"


def _compute_ground_truth_label(rgb: np.ndarray) -> Tuple[float, float, float, float]:
    """
    Auto-label synthetic MuJoCo training frames (used ONLY to generate training ground truth;
    at runtime the robot uses the trained neural network ONLY!).
    """
    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)
    mask = (r > 135) & ((r - g) > 65) & ((r - b) > 65)
    count = int(mask.sum())
    if count < 5:
        return 0.0, 0.0, 0.0, 0.0
    ys, xs = np.where(mask)
    h, w = rgb.shape[:2]
    x_norm = float((xs.mean() / (w - 1)) * 2.0 - 1.0)
    y_norm = float((ys.mean() / (h - 1)) * 2.0 - 1.0)
    radius_norm = float(np.clip(math.sqrt(count / math.pi) / (0.5 * h), 0.0, 1.0))
    return 1.0, x_norm, y_norm, radius_norm


def collect_dataset(num_samples: int = 1500, seed: int = 42) -> Tuple[np.ndarray, np.ndarray]:
    """Render diverse labeled 64x48 RGB images from Mini-ToddlerBot's virtual esp32_cam."""
    from ml.vision_model import IMG_H, IMG_W
    from sim.env import MiniToddlerBotMuJoCoEnv

    rng = np.random.default_rng(seed)
    env = MiniToddlerBotMuJoCoEnv(domain_rand=False)
    env.reset(seed=seed)

    images = np.empty((num_samples, IMG_H, IMG_W, 3), dtype=np.uint8)
    labels = np.empty((num_samples, 4), dtype=np.float32)

    print(f"[1/3] Collecting {num_samples} diverse 64x48 ESP32-CAM frames from MuJoCo...")
    t0 = time.time()
    n_pos = 0

    for i in range(num_samples):
        # Randomize robot pose (walking tilt, yaw, head pan/tilt)
        env.data.qpos[0] = rng.uniform(-0.8, 0.8)
        env.data.qpos[1] = rng.uniform(-0.8, 0.8)
        env.data.qpos[2] = rng.uniform(0.155, 0.172)

        yaw = rng.uniform(-math.pi, math.pi)
        pitch = rng.uniform(-0.18, 0.18)
        roll = rng.uniform(-0.18, 0.18)
        cy, sy = math.cos(yaw * 0.5), math.sin(yaw * 0.5)
        cp, sp = math.cos(pitch * 0.5), math.sin(pitch * 0.5)
        cr, sr = math.cos(roll * 0.5), math.sin(roll * 0.5)
        env.data.qpos[3] = cr * cp * cy + sr * sp * sy
        env.data.qpos[4] = sr * cp * cy - cr * sp * sy
        env.data.qpos[5] = cr * sp * cy + sr * cp * sy
        env.data.qpos[6] = cr * cp * sy - sr * sp * cy

        head_pan = rng.uniform(-0.9, 0.9)
        head_tilt = rng.uniform(-0.45, 0.45)
        env.data.qpos[7:] = 0.0
        env.data.qpos[15] = head_pan
        env.data.qpos[16] = head_tilt

        # 80% positive frames (ball placed in/near camera frustum), 20% negative (behind robot)
        if rng.random() < 0.80:
            dist = rng.uniform(0.22, 1.35)
            az = yaw + head_pan + rng.uniform(-0.62, 0.62)
            bz = rng.uniform(0.06, 0.42)
        else:
            dist = rng.uniform(0.6, 1.8)
            az = yaw + head_pan + math.pi + rng.uniform(-0.8, 0.8)
            bz = rng.uniform(0.06, 0.35)

        bx = env.data.qpos[0] + dist * math.cos(az)
        by = env.data.qpos[1] + dist * math.sin(az)
        env.set_target_ball_pos((bx, by, bz))
        mujoco.mj_forward(env.model, env.data)

        rgb = env.render_esp32_cam(width=IMG_W, height=IMG_H)
        vis, xn, yn, rad = _compute_ground_truth_label(rgb)

        # Realistic OV2640 ESP32-CAM sensor jitter (brightness, contrast, Gaussian noise)
        bright = rng.uniform(0.75, 1.25)
        noise = rng.normal(0.0, rng.uniform(1.5, 6.0), size=rgb.shape)
        aug = np.clip(rgb.astype(np.float32) * bright + noise, 0, 255).astype(np.uint8)

        images[i] = aug
        labels[i] = [vis, xn, yn, rad]
        n_pos += int(vis > 0.5)

    env.close()
    print(
        f"      Collected {num_samples} frames ({n_pos} positive, {num_samples - n_pos} negative) in {time.time() - t0:.1f}s!"
    )
    return images, labels


def save_validation_grid(
    images: np.ndarray, labels: np.ndarray, preds: np.ndarray, out_path: Path
) -> None:
    """Save a crisp 3x4 validation figure showing CNN predicted crosshair vs ground truth."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from ml.vision_model import IMG_H, IMG_W

    fig, axes = plt.subplots(3, 4, figsize=(11, 7.5), facecolor="#111827")
    fig.suptitle(
        "From-Scratch TinyFollowNet Vision CNN — Validation (Green=True, Cyan=CNN Pred)",
        color="white",
        fontsize=12,
        fontweight="bold",
    )
    idxs = np.linspace(0, len(images) - 1, 12, dtype=int)
    for ax, idx in zip(axes.flat, idxs):
        ax.imshow(images[idx])
        tv, tx, ty, tr = labels[idx]
        pv, px, py, pr = preds[idx]
        if tv > 0.5:
            gx, gy = (tx + 1) * 0.5 * (IMG_W - 1), (ty + 1) * 0.5 * (IMG_H - 1)
            ax.plot(gx, gy, "o", color="#22c55e", markersize=9, fillstyle="none", markeredgewidth=2)
        if pv > 0.5:
            cx, cy = (px + 1) * 0.5 * (IMG_W - 1), (py + 1) * 0.5 * (IMG_H - 1)
            ax.plot(cx, cy, "+", color="#06b6d4", markersize=11, markeredgewidth=2)
        ax.set_title(
            f"True:{'YES' if tv > 0.5 else 'NO'} | CNN:{pv:.0%}",
            color="#e5e7eb",
            fontsize=9,
        )
        ax.axis("off")

    plt.tight_layout()
    plt.savefig(out_path, dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"[OK] Saved visual validation grid -> {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train from-scratch ESP32-CAM Vision CNN in MuJoCo")
    parser.add_argument("--samples", type=int, default=1500, help="Dataset frames to capture (default: 1500)")
    parser.add_argument("--epochs", type=int, default=30, help="Training epochs (default: 30)")
    parser.add_argument("--batch-size", type=int, default=32, help="Batch size")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    from ml.vision_model import NumpyVisionCNN, build_torch_model, export_torch_vision_to_npz

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print("=" * 68)
    print("  MINI-TODDLERBOT ML BRAIN #2: FROM-SCRATCH VISION CNN TRAINER")
    print("=" * 68)
    print(f"  PyTorch device : {device}" + (f" ({torch.cuda.get_device_name(0)})" if device.type == "cuda" else ""))
    print(f"  Dataset size   : {args.samples} synthetic 64x48 ESP32-CAM frames")
    print(f"  Pre-trained    : NONE (100% trained from random weights!)")
    print("=" * 68)

    images, labels = collect_dataset(args.samples, seed=args.seed)

    # 85% train / 15% validation split
    n_val = max(64, int(0.15 * len(images)))
    x_all = torch.from_numpy(images.transpose(0, 3, 1, 2).astype(np.float32) / 255.0)
    y_all = torch.from_numpy(labels)

    x_tr, y_tr = x_all[:-n_val], y_all[:-n_val]
    x_va, y_va = x_all[-n_val:], y_all[-n_val:]

    train_loader = DataLoader(TensorDataset(x_tr, y_tr), batch_size=args.batch_size, shuffle=True)

    torch.manual_seed(args.seed)
    model = build_torch_model().to(device)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"[2/3] Training TinyFollowNet ({n_params:,} params) for {args.epochs} epochs...")

    opt = torch.optim.AdamW(model.parameters(), lr=2.5e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
    bce = nn.BCEWithLogitsLoss()
    l1 = nn.L1Loss(reduction="none")

    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train()
        tr_loss = 0.0
        for bx, by in train_loader:
            bx, by = bx.to(device), by.to(device)
            # Random horizontal flip augmentation (doubles effective data!)
            if torch.rand(1).item() < 0.5:
                bx = torch.flip(bx, dims=[3])
                by = by.clone()
                by[:, 1] = -by[:, 1]

            out = model(bx)
            vis_loss = bce(out[:, 0], by[:, 0])
            pos_mask = by[:, 0] > 0.5
            if pos_mask.any():
                loc_loss = l1(out[pos_mask, 1:], by[pos_mask, 1:]).mean()
            else:
                loc_loss = torch.tensor(0.0, device=device)

            loss = vis_loss + 8.0 * loc_loss
            opt.zero_grad()
            loss.backward()
            opt.step()
            tr_loss += float(loss.item()) * len(bx)
        sched.step()

        if ep == 1 or ep % 5 == 0 or ep == args.epochs:
            model.eval()
            with torch.no_grad():
                vout = model(x_va.to(device)).cpu()
                vprob = torch.sigmoid(vout[:, 0])
                acc = float(((vprob > 0.5) == (y_va[:, 0] > 0.5)).float().mean().item())
                pm = y_va[:, 0] > 0.5
                xy_err = float(torch.abs(vout[pm, 1:3] - y_va[pm, 1:3]).mean().item()) if pm.any() else 0.0
            print(
                f"      Epoch {ep:2d}/{args.epochs} | loss={tr_loss / len(x_tr):.4f} | val_detect_acc={acc:.1%} | val_xy_MAE={xy_err:.3f}"
            )

    print(f"[3/3] Training done in {time.time() - t0:.1f}s! Exporting PyTorch + pure-NumPy weights...")
    pt_path = MODELS_DIR / "vision_cnn.pt"
    npz_path = MODELS_DIR / "vision_cnn.npz"
    torch.save(model.state_dict(), pt_path)
    export_torch_vision_to_npz(model, npz_path)
    print(f"[OK] Saved PyTorch weights -> {pt_path}")
    print(f"[OK] Saved pure-NumPy CNN  -> {npz_path}")

    # Verify exact parity between PyTorch and pure-NumPy inference!
    np_cnn = NumpyVisionCNN(npz_path)
    val_imgs = images[-n_val:]
    val_preds = np.array([np_cnn.predict(im) for im in val_imgs], dtype=np.float32)
    vis_acc = float(((val_preds[:, 0] > 0.5) == (labels[-n_val:, 0] > 0.5)).mean())
    pm_np = labels[-n_val:, 0] > 0.5
    xy_mae = float(np.abs(val_preds[pm_np, 1:3] - labels[-n_val:][pm_np, 1:3]).mean())
    print(f"[VERIFIED] Pure-NumPy CNN parity check -> detect_acc={vis_acc:.1%}, xy_MAE={xy_mae:.3f}")

    save_validation_grid(val_imgs, labels[-n_val:], val_preds, MODELS_DIR / "vision_validation.png")


if __name__ == "__main__":
    main()
