"""
Mini-ToddlerBot 10-DOF MuJoCo Gymnasium Environment.
---------------------------------------------------
Unifies realistic MG90S biped physics, residual RL walking, domain randomization,
virtual ESP32-S3-CAM RGB rendering, virtual MPU-6050 IMU, and TTP223 head-touch
in ONE clean, fast, cross-platform MuJoCo simulation.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_XML_PATH = PROJECT_ROOT / "model" / "mini_toddlerbot.xml"


def quat_to_rpy(q: np.ndarray) -> Tuple[float, float, float]:
    """Convert MuJoCo [w, x, y, z] quaternion to (roll, pitch, yaw) in radians."""
    w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    sinp = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    pitch = math.asin(sinp)
    yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    return roll, pitch, yaw


def projected_gravity(q: np.ndarray) -> np.ndarray:
    """World down vector (0, 0, -1) expressed in robot body frame (matches IMU accel)."""
    w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    gx = -2.0 * (x * z - w * y)
    gy = -2.0 * (y * z + w * x)
    gz = -(1.0 - 2.0 * (x * x + y * y))
    return np.array([gx, gy, gz], dtype=np.float32)


class MiniToddlerBotMuJoCoEnv(gym.Env):
    """
    10-DOF Mini-ToddlerBot Gymnasium Environment (50 Hz control, 500 Hz physics).

    Actuator indices (m.nu == 10):
      0: l_hip_roll       3: r_hip_roll       6: l_shoulder_pitch   8: head_pan
      1: l_hip_pitch      4: r_hip_pitch      7: r_shoulder_pitch   9: head_tilt
      2: l_ankle_pitch    5: r_ankle_pitch

    RL Action space (8-dim, [-1, +1]):
      Residual joint offsets (±residual_scale rad) added on top of the tuned 2.05 Hz
      CPG walking gait for indices 0..7 (legs + arms). Head pan/tilt (8, 9) are driven
      by the Vision CNN controller or social gestures.

    Observation space (28-dim — 100% available on real ESP32-S3 + MPU-6050 hardware!):
      [roll, pitch, gyro_x, gyro_y, gyro_z, proj_gx, proj_gy, proj_gz,
       speed_cmd, turn_cmd, sin(phase), cos(phase),
       prev_action (8), prev2_action (8)]
    """

    metadata = {"render_modes": ["rgb_array"], "render_fps": 50}

    def __init__(
        self,
        xml_path: str | Path = DEFAULT_XML_PATH,
        domain_rand: bool = True,
        residual_scale: float = 0.14,
        gait_freq: float = 2.05,
        max_episode_steps: int = 750,  # 15 seconds @ 50 Hz
        speed_cmd: float = 1.0,
        turn_cmd: float = 0.0,
        randomize_commands: bool = False,
    ) -> None:
        super().__init__()
        self.xml_path = Path(xml_path)
        if not self.xml_path.exists():
            raise FileNotFoundError(f"MuJoCo XML not found: {self.xml_path}")

        self.model = mujoco.MjModel.from_xml_path(str(self.xml_path))
        self.data = mujoco.MjData(self.model)

        self.domain_rand = bool(domain_rand)
        self.residual_scale = float(residual_scale)
        self.gait_freq = float(gait_freq)
        self.max_episode_steps = int(max_episode_steps)
        self.base_speed_cmd = float(speed_cmd)
        self.base_turn_cmd = float(turn_cmd)
        self.randomize_commands = bool(randomize_commands)

        self.dt_ctrl = 0.02  # 50 Hz (matches PCA9685 MG90S servo refresh!)
        self.n_substeps = max(1, int(round(self.dt_ctrl / self.model.opt.timestep)))

        # Store nominal physics parameters for safe domain randomization resets
        self._nom_body_mass = self.model.body_mass.copy()
        self._nom_geom_friction = self.model.geom_friction.copy()
        self._nom_kp = self.model.actuator_gainprm[:, 0].copy()
        self._ctrl_low = self.model.actuator_ctrlrange[:, 0].copy()
        self._ctrl_high = self.model.actuator_ctrlrange[:, 1].copy()
        self._target_mocap_id = self.model.body_mocapid[
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "target_ball")
        ]

        # Gym spaces
        self.action_space = spaces.Box(low=-1.0, high=1.0, shape=(8,), dtype=np.float32)
        self.observation_space = spaces.Box(low=-10.0, high=10.0, shape=(28,), dtype=np.float32)

        # Runtime state
        self.step_count = 0
        self.sim_time = 0.0
        self.phase = 0.0
        self.speed_cmd = self.base_speed_cmd
        self.turn_cmd = self.base_turn_cmd
        self.head_cmd = np.zeros(2, dtype=np.float64)
        self.gesture_name: Optional[str] = None
        self.gesture_timer = 0.0

        # Realistic MG90S servo state (lag + gear backlash)
        self.servo_tau = 0.035
        self.backlash = 0.008
        self.imu_noise_std = 0.015
        self.filtered_ctrl = np.zeros(10, dtype=np.float64)
        self.prev_action = np.zeros(8, dtype=np.float32)
        self.prev2_action = np.zeros(8, dtype=np.float32)
        self._last_pos = np.zeros(3, dtype=np.float64)

        # Lazy offscreen renderers (created on first camera call)
        self._cam_renderer: Optional[mujoco.Renderer] = None
        self._overview_renderer: Optional[mujoco.Renderer] = None

    # ------------------------------------------------------------------
    # CPG Baseline + Social Gestures
    # ------------------------------------------------------------------
    def compute_cpg_targets(
        self, roll: float, pitch: float, gx: float, gy: float
    ) -> np.ndarray:
        """Compute verified 2.05 Hz flat-foot biped CPG + IMU stabilization targets."""
        ramp = min(1.0, self.sim_time / 0.8) * float(np.clip(self.speed_cmd, 0.0, 1.2))
        turn = float(np.clip(self.turn_cmd, -1.0, 1.0))

        # Active IMU ankle/hip balance stabilization
        r_stab = -0.16 * roll - 0.020 * gx
        p_stab = -0.22 * pitch - 0.025 * gy

        # Quadrature hip-roll weight shift + banked turn bias
        r_cmd = -ramp * 0.19 * math.sin(self.phase) + ramp * 0.045 * turn

        # Differential sagittal stride
        l_hp = ramp * 0.22 * (1.0 - 0.12 * turn) * math.cos(self.phase)
        r_hp = -ramp * 0.22 * (1.0 + 0.12 * turn) * math.cos(self.phase)

        # Keep feet parallel to floor + pitch damping
        l_ank = -l_hp + p_stab
        r_ank = -r_hp + p_stab

        # Natural arm counter-swing
        l_arm = -1.0 * l_hp
        r_arm = -1.0 * r_hp

        head_pan = float(self.head_cmd[0])
        head_tilt = float(self.head_cmd[1])

        # Overlay social gesture if active (wave, happy nod, curious tilt)
        if self.gesture_timer > 0.0 and self.gesture_name:
            gt = self.gesture_timer
            if self.gesture_name == "wave_friendly":
                r_arm = -1.25 + 0.30 * math.sin(14.0 * gt)
                head_tilt = -0.15
            elif self.gesture_name == "happy_chirp_nod":
                head_tilt = 0.28 * math.sin(14.0 * gt)
                l_arm = -0.45 + 0.20 * math.sin(14.0 * gt)
                r_arm = -0.45 + 0.20 * math.sin(14.0 * gt)
            elif self.gesture_name == "curious_head_tilt":
                head_pan = float(np.clip(head_pan + 0.35 * math.sin(4.0 * gt), -1.1, 1.1))
                head_tilt = -0.25

        return np.array(
            [
                r_cmd + r_stab,
                l_hp,
                l_ank,
                r_cmd + r_stab,
                r_hp,
                r_ank,
                l_arm,
                r_arm,
                head_pan,
                head_tilt,
            ],
            dtype=np.float64,
        )

    def trigger_gesture(self, name: str, duration: float = 1.6) -> None:
        """Trigger a timed social gesture (wave_friendly, happy_chirp_nod, curious_head_tilt)."""
        self.gesture_name = name
        self.gesture_timer = float(duration)

    def set_commands(
        self,
        speed: Optional[float] = None,
        turn: Optional[float] = None,
        head_pan: Optional[float] = None,
        head_tilt: Optional[float] = None,
    ) -> None:
        """Update live walking velocity and head pan/tilt commands."""
        if speed is not None:
            self.speed_cmd = float(np.clip(speed, 0.0, 1.2))
        if turn is not None:
            self.turn_cmd = float(np.clip(turn, -1.0, 1.0))
        if head_pan is not None:
            self.head_cmd[0] = float(np.clip(head_pan, -1.15, 1.15))
        if head_tilt is not None:
            self.head_cmd[1] = float(np.clip(head_tilt, -0.55, 0.65))

    def set_target_ball_pos(self, xyz: Tuple[float, float, float] | np.ndarray) -> None:
        """Move the virtual red target ball in world coordinates."""
        self.data.mocap_pos[self._target_mocap_id] = np.asarray(xyz, dtype=np.float64)

    def get_target_ball_pos(self) -> np.ndarray:
        return self.data.mocap_pos[self._target_mocap_id].copy()

    # ------------------------------------------------------------------
    # Observation & Domain Randomization
    # ------------------------------------------------------------------
    def _apply_domain_randomization(self) -> None:
        self.model.body_mass[:] = self._nom_body_mass
        self.model.geom_friction[:] = self._nom_geom_friction
        self.model.actuator_gainprm[:, 0] = self._nom_kp
        self.servo_tau = 0.035
        self.backlash = 0.008
        self.imu_noise_std = 0.010

        if not self.domain_rand:
            return

        rng = self.np_random
        # Randomize link masses ±10% (simulates 3D print infill / battery weight variance)
        self.model.body_mass[:] = self._nom_body_mass * rng.uniform(0.90, 1.10, size=self._nom_body_mass.shape)
        # Randomize floor/foot friction (tile vs wood vs rubber mat)
        fric_scale = float(rng.uniform(0.75, 1.30))
        self.model.geom_friction[:, 0] = self._nom_geom_friction[:, 0] * fric_scale
        # Randomize MG90S servo stiffness & lag (battery voltage 6.0V -> 5.6V droop)
        self.model.actuator_gainprm[:, 0] = self._nom_kp * rng.uniform(0.85, 1.15, size=self._nom_kp.shape)
        self.servo_tau = float(rng.uniform(0.025, 0.050))
        self.backlash = float(rng.uniform(0.004, 0.015))
        self.imu_noise_std = float(rng.uniform(0.008, 0.025))

    def _get_obs(self) -> np.ndarray:
        quat = self.data.sensor("imu_quat").data
        gyro = self.data.sensor("imu_gyro").data.copy()
        roll, pitch, _ = quat_to_rpy(quat)
        pgrav = projected_gravity(quat)

        if self.domain_rand:
            roll += float(self.np_random.normal(0.0, self.imu_noise_std))
            pitch += float(self.np_random.normal(0.0, self.imu_noise_std))
            gyro += self.np_random.normal(0.0, self.imu_noise_std * 2.5, size=3)

        obs = np.concatenate(
            [
                np.array(
                    [
                        roll,
                        pitch,
                        gyro[0] * 0.2,
                        gyro[1] * 0.2,
                        gyro[2] * 0.2,
                        pgrav[0],
                        pgrav[1],
                        pgrav[2],
                        self.speed_cmd,
                        self.turn_cmd,
                        math.sin(self.phase),
                        math.cos(self.phase),
                    ],
                    dtype=np.float32,
                ),
                self.prev_action,
                self.prev2_action,
            ]
        )
        return obs

    # ------------------------------------------------------------------
    # Gymnasium Core API
    # ------------------------------------------------------------------
    def reset(
        self, *, seed: Optional[int] = None, options: Optional[Dict[str, Any]] = None
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        super().reset(seed=seed)
        mujoco.mj_resetData(self.model, self.data)
        self._apply_domain_randomization()

        self.step_count = 0
        self.sim_time = 0.0
        self.phase = float(self.np_random.uniform(0.0, 2.0 * math.pi)) if self.domain_rand else 0.0
        self.speed_cmd = self.base_speed_cmd
        self.turn_cmd = self.base_turn_cmd
        if self.randomize_commands:
            self.speed_cmd = float(self.np_random.choice([0.7, 1.0, 1.0, 1.0]))
            self.turn_cmd = float(self.np_random.uniform(-0.6, 0.6))

        self.head_cmd[:] = 0.0
        self.gesture_name = None
        self.gesture_timer = 0.0
        self.filtered_ctrl[:] = 0.0
        self.prev_action[:] = 0.0
        self.prev2_action[:] = 0.0

        # Small initial settling perturbation during domain randomization
        if self.domain_rand:
            self.data.qpos[7:] += self.np_random.uniform(-0.02, 0.02, size=self.model.nu)
        mujoco.mj_forward(self.model, self.data)
        self._last_pos = self.data.qpos[:3].copy()

        return self._get_obs(), {}

    def step(self, action: np.ndarray) -> Tuple[np.ndarray, float, bool, bool, Dict[str, Any]]:
        action = np.asarray(action, dtype=np.float32)
        action = np.clip(action, -1.0, 1.0)

        quat = self.data.sensor("imu_quat").data
        gyro = self.data.sensor("imu_gyro").data
        roll, pitch, yaw = quat_to_rpy(quat)

        # 1) CPG baseline + RL residual (strictly leashed for real MG90S hardware safety!)
        target = self.compute_cpg_targets(roll, pitch, float(gyro[0]), float(gyro[1]))
        target[:8] += action * self.residual_scale

        # 2) Simulate MG90S first-order lag + gear backlash deadzone
        alpha = self.dt_ctrl / (self.servo_tau + self.dt_ctrl)
        delta = target - self.filtered_ctrl
        deadzone = np.where(np.abs(delta) < self.backlash, 0.0, delta)
        self.filtered_ctrl = np.clip(
            self.filtered_ctrl + alpha * deadzone, self._ctrl_low, self._ctrl_high
        )
        self.data.ctrl[:] = self.filtered_ctrl

        # 3) Occasional random light push during training (robustness to real bumps!)
        if self.domain_rand and self.step_count > 60 and self.np_random.random() < 0.006:
            self.data.xfrc_applied[1, :3] = self.np_random.uniform(-0.45, 0.45, size=3)
            self.data.xfrc_applied[1, 2] = 0.0
        else:
            self.data.xfrc_applied[1, :] = 0.0

        # 4) Advance 500 Hz MuJoCo physics
        for _ in range(self.n_substeps):
            mujoco.mj_step(self.model, self.data)

        # 5) Advance timers
        self.step_count += 1
        self.sim_time += self.dt_ctrl
        self.phase = (self.phase + 2.0 * math.pi * self.gait_freq * self.dt_ctrl) % (2.0 * math.pi)
        if self.gesture_timer > 0.0:
            self.gesture_timer = max(0.0, self.gesture_timer - self.dt_ctrl)

        # 6) Compute forward velocity in robot body frame + dense shaped reward
        pos = self.data.qpos[:3].copy()
        dpos = (pos - self._last_pos) / self.dt_ctrl
        self._last_pos = pos

        quat_new = self.data.sensor("imu_quat").data
        roll_n, pitch_n, yaw_n = quat_to_rpy(quat_new)
        gyro_n = self.data.sensor("imu_gyro").data

        cy, sy = math.cos(yaw_n), math.sin(yaw_n)
        vx_body = dpos[0] * cy + dpos[1] * sy
        vy_body = -dpos[0] * sy + dpos[1] * cy

        target_vx = 0.14 * self.speed_cmd
        vel_reward = 2.2 * math.exp(-((vx_body - target_vx) / 0.10) ** 2) + 1.5 * min(vx_body, 0.22)
        turn_reward = 0.35 * math.exp(-((float(gyro_n[2]) - 0.35 * self.turn_cmd) / 0.30) ** 2)
        upright_pen = 1.2 * (roll_n ** 2 + pitch_n ** 2)
        lateral_pen = 0.6 * (vy_body ** 2)
        smooth_pen = 0.08 * float(np.mean((action - self.prev_action) ** 2))
        residual_pen = 0.04 * float(np.mean(action ** 2))

        reward = float(0.4 + vel_reward + turn_reward - upright_pen - lateral_pen - smooth_pen - residual_pen)

        # Termination check (robot fell over)
        fell = bool(pos[2] < 0.115 or abs(roll_n) > 0.80 or abs(pitch_n) > 0.80)
        if fell:
            reward -= 8.0

        truncated = bool(self.step_count >= self.max_episode_steps)

        self.prev2_action = self.prev_action.copy()
        self.prev_action = action.copy()

        info = {
            "x": float(pos[0]),
            "y": float(pos[1]),
            "z": float(pos[2]),
            "vx": float(vx_body),
            "roll": float(roll_n),
            "pitch": float(pitch_n),
            "yaw": float(yaw_n),
            "head_touch": float(self.data.sensor("head_touch").data[0]),
            "fell": fell,
        }
        return self._get_obs(), reward, fell, truncated, info

    # ------------------------------------------------------------------
    # Virtual Camera Rendering (ESP32-S3-CAM & Third-Person Overview)
    # ------------------------------------------------------------------
    def render_esp32_cam(self, width: int = 64, height: int = 48) -> np.ndarray:
        """Render RGB image directly from the robot's head-mounted esp32_cam."""
        if (
            self._cam_renderer is None
            or self._cam_renderer.width != width
            or self._cam_renderer.height != height
        ):
            if self._cam_renderer is not None:
                self._cam_renderer.close()
            self._cam_renderer = mujoco.Renderer(self.model, height=height, width=width)
        self._cam_renderer.update_scene(self.data, camera="esp32_cam")
        return self._cam_renderer.render().copy()

    def render_overview(self, width: int = 640, height: int = 480) -> np.ndarray:
        """Render crisp third-person RGB view tracking the robot."""
        if (
            self._overview_renderer is None
            or self._overview_renderer.width != width
            or self._overview_renderer.height != height
        ):
            if self._overview_renderer is not None:
                self._overview_renderer.close()
            self._overview_renderer = mujoco.Renderer(self.model, height=height, width=width)
        self._overview_renderer.update_scene(self.data, camera="overview_cam")
        return self._overview_renderer.render().copy()

    def render(self) -> np.ndarray:
        return self.render_overview(640, 480)

    def close(self) -> None:
        if self._cam_renderer is not None:
            self._cam_renderer.close()
            self._cam_renderer = None
        if self._overview_renderer is not None:
            self._overview_renderer.close()
            self._overview_renderer = None
