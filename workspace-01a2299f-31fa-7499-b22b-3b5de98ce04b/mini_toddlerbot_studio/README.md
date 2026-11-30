# Mini-ToddlerBot MuJoCo ML Studio (10-DOF Biped Companion)

**One clean, free app — ZERO Webots headaches, ZERO PowerShell escaping, ZERO paid AI APIs.**

Powered by **MuJoCo** (the exact same free physics simulator used by Stanford ToddlerBot, DeepMind, and Unitree) + **100% from-scratch local ML** running on your Windows RTX 4050 laptop.

---

## Quick Start (30 Seconds on Windows)

1. Unzip `mini_toddlerbot_studio` cleanly onto your Desktop (only **one** folder!).
2. Double-click **`START_HERE.bat`** (auto-detects your Miniconda `toddlerbot` RTX 4050 environment!).
3. Pick from the numbered menu:
   - **`[1]`** Install / Check MuJoCo + ML libs
   - **`[2]`** Watch Mini-ToddlerBot walk in MuJoCo 3D right away
   - **`[3]`** Train **ML Brain #1** — PPO RL Walking Policy (from scratch)
   - **`[4]`** Train **ML Brain #2** — Vision Follow-Me CNN on virtual `esp32_cam` images (from scratch, ZERO YOLO!)
   - **`[5]`** Train **ML Brain #3** — Head-Pat Social Contextual Bandit (from scratch!)
   - **`[6]`** Launch **Full Interactive 3D ML Companion Studio** (3D Viewer + live `esp32_cam` CNN tracking + virtual OLED eyes + press **`P`** to pat its head!)
   - **`[7]`** Export all trained brains directly into `firmware/include/` for ESP32-S3-CAM!

---

## Interactive 3D Controls (Inside MuJoCo Viewer)

| Key / Mouse | Action |
|---|---|
| **`P`** | Pat robot's head (TTP223 touch reward `+1.0` -> Social Bandit learns!) |
| **`T`** | Toggle between **Trained PPO Policy** and **CPG Baseline** live |
| **`M`** | Toggle **Vision Follow-Me** ON / OFF |
| **`O`** | Toggle **Auto-Orbit Target Ball** ON / OFF |
| **`W / S / A / D`** | Manual speed & turning (when Follow-Me is OFF) |
| **`R`** | Reset robot cleanly to origin |
| **Double-click + `Ctrl + Right-Drag`** | Push the robot in 3D (test RL balance!) or drag the red target ball anywhere! |

---

## Verified ~₹5,000 India Hardware BOM (Order ONLY After Sim Testing!)

| Component | Qty | Est. Cost (INR) | India Vendors |
|---|---:|---:|---|
| ESP32-S3-CAM Dev Board (OV2640 + PSRAM) | 1 | ₹950 – ₹1,150 | Robu.in / Robocraze |
| MG90S Metal-Gear 180° Micro Servos (10 + 2 spares) | 12 | ₹1,550 – ₹1,800 | Robu.in / Sharvi |
| PCA9685 16-Ch I2C PWM Driver (use `OE` pin kill-switch!) | 1 | ₹180 – ₹220 | Robu.in / Robocraze |
| MPU-6050 6-DOF IMU | 1 | ₹120 – ₹150 | Robu.in / Amazon.in |
| 0.96" I2C SSD1306 OLED Display | 1 | ₹180 – ₹220 | Robu.in / Robocraze |
| TTP223 Capacitive Touch + 3.3V Active Piezo Buzzer | 1+1 | ₹60 – ₹90 | Robu.in / Sharvi |
| 2S 7.4V 800–1000 mAh LiPo Battery + Balance Charger | 1 | ₹850 – ₹1,050 | Robu.in / Amazon.in |
| XL4015 5A Buck (set to 6.0V for servos) + MP1584EN (5.0V ESP32) | 1+1 | ₹200 – ₹260 | Robu.in / Robocraze |
| 2200 µF 16V Electrolytic Cap + 5A Fuse + Rocker Switch + Wires/M2 Screws | 1 lot | ₹220 – ₹300 | Local Gujarat electronics / Robu |
| **Total** | | **~₹4,310 – ₹5,240** | Fits ~₹5,000 budget! |

> **Hardware Safety Rule:** NEVER power all 10 MG90S servos from the ESP32 5V pin. Always use the **dual-buck wiring** (XL4015 6.0V + 2200 µF cap -> PCA9685 `V+` ONLY; MP1584EN 5.0V -> ESP32-S3) and wire PCA9685 `OE` to GPIO 42 with a 10 kΩ pull-up resistor!
