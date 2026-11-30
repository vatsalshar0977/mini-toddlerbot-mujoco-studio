"""
Pure-NumPy forward pass for the trained 64x64 Tanh PPO walking policy.
Matches the ESP32-S3 C++ implementation in firmware/src/main.cpp bit-for-bit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np


class NumpyWalkPolicy:
    """Fast (~0.02 ms) pure-NumPy MLP policy loader for exported PPO weights (.npz)."""

    def __init__(self, weights_path: str | Path) -> None:
        data = np.load(str(weights_path))
        self.w0 = data["w0"].astype(np.float32)  # (64, 28)
        self.b0 = data["b0"].astype(np.float32)  # (64,)
        self.w1 = data["w1"].astype(np.float32)  # (64, 64)
        self.b1 = data["b1"].astype(np.float32)  # (64,)
        self.w2 = data["w2"].astype(np.float32)  # (8, 64)
        self.b2 = data["b2"].astype(np.float32)  # (8,)
        self.obs_mean = data["obs_mean"].astype(np.float32) if "obs_mean" in data else None
        self.obs_var = data["obs_var"].astype(np.float32) if "obs_var" in data else None
        self.clip_obs = float(data["clip_obs"]) if "clip_obs" in data else 10.0

    def predict(self, obs: np.ndarray) -> np.ndarray:
        x = np.asarray(obs, dtype=np.float32)
        if self.obs_mean is not None and self.obs_var is not None:
            x = np.clip((x - self.obs_mean) / np.sqrt(self.obs_var + 1e-8), -self.clip_obs, self.clip_obs)
        h0 = np.tanh(self.w0 @ x + self.b0)
        h1 = np.tanh(self.w1 @ h0 + self.b1)
        out = self.w2 @ h1 + self.b2
        return np.clip(out, -1.0, 1.0)


def load_walking_policy(models_dir: Path) -> TupleOrNone:
    """Try loading trained walking policy (.npz preferred, fallback to SB3 .zip)."""
    npz_path = models_dir / "walking_policy.npz"
    if npz_path.exists():
        return NumpyWalkPolicy(npz_path), f"NumPy PPO ({npz_path.name})"

    zip_path = models_dir / "walking_policy.zip"
    if zip_path.exists():
        from stable_baselines3 import PPO
        from stable_baselines3.common.vec_env import VecNormalize

        sb3_model = PPO.load(str(zip_path), device="cpu")
        vecnorm_path = models_dir / "walking_vecnorm.pkl"

        class _SB3Wrapper:
            def __init__(self) -> None:
                self.model = sb3_model
                self.vn = None
                if vecnorm_path.exists():
                    import pickle
                    with open(vecnorm_path, "rb") as f:
                        self.vn = pickle.load(f)

            def predict(self, obs: np.ndarray) -> np.ndarray:
                x = np.asarray(obs, dtype=np.float32)
                if self.vn is not None and hasattr(self.vn, "obs_rms"):
                    x = np.clip(
                        (x - self.vn.obs_rms.mean) / np.sqrt(self.vn.obs_rms.var + 1e-8),
                        -self.vn.clip_obs,
                        self.vn.clip_obs,
                    ).astype(np.float32)
                act, _ = self.model.predict(x, deterministic=True)
                return np.clip(act, -1.0, 1.0)

        return _SB3Wrapper(), f"SB3 PPO ({zip_path.name})"

    return None, "CPG Baseline (untrained)"


TupleOrNone = tuple[Optional[object], str]
