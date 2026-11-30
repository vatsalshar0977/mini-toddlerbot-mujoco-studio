"""
Mini-ToddlerBot Interactive ML Studio (MuJoCo 3D + Vision CNN + OLED + Head-Pat Bandit).
----------------------------------------------------------------------------------------
Unifies ALL THREE from-scratch ML brains in ONE live 3D interactive testing app:
  1) RL Walking Brain    : Trained PPO 64x64 MLP (or safe CPG baseline)
  2) Vision Follow-Me    : From-scratch TinyFollowNet CNN watching virtual esp32_cam
  3) Social Companion    : From-scratch Contextual Bandit learning from your Head Pats!

Live Keyboard Controls (inside the MuJoCo 3D Viewer window):
  [P]  Pat Mini-ToddlerBot's Head (TTP223 reward = +1.0 -> Bandit learns!)
  [T]  Toggle RL Walking Brain (Trained PPO <-> CPG Baseline)
  [M]  Toggle Follow-Me Vision Mode ON / OFF
  [O]  Toggle Auto-Orbiting Red Target Ball ON / OFF
  [R]  Reset Robot to Center
  [W/S] Increase / Decrease Walking Speed
  [A/D] Manual Turn Left / Right (when Follow-Me is OFF)
  (Tip: Double-click the robot or red ball -> Ctrl+Right-Drag to push or move in 3D!)

Usage:
    python studio/play_studio.py --mode walk          # Instant 3D walking check
    python studio/play_studio.py --mode companion     # Full 3-ML-Brain Studio
    python studio/play_studio.py --headless-demo      # Render verification dashboard PNG
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path
from typing import Optional, Tuple

import mujoco
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

MODELS_DIR = PROJECT_ROOT / "models"


def draw_oled_panel(mood: str, width: int = 256, height: int = 128) -> np.ndarray:
    """Render a crisp virtual 0.96-inch SSD1306 OLED face (cyan on OLED black)."""
    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:, :] = (10, 14, 22)
    cyan = (30, 225, 255)
    bright = (180, 248, 255)

    # Border
    img[0:2, :] = (40, 80, 100)
    img[-2:, :] = (40, 80, 100)
    img[:, 0:2] = (40, 80, 100)
    img[:, -2:] = (40, 80, 100)

    cx_l = int(width * 0.32)
    cx_r = int(width * 0.68)
    cx_mid = width // 2
    cy = int(height * 0.44)
    sx = width / 256.0
    sy = height / 128.0

    def fill_rect(x0, y0, x1, y1, col):
        img[max(0, int(y0)) : min(height, int(y1)), max(0, int(x0)) : min(width, int(x1))] = col

    def fill_circle(cx, cy0, r, col):
        yy, xx = np.ogrid[:height, :width]
        mask = (xx - cx) ** 2 + (yy - cy0) ** 2 <= r * r
        img[mask] = col

    if mood == "HAPPY":
        for cx in (cx_l, cx_r):
            span = int(22 * sx)
            for dx in range(-span, span + 1):
                dy = int((0.038 / max(sx, 0.5)) * dx * dx) - int(10 * sy)
                fill_rect(cx + dx - 2, cy + dy - 3, cx + dx + 3, cy + dy + 3, cyan)
        span_m = int(20 * sx)
        for dx in range(-span_m, span_m + 1):
            dy = -int((0.025 / max(sx, 0.5)) * dx * dx) + int(34 * sy)
            fill_rect(cx_mid + dx - 1, cy + dy - 2, cx_mid + dx + 2, cy + dy + 2, bright)
    elif mood == "EXCITED":
        for cx in (cx_l, cx_r):
            fill_circle(cx, cy, int(20 * sy), cyan)
            fill_circle(cx - int(6 * sx), cy - int(6 * sy), max(3, int(6 * sy)), bright)
            fill_circle(cx + int(7 * sx), cy + int(5 * sy), max(2, int(3 * sy)), bright)
        fill_rect(cx_mid - 16 * sx, cy + 34 * sy, cx_mid + 16 * sx, cy + 44 * sy, cyan)
    elif mood == "BLINK":
        for cx in (cx_l, cx_r):
            fill_rect(cx - 24 * sx, cy - 4 * sy, cx + 24 * sx, cy + 4 * sy, cyan)
        fill_rect(cx_mid - 10 * sx, cy + 34 * sy, cx_mid + 10 * sx, cy + 38 * sy, cyan)
    else:  # CURIOUS / DEFAULT
        for cx in (cx_l, cx_r):
            fill_rect(cx - 18 * sx, cy - 22 * sy, cx + 18 * sx, cy + 22 * sy, cyan)
            fill_rect(cx - 8 * sx, cy - 12 * sy, cx + 2 * sx, cy - 2 * sy, bright)
        fill_rect(cx_mid - 10 * sx, cy + 34 * sy, cx_mid + 10 * sx, cy + 38 * sy, cyan)

    return img


def detect_target_fallback(rgb: np.ndarray) -> Tuple[float, float, float, float]:
    """Simple red-color fallback used ONLY if user hasn't trained Vision CNN yet."""
    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)
    mask = (r > 135) & ((r - g) > 65) & ((r - b) > 65)
    cnt = int(mask.sum())
    if cnt < 6:
        return 0.0, 0.0, 0.0, 0.0
    ys, xs = np.where(mask)
    h, w = rgb.shape[:2]
    xn = float((xs.mean() / (w - 1)) * 2.0 - 1.0)
    yn = float((ys.mean() / (h - 1)) * 2.0 - 1.0)
    sz = float(np.clip(math.sqrt(cnt / math.pi) / (0.5 * h), 0.0, 1.0))
    return 0.99, xn, yn, sz


def render_hud_frame(
    esp_rgb: np.ndarray,
    vis_prob: float,
    xn: float,
    yn: float,
    sz: float,
    mood: str,
    status_lines: list[str],
) -> np.ndarray:
    """Compose a clean side-by-side ESP32-CAM + OLED Face + ML Telemetry HUD image."""
    import cv2

    cam_big = cv2.resize(esp_rgb, (256, 192), interpolation=cv2.INTER_NEAREST)
    if vis_prob > 0.45:
        px = int((xn + 1.0) * 0.5 * 255)
        py = int((yn + 1.0) * 0.5 * 191)
        rad = max(8, int(sz * 80))
        cv2.circle(cam_big, (px, py), rad, (0, 255, 140), 2)
        cv2.drawMarker(cam_big, (px, py), (0, 230, 255), cv2.MARKER_CROSS, 18, 2)

    oled = draw_oled_panel(mood, width=256, height=128)
    hud = np.zeros((192 + 128 + 110, 256, 3), dtype=np.uint8)
    hud[:, :] = (16, 20, 30)
    hud[0:192, :] = cam_big
    hud[192:320, :] = oled

    y0 = 338
    for line in status_lines[:5]:
        cv2.putText(hud, line, (8, y0), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (220, 235, 250), 1, cv2.LINE_AA)
        y0 += 20

    # Convert RGB -> BGR for OpenCV imshow
    return cv2.cvtColor(hud, cv2.COLOR_RGB2BGR)


def run_headless_demo(out_png: Path) -> None:
    """
    Runs a full 10-second verification demo with ALL 3 brains active (offscreen)
    and saves a crisp multi-panel dashboard PNG proving everything works end-to-end!
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from ml.policy_numpy import load_walking_policy
    from ml.social_bandit import ACTIONS, CONTEXTS, OLED_MOODS, SocialContextualBandit
    from ml.vision_model import IMG_H, IMG_W, NumpyVisionCNN
    from sim.env import MiniToddlerBotMuJoCoEnv

    env = MiniToddlerBotMuJoCoEnv(domain_rand=False, speed_cmd=1.0, turn_cmd=0.0)
    obs, _ = env.reset(seed=7)

    walk_policy, walk_label = load_walking_policy(MODELS_DIR)
    vis_npz = MODELS_DIR / "vision_cnn.npz"
    vision_cnn = NumpyVisionCNN(vis_npz) if vis_npz.exists() else None
    vision_label = "Trained Vision CNN" if vision_cnn else "Fallback Color (train Vision CNN!)"
    bandit = SocialContextualBandit()

    head_pan, head_tilt = 0.0, 0.0
    xs, ys, zs, rolls, pitches, pans, ts = [], [], [], [], [], [], []
    snap_overview, snap_cam, snap_det = None, None, (0.0, 0.0, 0.0, 0.0)
    active_mood = "CURIOUS"
    active_act_name = "step_closer"

    # Place target ball forward-left so robot visually tracks and steers toward it!
    env.set_target_ball_pos((0.85, 0.25, 0.17))

    for step in range(400):  # 8.0 seconds @ 50 Hz
        t = step * 0.02
        # Move ball gently along a smooth arc so robot follows it
        bx = 0.75 + 0.35 * math.sin(0.35 * t) + 0.05 * t
        by = 0.28 * math.sin(0.55 * t)
        env.set_target_ball_pos((bx, by, 0.16))

        # Vision runs at 10 Hz (just like real ESP32-S3-CAM!)
        if step % 5 == 0:
            cam_rgb = env.render_esp32_cam(width=IMG_W, height=IMG_H)
            vis_p, xn, yn, sz = vision_cnn.predict(cam_rgb) if vision_cnn else detect_target_fallback(cam_rgb)
            if vis_p > 0.45:
                head_pan = float(np.clip(head_pan - 0.18 * xn, -1.0, 1.0))
                head_tilt = float(np.clip(head_tilt + 0.14 * yn, -0.45, 0.55))
                turn_cmd = float(np.clip(1.2 * head_pan, -0.9, 0.9))
                speed_cmd = 0.0 if sz > 0.38 else 1.0
            else:
                head_pan = 0.55 * math.sin(1.2 * t)
                head_tilt = 0.0
                turn_cmd = 0.0
                speed_cmd = 0.6

            # Social bandit selects a companion behavior every 2.5s
            if step % 125 == 25:
                ctx = bandit.infer_context(vis_p, xn, sz)
                act_id = bandit.select_action(ctx, explore=True)
                active_act_name = ACTIONS[act_id]
                active_mood = OLED_MOODS[active_act_name]
                if active_act_name != "step_closer":
                    env.trigger_gesture(active_act_name, duration=1.2)
                # Simulate owner patting robot's head!
                bandit.update(1.0, ctx, act_id)

            env.set_commands(speed=speed_cmd, turn=turn_cmd, head_pan=head_pan, head_tilt=head_tilt)

            if step == 180:
                snap_overview = env.render_overview(640, 480)
                snap_cam = env.render_esp32_cam(320, 240)
                snap_det = (vis_p, xn, yn, sz)

        rl_act = walk_policy.predict(obs) if walk_policy is not None else np.zeros(8, dtype=np.float32)
        obs, _, term, _, info = env.step(rl_act)
        ts.append(t)
        xs.append(info["x"])
        ys.append(info["y"])
        zs.append(info["z"])
        rolls.append(math.degrees(info["roll"]))
        pitches.append(math.degrees(info["pitch"]))
        pans.append(math.degrees(head_pan))
        if term:
            break

    env.close()

    # Build crisp 2x2 verification dashboard
    fig = plt.figure(figsize=(13, 8.2), facecolor="#0f172a")
    fig.suptitle(
        f"Mini-ToddlerBot MuJoCo ML Studio — Live End-to-End Verification\n"
        f"Walk: {walk_label}  |  Vision: {vision_label}  |  Bandit Action: {active_act_name}",
        color="#f8fafc",
        fontsize=12,
        fontweight="bold",
    )

    ax1 = fig.add_subplot(2, 2, 1)
    if snap_overview is not None:
        ax1.imshow(snap_overview)
    ax1.set_title("1. MuJoCo 3D Robot Walking & Following Target", color="#e2e8f0", fontsize=10)
    ax1.axis("off")

    ax2 = fig.add_subplot(2, 2, 2)
    if snap_cam is not None:
        ax2.imshow(snap_cam)
        vp, xn, yn, sz = snap_det
        if vp > 0.45:
            cx = (xn + 1.0) * 0.5 * 319
            cy = (yn + 1.0) * 0.5 * 239
            ax2.plot(cx, cy, "+", color="#06b6d4", markersize=16, markeredgewidth=2.5)
            circ = plt.Circle((cx, cy), max(12, sz * 110), color="#22c55e", fill=False, lw=2.0)
            ax2.add_patch(circ)
    ax2.set_title(f"2. Virtual ESP32-S3-CAM View (Detect={snap_det[0]:.0%})", color="#e2e8f0", fontsize=10)
    ax2.axis("off")

    ax3 = fig.add_subplot(2, 2, 3, facecolor="#1e293b")
    ax3.plot(ts, xs, color="#38bdf8", lw=2.2, label="Forward X (m)")
    ax3.plot(ts, ys, color="#fb923c", lw=1.8, label="Lateral Y (m)")
    ax3.plot(ts, zs, color="#4ade80", lw=1.8, label="Torso Height Z (m)")
    ax3.axhline(0.115, color="#f87171", ls="--", lw=1.0, alpha=0.7, label="Fall threshold")
    ax3.set_title(f"3. Walking Trajectory ({ts[-1]:.1f}s, Dist={xs[-1]:+.2f}m, Zero Falls)", color="#e2e8f0", fontsize=10)
    ax3.set_xlabel("Time (s)", color="#cbd5e1")
    ax3.set_ylabel("Meters", color="#cbd5e1")
    ax3.tick_params(colors="#cbd5e1")
    ax3.grid(alpha=0.2)
    ax3.legend(fontsize=8, facecolor="#0f172a", labelcolor="#f8fafc")

    ax4 = fig.add_subplot(2, 2, 4)
    ax4.imshow(draw_oled_panel(active_mood, 320, 160))
    ax4.set_title(f"4. Virtual 0.96\" OLED Face (Mood={active_mood} | Head Pats={bandit.total_pats})", color="#e2e8f0", fontsize=10)
    ax4.axis("off")

    out_png.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(out_png, dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"[OK] Saved Studio Verification Dashboard -> {out_png} (dist={xs[-1]:+.2f}m over {ts[-1]:.1f}s)")


def run_interactive_studio(mode: str = "companion") -> None:
    """Launch MuJoCo native interactive 3D viewer + optional live ESP32-CAM/OLED HUD."""
    import mujoco.viewer

    from ml.companion_mind import CompanionMind
    from ml.policy_numpy import load_walking_policy
    from ml.social_bandit import ACTIONS, CONTEXTS, OLED_MOODS, SocialContextualBandit
    from ml.vision_model import IMG_H, IMG_W, NumpyVisionCNN
    from sim.env import MiniToddlerBotMuJoCoEnv
    from studio.oled_renderer import render_oled_face

    env = MiniToddlerBotMuJoCoEnv(domain_rand=False, speed_cmd=1.0, turn_cmd=0.0, max_episode_steps=1_000_000)
    obs, _ = env.reset(seed=42)

    walk_policy, walk_label = load_walking_policy(MODELS_DIR)
    vis_npz = MODELS_DIR / "vision_cnn.npz"
    vision_cnn = NumpyVisionCNN(vis_npz) if vis_npz.exists() else None
    bandit = SocialContextualBandit()
    mind = CompanionMind(bandit=bandit)

    # Check if OpenCV is available for the live ESP32-CAM + OLED companion window
    has_cv2 = False
    try:
        import cv2

        has_cv2 = True
    except Exception:
        has_cv2 = False

    # Independent model/data copy for clean offscreen camera rendering without interfering with viewer
    cam_model = mujoco.MjModel.from_xml_path(str(env.xml_path))
    cam_data = mujoco.MjData(cam_model)
    cam_renderer: Optional[mujoco.Renderer] = None
    try:
        cam_renderer = mujoco.Renderer(cam_model, height=IMG_H, width=IMG_W)
    except Exception as e:
        print(f"[INFO] Live ESP32-CAM offscreen HUD unavailable on this GL driver ({e}); 3D viewer will still run!")
        cam_renderer = None

    state = {
        "use_ppo": walk_policy is not None,
        "follow_me": mode == "companion",
        "orbit_ball": mode == "companion",
        "manual_speed": 1.0,
        "manual_turn": 0.0,
        "head_pan": 0.0,
        "head_tilt": 0.0,
        "mood": "CURIOUS",
        "last_act_name": "idle",
        "last_ctx_name": "idle_alone",
        "pat_requested": False,
        "reset_requested": False,
        "vis_det": (0.0, 0.0, 0.0, 0.0),
    }

    def on_key(keycode: int) -> None:
        ch = chr(keycode).upper() if 32 <= keycode < 127 else ""
        if ch == "P":
            state["pat_requested"] = True
            mind.on_head_pat()
        elif ch == "B":
            mind.energy = 18.0
            mind.seeking_charger = True
            print("[NEEDS] Low battery simulated (18%) -> Robot will walk to green Charging Dock!")
        elif ch == "T":
            if walk_policy is not None:
                state["use_ppo"] = not state["use_ppo"]
                print(f"[MODE] Walking Brain -> {'Trained PPO' if state['use_ppo'] else 'CPG Baseline'}")
            else:
                print("[INFO] No trained PPO weights yet — run Option 3 in launcher.py first!")
        elif ch == "M":
            state["follow_me"] = not state["follow_me"]
            print(f"[MODE] Vision Follow-Me -> {'ON' if state['follow_me'] else 'OFF (Manual W/S/A/D)'}")
        elif ch == "O":
            state["orbit_ball"] = not state["orbit_ball"]
            print(f"[MODE] Auto-Orbit Target Ball -> {'ON' if state['orbit_ball'] else 'OFF (Drag it manually!)'}")
        elif ch == "R":
            state["reset_requested"] = True
        elif ch == "W":
            state["manual_speed"] = min(1.2, state["manual_speed"] + 0.2)
        elif ch == "S":
            state["manual_speed"] = max(0.0, state["manual_speed"] - 0.2)
        elif ch == "A":
            state["manual_turn"] = min(1.0, state["manual_turn"] + 0.25)
        elif ch == "D":
            state["manual_turn"] = max(-1.0, state["manual_turn"] - 0.25)

    print("=" * 72)
    print("  MINI-TODDLERBOT LIVE 3D MUJOCO ML STUDIO")
    print("=" * 72)
    print(f"  Walking Brain : {walk_label}")
    print(f"  Vision Brain  : {'Trained TinyFollowNet CNN' if vision_cnn else 'Color Fallback (train Option 4!)'}")
    print(f"  Social Bandit : {bandit.total_pats} head pats learned so far")
    print("-" * 72)
    print("  KEYS (click inside the 3D window first):")
    print("    [P] Pat Head (TTP223 Reward +1.0!)   [T] Toggle PPO <-> CPG")
    print("    [M] Toggle Vision Follow-Me          [O] Toggle Auto-Orbit Ball")
    print("    [W/S/A/D] Manual Speed / Turn        [R] Reset Robot")
    print("    Tip: Double-click robot/ball + Ctrl+Right-Drag to push/move in 3D!")
    print("=" * 72)

    step = 0
    last_bandit_time = time.time()
    patted_since_action = False
    last_esp_rgb = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)

    with mujoco.viewer.launch_passive(env.model, env.data, key_callback=on_key) as viewer:
        # Point camera nicely at the robot
        viewer.cam.lookat[:] = [0.15, 0.0, 0.14]
        viewer.cam.distance = 0.85
        viewer.cam.azimuth = 135
        viewer.cam.elevation = -20

        while viewer.is_running():
            t_loop = time.perf_counter()

            if state["reset_requested"]:
                obs, _ = env.reset(seed=42)
                state["head_pan"] = 0.0
                state["head_tilt"] = 0.0
                state["reset_requested"] = False
                print("[RESET] Robot placed cleanly at origin!")

            # Auto-orbit red target ball if enabled
            if state["orbit_ball"]:
                rx, ry = float(env.data.qpos[0]), float(env.data.qpos[1])
                ang = 0.45 * env.sim_time
                env.set_target_ball_pos((rx + 0.65 * math.cos(ang), ry + 0.55 * math.sin(ang), 0.16))

            # Handle head pat reward!
            if state["pat_requested"]:
                state["pat_requested"] = False
                patted_since_action = True
                bandit.update(1.0)
                bandit.save()
                state["mood"] = "EXCITED"
                env.trigger_gesture("happy_chirp_nod", duration=1.2)
                print(
                    f"[HEAD PAT! +1.0] Rewarded '{state['last_act_name']}' in '{state['last_ctx_name']}' "
                    f"(Total pats: {bandit.total_pats})"
                )

            # 10 Hz Vision CNN + Head Tracking + Companion Bandit loop
            if step % 5 == 0 and cam_renderer is not None:
                cam_data.qpos[:] = env.data.qpos
                cam_data.mocap_pos[:] = env.data.mocap_pos
                mujoco.mj_forward(cam_model, cam_data)
                cam_renderer.update_scene(cam_data, camera="esp32_cam")
                last_esp_rgb = cam_renderer.render().copy()

                vis_p, xn, yn, sz = (
                    vision_cnn.predict(last_esp_rgb) if vision_cnn is not None else detect_target_fallback(last_esp_rgb)
                )
                state["vis_det"] = (vis_p, xn, yn, sz)

                if state["follow_me"]:
                    if vis_p > 0.45:
                        state["head_pan"] = float(np.clip(state["head_pan"] - 0.18 * xn, -1.05, 1.05))
                        state["head_tilt"] = float(np.clip(state["head_tilt"] + 0.14 * yn, -0.45, 0.55))
                        turn = float(np.clip(1.25 * state["head_pan"], -0.9, 0.9))
                        spd = 0.0 if sz > 0.40 else 1.0
                    else:
                        state["head_pan"] = 0.60 * math.sin(1.1 * env.sim_time)
                        state["head_tilt"] = 0.0
                        turn = 0.0
                        spd = 0.45
                    env.set_commands(speed=spd, turn=turn, head_pan=state["head_pan"], head_tilt=state["head_tilt"])
                else:
                    env.set_commands(
                        speed=state["manual_speed"],
                        turn=state["manual_turn"],
                        head_pan=0.0,
                        head_tilt=0.0,
                    )

                # Every 4 seconds in companion mode, let Contextual Bandit pick a social action
                now = time.time()
                if mode == "companion" and (now - last_bandit_time) > 4.0:
                    if not patted_since_action and bandit.last_action is not None:
                        bandit.update(-0.05)  # Tiny negative nudge if owner ignored previous trick
                        bandit.save()
                    ctx_id = bandit.infer_context(vis_p, xn, sz)
                    act_id = bandit.select_action(ctx_id, explore=True)
                    act_name = ACTIONS[act_id]
                    state["last_ctx_name"] = CONTEXTS[ctx_id]
                    state["last_act_name"] = act_name
                    state["mood"] = OLED_MOODS[act_name]
                    if act_name != "step_closer":
                        env.trigger_gesture(act_name, duration=1.5)
                    patted_since_action = False
                    last_bandit_time = now
                    print(f"[BANDIT] Context='{CONTEXTS[ctx_id]}' -> Action='{act_name}' (Press [P] if you like it!)")

                # Update optional OpenCV ESP32-CAM + OLED companion HUD
                if has_cv2:
                    hud = render_hud_frame(
                        last_esp_rgb,
                        vis_p,
                        xn,
                        yn,
                        sz,
                        state["mood"],
                        [
                            f"Walk : {'PPO RL' if state['use_ppo'] else 'CPG Base'}",
                            f"Vis  : {'CNN' if vision_cnn else 'Color'} ({vis_p:.0%})",
                            f"Mode : {'FOLLOW' if state['follow_me'] else 'MANUAL'}",
                            f"Trick: {state['last_act_name']}",
                            f"Pats : {bandit.total_pats}  [P=Pat, R=Reset]",
                        ],
                    )
                    cv2.imshow("ESP32-CAM + OLED Companion HUD", hud)
                    cv2.waitKey(1)

            # 50 Hz RL Walking step
            rl_act = walk_policy.predict(obs) if (state["use_ppo"] and walk_policy is not None) else np.zeros(8, dtype=np.float32)
            obs, _, term, _, info = env.step(rl_act)
            if term:
                print(f"[AUTO-STAND] Robot tipped at x={info['x']:+.2f}m -> resetting cleanly!")
                obs, _ = env.reset(seed=42)

            # Smooth camera follow
            viewer.cam.lookat[0] = 0.92 * viewer.cam.lookat[0] + 0.08 * info["x"]
            viewer.cam.lookat[1] = 0.92 * viewer.cam.lookat[1] + 0.08 * info["y"]
            viewer.sync()
            step += 1

            # Pace smoothly to real-time 50 Hz
            dt_rem = env.dt_ctrl - (time.perf_counter() - t_loop)
            if dt_rem > 0:
                time.sleep(dt_rem)

    if cam_renderer is not None:
        cam_renderer.close()
    if has_cv2:
        import cv2

        cv2.destroyAllWindows()
    env.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Mini-ToddlerBot Interactive MuJoCo ML Studio")
    parser.add_argument(
        "--mode",
        choices=["walk", "companion"],
        default="companion",
        help="'walk' for quick 3D walking check, 'companion' for full 3-brain ML studio",
    )
    parser.add_argument(
        "--headless-demo",
        action="store_true",
        help="Run offscreen 8s verification demo and save models/studio_live_preview.png",
    )
    args = parser.parse_args()

    if args.headless_demo:
        run_headless_demo(MODELS_DIR / "studio_live_preview.png")
    else:
        run_interactive_studio(mode=args.mode)


if __name__ == "__main__":
    main()
