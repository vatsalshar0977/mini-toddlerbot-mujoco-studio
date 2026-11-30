"""
Mini-ToddlerBot Studio — Dead-Simple 1-Click Launcher.
------------------------------------------------------
No PowerShell quoting. No nested folders. No broken Webots worlds.
Run directly via `python launcher.py` or double-click `START_HERE.bat`.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check_env() -> None:
    print("\n" + "=" * 66)
    print("  ENVIRONMENT & RTX GPU CHECK")
    print("=" * 66)
    print(f"  Python  : {sys.version.split()[0]} ({sys.executable})")
    for pkg in ["mujoco", "gymnasium", "numpy", "torch", "stable_baselines3", "cv2", "matplotlib"]:
        found = importlib.util.find_spec(pkg) is not None
        status = "OK" if found else "MISSING (run Option 1!)"
        print(f"  {pkg:18s}: {status}")
    try:
        import torch

        if torch.cuda.is_available():
            print(f"  GPU CUDA          : READY ({torch.cuda.get_device_name(0)})")
        else:
            print("  GPU CUDA          : CPU mode (still runs great!)")
    except Exception:
        pass
    print("=" * 66)


def run_cmd(args: list[str]) -> None:
    print(f"\n>>> Running: {' '.join(args)}\n")
    try:
        subprocess.run(args, cwd=str(ROOT), check=False)
    except KeyboardInterrupt:
        print("\n[Stopped cleanly]")


def main() -> None:
    py = sys.executable
    while True:
        models_dir = ROOT / "models"
        has_walk = (models_dir / "walking_policy.npz").exists() or (models_dir / "walking_policy.zip").exists()
        has_vis = (models_dir / "vision_cnn.npz").exists()
        has_ban = (models_dir / "social_bandit.json").exists()

        print("\n" + "=" * 66)
        print("   MINI-TODDLERBOT MUJOCO ML STUDIO (10-DOF BIPED COMPANION)")
        print("=" * 66)
        print(f"  Brain #1 (RL Walking PPO)   : {'TRAINED' if has_walk else 'Not trained yet (CPG ready)'}")
        print(f"  Brain #2 (Vision CNN)       : {'TRAINED' if has_vis else 'Not trained yet'}")
        print(f"  Brain #3 (Head-Pat Bandit)  : {'SAVED' if has_ban else 'Fresh Q-table'}")
        print("-" * 66)
        print("  [1] Install / Check Requirements (MuJoCo + ML libs)")
        print("  [2] Watch Robot Walk in MuJoCo 3D NOW (instant test!)")
        print("  [3] Train ML Brain #1: RL Walking Policy (PPO from scratch)")
        print("  [4] Train ML Brain #2: Vision Follow-Me CNN (from scratch)")
        print("  [5] Train ML Brain #3: Head-Pat Social Bandit (quick demo)")
        print("  [6] Launch FULL 3D ML Companion Studio (Walk + Vision + Pats!)")
        print("  [7] Export ALL Trained Brains -> ESP32-S3 C++ Firmware Headers")
        print("  [8] Run Sim-to-Real Push-Recovery Benchmark (MG90S Stress Test)")
        print("  [9] Test Wi-Fi UDP Telemetry Bridge (Local Loopback)")
        print("  [0] Exit")
        print("=" * 66)

        choice = input("Pick an option (0-9): ").strip()

        if choice == "1":
            run_cmd([py, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])
            check_env()
        elif choice == "2":
            run_cmd([py, str(ROOT / "studio" / "play_studio.py"), "--mode", "walk"])
        elif choice == "3":
            steps = input("Training steps? [Enter for 200000 (~2-3 min), or 50000 for quick test]: ").strip()
            steps = steps if steps.isdigit() else "200000"
            run_cmd([py, str(ROOT / "ml" / "train_walk_ppo.py"), "--steps", steps, "--envs", "8"])
        elif choice == "4":
            samples = input("Camera frames to capture? [Enter for 1500 (~30 sec total)]: ").strip()
            samples = samples if samples.isdigit() else "1500"
            run_cmd([py, str(ROOT / "ml" / "train_vision_cnn.py"), "--samples", samples, "--epochs", "30"])
        elif choice == "5":
            run_cmd([py, str(ROOT / "ml" / "social_bandit.py"), "--simulate", "160"])
        elif choice == "6":
            run_cmd([py, str(ROOT / "studio" / "play_studio.py"), "--mode", "companion"])
        elif choice == "7":
            run_cmd([py, str(ROOT / "ml" / "export_to_esp32.py")])
        elif choice == "8":
            run_cmd([py, str(ROOT / "sim" / "sysid_bench.py")])
        elif choice == "9":
            run_cmd([py, str(ROOT / "studio" / "wifi_bridge.py"), "--sim-loopback"])
        elif choice == "0":
            print("See you next time!")
            break
        else:
            print("Please enter a number from 0 to 9.")


if __name__ == "__main__":
    main()
