"""
Mini-ToddlerBot 10-DOF Biped Robot Controller (Webots R2025a)
=============================================================
Self-contained Python controller (standard library `math` + Webots `controller` only):
  1. Smooth 1.5 Hz Central Pattern Generator (CPG) walking gait with cosine S-curve startup
     and quadrature lateral-roll / sagittal-pitch coordination + counter-phase arm swing.
  2. Closed-loop IMU (mpu6050) + Gyro pitch/roll ankle-hip balance stabilization.
  3. Real-time ESP32-CAM (320x240) visual red-ball detection & 2-DOF pan/tilt head tracking,
     with gentle visual steering toward the ball, close-range stopping, and search sweep.
  4. Tactile Head TouchSensor ("head_touch") reaction.
"""

import math
from controller import Robot


# ==============================================================================
# UTILITY HELPERS
# ==============================================================================
def clamp(value, lo, hi):
    """Clamp a scalar value to the closed interval [lo, hi]."""
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def safe_float(value, default=0.0):
    """Return `default` if `value` is NaN or Inf (common on step 0 before sensor init)."""
    if math.isnan(value) or math.isinf(value):
        return default
    return value


# ==============================================================================
# ROBOT CONSTANTS & CONTROLLER TUNING PARAMETERS
# ==============================================================================
# Joint motor soft limits matching mini_toddlerbot.wbt
JOINT_LIMITS = {
    "l_hip_roll": (-0.45, 0.45),
    "l_hip_pitch": (-0.85, 0.85),
    "l_ankle_pitch": (-0.65, 0.65),
    "r_hip_roll": (-0.45, 0.45),
    "r_hip_pitch": (-0.85, 0.85),
    "r_ankle_pitch": (-0.65, 0.65),
    "l_shoulder_pitch": (-1.57, 1.57),
    "r_shoulder_pitch": (-1.57, 1.57),
    "head_pan": (-1.20, 1.20),
    "head_tilt": (-0.60, 0.70),
}

# 1.5 Hz Central Pattern Generator (CPG) walking gait parameters
GAIT_FREQ_HZ = 1.5
GAIT_OMEGA = 2.0 * math.pi * GAIT_FREQ_HZ
SETTLE_DURATION = 0.15       # Brief initial settling on floor before ramp (s)
RAMP_DURATION = 0.65         # Smooth S-curve startup ramp duration (s)

HIP_ROLL_AMP = 0.19          # Lateral weight-shift amplitude (~10.9 deg, ~10 mm foot lift)
HIP_PITCH_AMP = 0.16         # Forward/backward leg swing amplitude (~9.2 deg)
SWING_TOE_LIFT = 0.025       # Subtle swing-foot dorsiflexion for clean floor clearance (rad)
ARM_SWING_AMP = 0.28         # Natural counter-phase arm swing amplitude (~16 deg)

# IMU + Gyro ankle-hip stabilization gains (Webots R2025a ENU/FLU sign conventions)
KP_PITCH_ANKLE = 0.55        # Ankle plantarflexion restoring gain on pitch error
KD_PITCH_ANKLE = 0.055       # Ankle damping gain on pitch angular velocity (gyro Y)
KP_PITCH_HIP = 0.24          # Hip pitch trunk-upright restoring gain
KD_PITCH_HIP = 0.025         # Hip pitch damping gain on pitch angular velocity
MAX_ANKLE_PITCH_FB = 0.22    # Safety saturation on ankle pitch feedback (rad)
MAX_HIP_PITCH_FB = 0.15      # Safety saturation on hip pitch feedback (rad)

KP_ROLL_HIP = 0.45           # Hip roll restoring gain relative to expected CPG sway
KD_ROLL_HIP = 0.040          # Hip roll damping gain on roll angular velocity (gyro X)
ROLL_REF_COUPLING = 0.80     # Fraction of CPG hip roll reflected in torso IMU roll
MAX_HIP_ROLL_FB = 0.18       # Safety saturation on hip roll feedback (rad)

GYRO_LPF_ALPHA = 0.35        # Exponential low-pass smoothing for gyro rates
FALL_ANGLE_THRESHOLD = 0.65  # Pause CPG if torso tilts beyond ~37 deg

# ESP32-CAM visual red-ball tracker parameters
CAM_PERIOD_MS = 32           # ~31 Hz vision loop (fast & responsive in pure Python)
PIXEL_STRIDE = 4             # Subsample 320x240 -> 80x60 grid for <0.5 ms pure-Python parsing
MIN_RED_PIXELS = 12          # Minimum matched red samples for valid ball lock
STOP_RED_RATIO = 0.26        # Pause forward stride when ball fills >26% of view (~12 cm away)
RESUME_RED_RATIO = 0.20      # Hysteresis threshold to resume walking if ball moves away

PAN_TRACK_GAIN = 0.14        # Proportional head-pan visual servoing step per camera frame
TILT_TRACK_GAIN = 0.12       # Proportional head-tilt visual servoing step per camera frame
TRACK_DEADBAND = 0.025       # Normalized error deadband around image center
HEAD_SMOOTH_ALPHA = 0.28     # Low-pass smoothing for head motor commands
LOST_SEARCH_DELAY = 0.60     # Begin head scan sweep if ball unseen for >0.6 s
SEARCH_SWEEP_FREQ = 0.45     # Search scan frequency (Hz)


# ==============================================================================
# VISUAL RED-BALL DETECTOR (PURE PYTHON ON RAW WEBOTS BGRA BUFFER)
# ==============================================================================
def detect_red_ball(image_bytes, width, height):
    """
    Scan Webots BGRA raw image bytes with a subsampled grid to detect the bright red target ball.

    Returns:
        (found, norm_x, norm_y, coverage_ratio)
        - found: bool, True if a clear red cluster is detected.
        - norm_x: float in [-1, +1], horizontal centroid offset (+1 = right edge, -1 = left edge).
        - norm_y: float in [-1, +1], vertical centroid offset (+1 = bottom edge, -1 = top edge).
        - coverage_ratio: float in [0, 1], fraction of sampled pixels belonging to the red ball.
    """
    if not image_bytes:
        return False, 0.0, 0.0, 0.0

    sum_x = 0.0
    sum_y = 0.0
    sum_w = 0.0
    red_count = 0
    row_bytes = width * 4
    step_bytes = PIXEL_STRIDE * 4

    for y in range(0, height, PIXEL_STRIDE):
        row_offset = y * row_bytes
        idx = row_offset
        for x in range(0, width, PIXEL_STRIDE):
            b = image_bytes[idx]
            g = image_bytes[idx + 1]
            r = image_bytes[idx + 2]
            idx += step_bytes

            # Robust redness filter: high R and strong excess over both G and B
            if r > 130 and r > g + 60 and r > b + 60:
                weight = r - (g if g > b else b)
                sum_x += x * weight
                sum_y += y * weight
                sum_w += weight
                red_count += 1

    total_samples = (width // PIXEL_STRIDE) * (height // PIXEL_STRIDE)
    coverage = red_count / float(total_samples) if total_samples > 0 else 0.0

    if red_count < MIN_RED_PIXELS or sum_w <= 0.0:
        return False, 0.0, 0.0, coverage

    cx = sum_x / sum_w
    cy = sum_y / sum_w
    half_w = 0.5 * width
    half_h = 0.5 * height
    norm_x = (cx - half_w) / half_w
    norm_y = (cy - half_h) / half_h
    return True, norm_x, norm_y, coverage


# ==============================================================================
# MAIN CONTROLLER CLASS
# ==============================================================================
class MiniToddlerBotController:
    def __init__(self):
        self.robot = Robot()
        self.timestep = int(self.robot.getBasicTimeStep())
        self.dt = self.timestep / 1000.0
        self.cam_period = max(self.timestep, CAM_PERIOD_MS)

        # Acquire all 10 RotationalMotors and optional PositionSensors
        self.motors = {}
        self.sensors = {}
        for name in JOINT_LIMITS:
            motor = self.robot.getDevice(name)
            if motor is None:
                raise RuntimeError(f"Required motor '{name}' not found on robot.")
            motor.setPosition(0.0)
            self.motors[name] = motor

            pos_sensor = self.robot.getDevice(f"{name}_sensor")
            if pos_sensor is not None:
                pos_sensor.enable(self.timestep)
                self.sensors[name] = pos_sensor

        # Acquire and enable IMU (InertialUnit), Gyro, TouchSensor, and ESP32-CAM
        self.imu = self.robot.getDevice("mpu6050")
        if self.imu is not None:
            self.imu.enable(self.timestep)

        self.gyro = self.robot.getDevice("gyro")
        if self.gyro is not None:
            self.gyro.enable(self.timestep)

        self.head_touch = self.robot.getDevice("head_touch")
        if self.head_touch is not None:
            self.head_touch.enable(self.timestep)

        self.camera = self.robot.getDevice("esp32_cam")
        if self.camera is not None:
            self.camera.enable(self.cam_period)
            self.cam_w = self.camera.getWidth()
            self.cam_h = self.camera.getHeight()
        else:
            self.cam_w = 320
            self.cam_h = 240

        # Controller state variables
        self.sim_time = 0.0
        self.gait_phase = 0.0
        self.gait_scale = 0.0
        self.stride_scale = 1.0

        # Filtered gyro rates
        self.gx_filt = 0.0
        self.gy_filt = 0.0

        # Visual tracking state
        self.last_cam_time = -1.0
        self.ball_found = False
        self.ball_norm_x = 0.0
        self.ball_norm_y = 0.0
        self.ball_coverage = 0.0
        self.time_since_ball = 0.0
        self.near_target = False

        # Start head slightly pitched down toward horizon/ball so target is centered swiftly
        self.head_pan_target = 0.0
        self.head_tilt_target = 0.15
        self.head_pan_cmd = 0.0
        self.head_tilt_cmd = 0.0

        # Head touch reaction state
        self.prev_touched = False
        self.touch_react_timer = 0.0

        # Telemetry timer
        self.last_log_time = -1.0

    def set_joint(self, name, angle):
        """Clamp target angle to joint limits and command the corresponding motor."""
        lo, hi = JOINT_LIMITS[name]
        self.motors[name].setPosition(clamp(angle, lo, hi))

    def read_imu_and_gyro(self):
        """Read filtered attitude (roll, pitch, yaw) and angular velocity (gx, gy)."""
        roll, pitch, yaw = 0.0, 0.0, 0.0
        if self.imu is not None:
            rpy = self.imu.getRollPitchYaw()
            roll = safe_float(rpy[0])
            pitch = safe_float(rpy[1])
            yaw = safe_float(rpy[2])

        if self.gyro is not None:
            g = self.gyro.getValues()
            gx = safe_float(g[0])
            gy = safe_float(g[1])
            self.gx_filt = (1.0 - GYRO_LPF_ALPHA) * self.gx_filt + GYRO_LPF_ALPHA * gx
            self.gy_filt = (1.0 - GYRO_LPF_ALPHA) * self.gy_filt + GYRO_LPF_ALPHA * gy

        return roll, pitch, yaw, self.gx_filt, self.gy_filt

    def update_vision(self):
        """Process ESP32-CAM frame at CAM_PERIOD_MS and update 2-DOF head tracking targets."""
        if self.camera is None:
            return
        if (self.sim_time - self.last_cam_time) * 1000.0 < self.cam_period - 0.5:
            return
        self.last_cam_time = self.sim_time

        img = self.camera.getImage()
        found, err_x, err_y, coverage = detect_red_ball(img, self.cam_w, self.cam_h)
        self.ball_found = found
        self.ball_norm_x = err_x
        self.ball_norm_y = err_y
        self.ball_coverage = coverage

        if found:
            self.time_since_ball = 0.0

            # Visual servoing around image center with deadband:
            #   head_pan (+Z axis): +angle turns LEFT; ball right (err_x > 0) -> decrease pan
            #   head_tilt (+Y axis): +angle pitches DOWN; ball below (err_y > 0) -> increase tilt
            if abs(err_x) > TRACK_DEADBAND:
                self.head_pan_target -= PAN_TRACK_GAIN * err_x
            if abs(err_y) > TRACK_DEADBAND:
                self.head_tilt_target += TILT_TRACK_GAIN * err_y

            pan_lo, pan_hi = JOINT_LIMITS["head_pan"]
            tilt_lo, tilt_hi = JOINT_LIMITS["head_tilt"]
            self.head_pan_target = clamp(self.head_pan_target, pan_lo, pan_hi)
            self.head_tilt_target = clamp(self.head_tilt_target, tilt_lo, tilt_hi)

            # Hysteresis for close-range braking when walking up to the red ball
            if coverage >= STOP_RED_RATIO:
                self.near_target = True
            elif coverage <= RESUME_RED_RATIO:
                self.near_target = False
        else:
            self.time_since_ball += self.cam_period / 1000.0
            self.near_target = False

            # Smooth search scan when target ball is out of frame
            if self.time_since_ball > LOST_SEARCH_DELAY:
                scan_t = self.time_since_ball - LOST_SEARCH_DELAY
                self.head_pan_target = 0.70 * math.sin(2.0 * math.pi * SEARCH_SWEEP_FREQ * scan_t)
                self.head_tilt_target = 0.22

    def update_touch_sensor(self):
        """Check tactile head bumper and trigger a brief nod pause on touch."""
        if self.head_touch is None:
            return
        touched = self.head_touch.getValue() > 0.5
        if touched and not self.prev_touched:
            self.touch_react_timer = 1.2
            print(f"[{self.sim_time:5.2f}s] Head touch detected! Pausing with friendly nod.")
        self.prev_touched = touched

        if self.touch_react_timer > 0.0:
            self.touch_react_timer = max(0.0, self.touch_react_timer - self.dt)

    def step(self):
        """Execute one closed-loop control step."""
        # 1. Read sensors
        roll, pitch, yaw, gx, gy = self.read_imu_and_gyro()
        self.update_vision()
        self.update_touch_sensor()

        # 2. Compute smooth gait amplitude envelope (startup ramp + safety / touch / target stop)
        is_tilted_far = abs(roll) > FALL_ANGLE_THRESHOLD or abs(pitch) > FALL_ANGLE_THRESHOLD
        if self.sim_time < SETTLE_DURATION:
            desired_gait_scale = 0.0
        elif is_tilted_far or self.touch_react_timer > 0.0:
            desired_gait_scale = 0.0
        else:
            s = clamp((self.sim_time - SETTLE_DURATION) / RAMP_DURATION, 0.0, 1.0)
            desired_gait_scale = 0.5 * (1.0 - math.cos(math.pi * s))

        # Smoothly slew gait_scale and forward stride_scale to avoid torque impulses
        slew = clamp(self.dt * 3.0, 0.0, 1.0)
        self.gait_scale += slew * (desired_gait_scale - self.gait_scale)

        desired_stride = 0.0 if self.near_target else 1.0
        self.stride_scale += slew * (desired_stride - self.stride_scale)

        # 3. Advance 1.5 Hz Central Pattern Generator (CPG) oscillator
        self.gait_phase = (self.gait_phase + GAIT_OMEGA * self.dt) % (2.0 * math.pi)
        sin_p = math.sin(self.gait_phase)
        cos_p = math.cos(self.gait_phase)

        # Quadrature CPG coordination:
        #   - sin_p > 0: torso shifts LEFT onto left stance foot -> right leg lifts & swings forward
        #   - sin_p < 0: torso shifts RIGHT onto right stance foot -> left leg lifts & swings forward
        #   - Right-hand rule around +Y: negative hip_pitch swings leg FORWARD (+X)
        roll_cpg = self.gait_scale * HIP_ROLL_AMP * sin_p

        # Gentle visual steering bias when ball is tracked off-center
        turn_bias = 0.0
        if self.ball_found and not self.near_target and abs(self.head_pan_cmd) > 0.12:
            turn_bias = clamp(0.40 * self.head_pan_cmd, -0.30, 0.30)

        l_stride_amp = self.gait_scale * self.stride_scale * HIP_PITCH_AMP * (1.0 - turn_bias)
        r_stride_amp = self.gait_scale * self.stride_scale * HIP_PITCH_AMP * (1.0 + turn_bias)

        l_hip_pitch_cpg = -l_stride_amp * cos_p
        r_hip_pitch_cpg = +r_stride_amp * cos_p

        # Flat-foot kinematic compensation + gentle toe dorsiflexion during each leg's swing phase
        l_swing = max(0.0, -sin_p)
        r_swing = max(0.0, +sin_p)
        l_ankle_pitch_cpg = -l_hip_pitch_cpg - (self.gait_scale * SWING_TOE_LIFT * l_swing)
        r_ankle_pitch_cpg = -r_hip_pitch_cpg - (self.gait_scale * SWING_TOE_LIFT * r_swing)

        # Counter-phase arm swing to reduce yaw momentum
        arm_amp = self.gait_scale * self.stride_scale * ARM_SWING_AMP
        l_shoulder_cmd = +arm_amp * cos_p
        r_shoulder_cmd = -arm_amp * cos_p

        # 4. IMU + Gyro Ankle-Hip Balance Stabilization
        # Pitch strategy: +pitch (leaning forward) -> +ankle_pitch (toes push down) & +hip_pitch
        pitch_err = pitch
        ankle_pitch_fb = clamp(
            KP_PITCH_ANKLE * pitch_err + KD_PITCH_ANKLE * gy,
            -MAX_ANKLE_PITCH_FB,
            MAX_ANKLE_PITCH_FB,
        )
        hip_pitch_fb = clamp(
            KP_PITCH_HIP * pitch_err + KD_PITCH_HIP * gy,
            -MAX_HIP_PITCH_FB,
            MAX_HIP_PITCH_FB,
        )

        # Roll strategy: track expected CPG lateral torso sway (-ROLL_REF_COUPLING * roll_cpg)
        # +roll_err (leaning too far right) -> +hip_roll (pulls torso back left)
        roll_ref = -ROLL_REF_COUPLING * roll_cpg
        roll_err = roll - roll_ref
        hip_roll_fb = clamp(
            KP_ROLL_HIP * roll_err + KD_ROLL_HIP * gx,
            -MAX_HIP_ROLL_FB,
            MAX_HIP_ROLL_FB,
        )

        # Combine CPG feedforward + IMU balance feedback on leg joints
        l_hip_roll_cmd = roll_cpg + hip_roll_fb
        r_hip_roll_cmd = roll_cpg + hip_roll_fb

        l_hip_pitch_cmd = l_hip_pitch_cpg + hip_pitch_fb
        r_hip_pitch_cmd = r_hip_pitch_cpg + hip_pitch_fb

        l_ankle_pitch_cmd = l_ankle_pitch_cpg + ankle_pitch_fb
        r_ankle_pitch_cmd = r_ankle_pitch_cpg + ankle_pitch_fb

        # 5. Smooth 2-DOF Head Pan/Tilt Tracking (plus friendly nod on head_touch)
        tilt_goal = self.head_tilt_target
        if self.touch_react_timer > 0.0:
            tilt_goal += 0.18 * math.sin(2.0 * math.pi * 2.5 * self.touch_react_timer)

        self.head_pan_cmd += HEAD_SMOOTH_ALPHA * (self.head_pan_target - self.head_pan_cmd)
        self.head_tilt_cmd += HEAD_SMOOTH_ALPHA * (tilt_goal - self.head_tilt_cmd)

        # 6. Command all 10 DOF motors
        self.set_joint("l_hip_roll", l_hip_roll_cmd)
        self.set_joint("l_hip_pitch", l_hip_pitch_cmd)
        self.set_joint("l_ankle_pitch", l_ankle_pitch_cmd)

        self.set_joint("r_hip_roll", r_hip_roll_cmd)
        self.set_joint("r_hip_pitch", r_hip_pitch_cmd)
        self.set_joint("r_ankle_pitch", r_ankle_pitch_cmd)

        self.set_joint("l_shoulder_pitch", l_shoulder_cmd)
        self.set_joint("r_shoulder_pitch", r_shoulder_cmd)

        self.set_joint("head_pan", self.head_pan_cmd)
        self.set_joint("head_tilt", self.head_tilt_cmd)

        # 7. Periodic telemetry log (1 Hz)
        if self.sim_time - self.last_log_time >= 1.0:
            self.last_log_time = self.sim_time
            mode = (
                "TOUCH_NOD"
                if self.touch_react_timer > 0.0
                else ("TARGET_REACHED" if self.near_target else ("TILT_GUARD" if is_tilted_far else "WALK_1.5Hz"))
            )
            ball_str = (
                f"LOCK(ex={self.ball_norm_x:+.2f}, ey={self.ball_norm_y:+.2f}, cov={self.ball_coverage*100:4.1f}%)"
                if self.ball_found
                else "SEARCH"
            )
            print(
                f"[{self.sim_time:5.1f}s] {mode:14s} | "
                f"IMU r={math.degrees(roll):+5.1f}deg p={math.degrees(pitch):+5.1f}deg | "
                f"Head pan={math.degrees(self.head_pan_cmd):+5.1f}deg tilt={math.degrees(self.head_tilt_cmd):+5.1f}deg | "
                f"Ball: {ball_str}"
            )

        self.sim_time += self.dt

    def run(self):
        """Main Webots simulation loop."""
        print("Mini-ToddlerBot 10-DOF Controller started (1.5 Hz CPG + IMU Balance + ESP32-CAM Tracking).")
        while self.robot.step(self.timestep) != -1:
            self.step()


if __name__ == "__main__":
    controller = MiniToddlerBotController()
    controller.run()
