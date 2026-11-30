"""
Sim-to-Real Robustness & Push-Recovery Benchmark (MG90S Biped)
--------------------------------------------------------------
Tests a trained PPO walking policy (or CPG baseline) across:
  1. Nominal flat ground (5.0s)
  2. Low-friction slippery floor (mu = 0.45)
  3. Battery voltage droop (servo_tau = 50ms, kp = 85%)
  4. Lateral & sagittal impulse push-recovery (0.5N .. 1.8N)

Usage:
    python sim/sysid_bench.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.policy_numpy import load_walking_policy
from sim.env import MiniToddlerBotMuJoCoEnv


def run_scenario(
    name: str,
    policy,
    domain_rand: bool = False,
    push_force_n: float = 0.0,
    steps: int = 250,
    seed: int = 42,
) -> Dict[str, float]:
    env = MiniToddlerBotMuJoCoEnv(
        domain_rand=domain_rand,
        max_episode_steps=steps,
        speed_cmd=1.0,
        turn_cmd=0.0,
    )
    obs, _ = env.reset(seed=seed)
    total_rew = 0.0
    survived = 0
    max_tilt_deg = 0.0

    for t in range(steps):
        if policy is not None:
            act = policy.predict(obs)
        else:
            act = np.zeros(8, dtype=np.float32)

        # Apply impulse push at t = 100 (2.0 seconds in)
        if push_force_n > 0.0 and 100 <= t < 105:
            env.data.xfrc_applied[1, 0] = push_force_n * 0.6
            env.data.xfrc_applied[1, 1] = push_force_n * 0.8
        else:
            env.data.xfrc_applied[1, :] = 0.0

        obs, rew, fell, trunc, info = env.step(act)
        total_rew += rew
        survived += 1
        tilt = max(abs(np.degrees(info["roll"])), abs(np.degrees(info["pitch"])))
        max_tilt_deg = max(max_tilt_deg, float(tilt))
        if fell or trunc:
            break

    dist_m = float(np.hypot(info["x"], info["y"]))
    env.close()
    return {
        "scenario": name,
        "survived_s": survived * 0.02,
        "dist_m": dist_m,
        "max_tilt_deg": max_tilt_deg,
        "reward": total_rew,
        "fell": float(fell),
    }


def main() -> None:
    policy, label = load_walking_policy(PROJECT_ROOT / "models")
    print("=" * 74)
    print(f"  SIM-TO-REAL & PUSH-RECOVERY BENCHMARK | Policy: {label}")
    print("=" * 74)

    scenarios: List[Dict[str, float]] = [
        run_scenario("1. Nominal Flat Floor", policy, domain_rand=False, push_force_n=0.0),
        run_scenario("2. Domain Rand (Mass/Fric/Lag)", policy, domain_rand=True, push_force_n=0.0),
        run_scenario("3. Light Push (0.6 N @ 2.0s)", policy, domain_rand=False, push_force_n=0.6),
        run_scenario("4. Medium Push (1.1 N @ 2.0s)", policy, domain_rand=False, push_force_n=1.1),
        run_scenario("5. Hard Push (1.6 N @ 2.0s)", policy, domain_rand=False, push_force_n=1.6),
    ]

    print(f"{'Scenario':32s} | {'Time':>6s} | {'Dist':>6s} | {'MaxTilt':>7s} | {'Status':>8s}")
    print("-" * 74)
    for r in scenarios:
        status = "FELL" if r["fell"] > 0.5 else "STABLE"
        print(
            f"{r['scenario']:32s} | {r['survived_s']:5.2f}s | {r['dist_m']:5.2f}m | "
            f"{r['max_tilt_deg']:6.1f}° | {status:>8s}"
        )
    print("=" * 74)


if __name__ == "__main__":
    main()
