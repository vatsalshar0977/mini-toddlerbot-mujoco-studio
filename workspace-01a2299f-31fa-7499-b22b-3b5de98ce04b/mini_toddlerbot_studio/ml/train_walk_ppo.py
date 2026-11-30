"""
ML Brain #1: From-Scratch PPO Reinforcement Learning for 10-DOF Bipedal Walking.
--------------------------------------------------------------------------------
Trains a compact 64x64 Tanh residual policy directly inside MuJoCo with realistic
MG90S servo lag, gear backlash, pushes, and domain randomization. Automatically
exports ready-to-run NumPy weights (.npz) AND ESP32-S3 C++ headers upon finish!

Usage:
    python ml/train_walk_ppo.py --steps 200000
    python ml/train_walk_ppo.py --steps 50000 --envs 4   (quick 45-second test!)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

MODELS_DIR = PROJECT_ROOT / "models"
LOGS_DIR = PROJECT_ROOT / "logs"


def make_env(rank: int, seed: int = 42, randomize_commands: bool = True):
    def _init():
        from sim.env import MiniToddlerBotMuJoCoEnv

        env = MiniToddlerBotMuJoCoEnv(
            domain_rand=True,
            residual_scale=0.14,
            randomize_commands=randomize_commands,
        )
        env.reset(seed=seed + rank)
        return env

    return _init


def export_sb3_to_npz_and_header(model, vec_env, out_npz: Path) -> None:
    """Extract 64x64 Tanh actor weights + VecNormalize stats cleanly (zero bugs!)."""
    import torch

    net = model.policy.mlp_extractor.policy_net
    action_net = model.policy.action_net

    linear_layers = [m for m in net if isinstance(m, torch.nn.Linear)]
    w0 = linear_layers[0].weight.detach().cpu().numpy().astype(np.float32)
    b0 = linear_layers[0].bias.detach().cpu().numpy().astype(np.float32)
    w1 = linear_layers[1].weight.detach().cpu().numpy().astype(np.float32)
    b1 = linear_layers[1].bias.detach().cpu().numpy().astype(np.float32)
    w2 = action_net.weight.detach().cpu().numpy().astype(np.float32)
    b2 = action_net.bias.detach().cpu().numpy().astype(np.float32)

    obs_mean = vec_env.obs_rms.mean.astype(np.float32)
    obs_var = vec_env.obs_rms.var.astype(np.float32)
    clip_obs = np.float32(vec_env.clip_obs)

    np.savez(
        out_npz,
        w0=w0,
        b0=b0,
        w1=w1,
        b1=b1,
        w2=w2,
        b2=b2,
        obs_mean=obs_mean,
        obs_var=obs_var,
        clip_obs=clip_obs,
    )
    print(f"[OK] Saved pure-NumPy walking policy -> {out_npz}")

    # Also auto-refresh firmware/include/policy_weights.h
    from ml.export_to_esp32 import export_walk_header

    header_path = PROJECT_ROOT / "firmware" / "include" / "policy_weights.h"
    export_walk_header(out_npz, header_path)


def evaluate_policy(policy_npz: Path, episodes: int = 3) -> None:
    """Compare CPG baseline vs trained PPO policy cleanly in MuJoCo."""
    from ml.policy_numpy import NumpyWalkPolicy
    from sim.env import MiniToddlerBotMuJoCoEnv

    env = MiniToddlerBotMuJoCoEnv(domain_rand=False, speed_cmd=1.0, turn_cmd=0.0)
    policy = NumpyWalkPolicy(policy_npz)

    print("\n--- Post-Training Evaluation (15s Straight Walk @ 50 Hz) ---")
    for label, use_ml in [("CPG Baseline (zero residual)", False), ("Trained PPO Policy          ", True)]:
        dists, rewards, survived = [], [], 0
        for ep in range(episodes):
            obs, _ = env.reset(seed=100 + ep)
            ep_rew = 0.0
            fell = False
            for _ in range(750):
                act = policy.predict(obs) if use_ml else np.zeros(8, dtype=np.float32)
                obs, r, term, trunc, info = env.step(act)
                ep_rew += r
                if term:
                    fell = True
                    break
                if trunc:
                    break
            dists.append(info["x"])
            rewards.append(ep_rew)
            survived += int(not fell)
        print(
            f"  {label}: avg_dist={np.mean(dists):+.2f} m | avg_reward={np.mean(rewards):7.1f} | survived={survived}/{episodes}"
        )
    env.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Mini-ToddlerBot walking via PPO in MuJoCo")
    parser.add_argument("--steps", type=int, default=200_000, help="Total RL timesteps (default: 200000)")
    parser.add_argument("--envs", type=int, default=8, help="Parallel MuJoCo environments (default: 8)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--device", type=str, default="auto", help="PyTorch device: auto, cuda, or cpu")
    args = parser.parse_args()

    import importlib.util
    import torch
    from stable_baselines3 import PPO
    from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecMonitor, VecNormalize

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    tb_log = str(LOGS_DIR / "ppo_walk") if importlib.util.find_spec("tensorboard") else None

    # Note: Small 64x64 MLPs are often just as fast or faster on CPU than transferring tiny tensors
    # to GPU, while CUDA works great too. Let user override via --device!
    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"

    print("=" * 68)
    print("  MINI-TODDLERBOT ML BRAIN #1: PPO WALKING TRAINER (MUJOCO)")
    print("=" * 68)
    print(f"  PyTorch device : {device}" + (f" ({torch.cuda.get_device_name(0)})" if device == "cuda" else ""))
    print(f"  Parallel envs  : {args.envs}")
    print(f"  Target steps   : {args.steps:,}")
    print(f"  Policy network : 28 -> 64 (Tanh) -> 64 (Tanh) -> 8 (ESP32-S3 ready!)")
    print("=" * 68)

    t0 = time.time()
    vec_cls = SubprocVecEnv if args.envs > 1 else DummyVecEnv
    vec_env = vec_cls([make_env(i, seed=args.seed) for i in range(args.envs)])
    vec_env = VecMonitor(vec_env)
    vec_env = VecNormalize(vec_env, norm_obs=True, norm_reward=True, clip_obs=10.0)

    policy_kwargs = dict(
        activation_fn=torch.nn.Tanh,
        net_arch=dict(pi=[64, 64], vf=[64, 64]),
        log_std_init=-1.6,  # Start gently near the stable CPG gait!
    )

    model = PPO(
        "MlpPolicy",
        vec_env,
        learning_rate=3e-4,
        n_steps=max(256, 2048 // args.envs),
        batch_size=128,
        n_epochs=8,
        gamma=0.99,
        gae_lambda=0.95,
        clip_range=0.2,
        ent_coef=0.005,
        policy_kwargs=policy_kwargs,
        tensorboard_log=tb_log,
        verbose=1,
        device=device,
        seed=args.seed,
    )

    model.learn(total_timesteps=args.steps, progress_bar=False)
    elapsed = time.time() - t0
    print(f"\n[DONE] PPO finished {args.steps:,} steps in {elapsed:.1f}s ({args.steps / max(elapsed, 1e-3):.0f} steps/s)!")

    # Save SB3 checkpoint + VecNormalize + pure-NumPy + ESP32 C++ header
    zip_path = MODELS_DIR / "walking_policy.zip"
    vn_path = MODELS_DIR / "walking_vecnorm.pkl"
    npz_path = MODELS_DIR / "walking_policy.npz"
    model.save(str(zip_path))
    vec_env.save(str(vn_path))
    print(f"[OK] Saved SB3 checkpoint -> {zip_path}")

    export_sb3_to_npz_and_header(model, vec_env, npz_path)
    vec_env.close()

    evaluate_policy(npz_path, episodes=3)


if __name__ == "__main__":
    main()
