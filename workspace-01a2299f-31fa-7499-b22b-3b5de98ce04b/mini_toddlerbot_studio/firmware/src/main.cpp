/*
 * Mini-ToddlerBot 10-DOF ESP32-S3-CAM Firmware
 * --------------------------------------------
 * Runs the EXACT exported local ML brains on the physical robot:
 *   1) 50 Hz CPG + Exported PPO Residual MLP (include/policy_weights.h)
 *   2) Online Social Contextual Bandit driven by TTP223 Head Touch (include/bandit_policy.h)
 *   3) Animated 0.96" I2C SSD1306 OLED Face + Active Piezo Chirps
 *
 * SAFETY LAYER (ALWAYS ACTIVE):
 *   - Hardware PCA9685 OE pin kill-switch (HIGH = all 10 MG90S servos limp immediately)
 *   - Auto-disables servos if |roll| > 42 deg or |pitch| > 42 deg
 *   - Strictly clamps every servo angle inside mechanical joint limits before PWM output
 *
 * Wiring (Dual-Buck Power Architecture):
 *   2S LiPo (7.4V) -> 5A Fuse + Main Switch
 *     Branch A: XL4015 Buck (set to 6.0V) + 2200uF Cap -> PCA9685 V+ ONLY (10x MG90S)
 *     Branch B: MP1584EN Buck (set to 5.0V)            -> ESP32-S3-CAM 5V + PCA9685 VCC
 *   Shared I2C Bus (3.3V): SDA = GPIO 1, SCL = GPIO 2  -> PCA9685 (0x40), MPU-6050 (0x68), OLED (0x3C)
 *   PCA9685 OE Kill Pin  : GPIO 42 (pulled HIGH via 10k resistor on PCB for power-up safety!)
 *   TTP223 Head Touch    : GPIO 41 (HIGH when patted)
 *   Active Piezo Buzzer  : GPIO 40 (via 2N2222 / S8050 transistor or 3.3V active module)
 */

#include <Arduino.h>
#include <Wire.h>
#include <math.h>
#include <Adafruit_PWMServoDriver.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_SSD1306.h>

#include "policy_weights.h"
#include "bandit_policy.h"

// ---------------------- Pinout ----------------------
static constexpr int I2C_SDA_PIN    = 1;
static constexpr int I2C_SCL_PIN    = 2;
static constexpr int PCA9685_OE_PIN = 42;
static constexpr int HEAD_TOUCH_PIN = 41;
static constexpr int BUZZER_PIN     = 40;

// ---------------------- Servo Calibration ----------------------
// Adjust SERVO_TRIM_RAD[i] after physical assembly so 0.0 rad = straight standing stance!
static constexpr int NUM_SERVOS = 10;
static constexpr float SERVO_DIR[NUM_SERVOS]  = {1, 1, 1, 1, 1, 1, 1, 1, 1, 1};
static constexpr float SERVO_TRIM[NUM_SERVOS] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
static constexpr float JOINT_MIN[NUM_SERVOS]  = {-0.45f, -0.85f, -0.65f, -0.45f, -0.85f, -0.65f, -1.57f, -1.57f, -1.20f, -0.60f};
static constexpr float JOINT_MAX[NUM_SERVOS]  = { 0.45f,  0.85f,  0.65f,  0.45f,  0.85f,  0.65f,  1.57f,  1.57f,  1.20f,  0.70f};

// MG90S pulse width bounds (~500us..2400us @ 50Hz, 4096-step PCA9685)
static constexpr float PWM_MIN_US = 550.0f;
static constexpr float PWM_MAX_US = 2400.0f;
static constexpr float FALL_LIMIT_RAD = 0.73f;  // ~42 deg safety cutoff

Adafruit_PWMServoDriver pwm(0x40);
Adafruit_MPU6050 mpu;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);

// ---------------------- Control State ----------------------
static float rollRad = 0.0f, pitchRad = 0.0f;
static float phaseRad = 0.0f, simTimeSec = 0.0f;
static float speedCmd = 0.0f, turnCmd = 0.0f;
static float prevAct[POLICY_ACT_DIM]  = {0};
static float prev2Act[POLICY_ACT_DIM] = {0};
static bool  servosEnabled = false;
static bool  safetyTripped = false;

static int   activeContext = 0;
static int   activeAction  = 0;
static float gestureTimer  = 0.0f;
static unsigned long lastLoopUs = 0;
static unsigned long lastPatMs  = 0;

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

void setServosPower(bool enable) {
    servosEnabled = enable;
    // PCA9685 OE is active-LOW: LOW = enabled, HIGH = all PWM outputs disabled!
    digitalWrite(PCA9685_OE_PIN, enable ? LOW : HIGH);
}

void chirp(int pulses, int msOn = 45) {
    for (int i = 0; i < pulses; ++i) {
        digitalWrite(BUZZER_PIN, HIGH);
        delay(msOn);
        digitalWrite(BUZZER_PIN, LOW);
        if (i + 1 < pulses) delay(40);
    }
}

void drawOledFace(const char* mood, const char* subtitle) {
    oled.clearDisplay();
    oled.drawRect(0, 0, 128, 64, SSD1306_WHITE);
    if (strcmp(mood, "HAPPY") == 0) {
        oled.drawCircle(40, 28, 10, SSD1306_WHITE);
        oled.fillRect(28, 28, 24, 12, SSD1306_BLACK);
        oled.drawCircle(88, 28, 10, SSD1306_WHITE);
        oled.fillRect(76, 28, 24, 12, SSD1306_BLACK);
    } else if (strcmp(mood, "SAFE") == 0) {
        oled.drawLine(32, 18, 48, 34, SSD1306_WHITE);
        oled.drawLine(48, 18, 32, 34, SSD1306_WHITE);
        oled.drawLine(80, 18, 96, 34, SSD1306_WHITE);
        oled.drawLine(96, 18, 80, 34, SSD1306_WHITE);
    } else {
        oled.fillRoundRect(30, 14, 20, 22, 4, SSD1306_WHITE);
        oled.fillRoundRect(78, 14, 20, 22, 4, SSD1306_WHITE);
    }
    oled.setTextSize(1);
    oled.setTextColor(SSD1306_WHITE);
    oled.setCursor(8, 50);
    oled.print(subtitle);
    oled.display();
}

void writeServoRad(int idx, float rad) {
    float safeRad = clampf(rad * SERVO_DIR[idx] + SERVO_TRIM[idx], JOINT_MIN[idx], JOINT_MAX[idx]);
    // Map [-pi/2, +pi/2] -> [PWM_MIN_US, PWM_MAX_US]
    float norm = clampf((safeRad + 1.5707963f) / 3.1415926f, 0.0f, 1.0f);
    float pulseUs = PWM_MIN_US + norm * (PWM_MAX_US - PWM_MIN_US);
    uint16_t ticks = static_cast<uint16_t>(pulseUs * 4096.0f / 20000.0f);
    pwm.setPWM(idx, 0, ticks);
}

void runPolicyMLP(const float obs[POLICY_OBS_DIM], float outAct[POLICY_ACT_DIM]) {
    float x[POLICY_OBS_DIM];
    float h0[POLICY_H0_DIM];
    float h1[POLICY_H1_DIM];

    for (int i = 0; i < POLICY_OBS_DIM; ++i) {
        x[i] = clampf((obs[i] - OBS_MEAN[i]) * OBS_INV_STD[i], -10.0f, 10.0f);
    }
    for (int j = 0; j < POLICY_H0_DIM; ++j) {
        float acc = B0[j];
        const int row = j * POLICY_OBS_DIM;
        for (int i = 0; i < POLICY_OBS_DIM; ++i) acc += W0[row + i] * x[i];
        h0[j] = tanhf(acc);
    }
    for (int j = 0; j < POLICY_H1_DIM; ++j) {
        float acc = B1[j];
        const int row = j * POLICY_H0_DIM;
        for (int i = 0; i < POLICY_H0_DIM; ++i) acc += W1[row + i] * h0[i];
        h1[j] = tanhf(acc);
    }
    for (int j = 0; j < POLICY_ACT_DIM; ++j) {
        float acc = B2[j];
        const int row = j * POLICY_H1_DIM;
        for (int i = 0; i < POLICY_H1_DIM; ++i) acc += W2[row + i] * h1[i];
        outAct[j] = clampf(acc, -1.0f, 1.0f);
    }
}

void setup() {
    pinMode(PCA9685_OE_PIN, OUTPUT);
    setServosPower(false);  // ALWAYS boot with servos safely disabled!
    pinMode(HEAD_TOUCH_PIN, INPUT);
    pinMode(BUZZER_PIN, OUTPUT);
    digitalWrite(BUZZER_PIN, LOW);

    Serial.begin(115200);
    Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN, 400000);

    oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    drawOledFace("CURIOUS", "BOOTING...");

    if (!mpu.begin()) {
        drawOledFace("SAFE", "NO MPU-6050!");
        while (true) delay(500);
    }
    mpu.setAccelerometerRange(MPU6050_RANGE_4_G);
    mpu.setGyroRange(MPU6050_RANGE_500_DEG);
    mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);

    pwm.begin();
    pwm.setOscillatorFrequency(27000000);
    pwm.setPWMFreq(50);

    // Move gently to neutral standing pose before enabling OE!
    for (int i = 0; i < NUM_SERVOS; ++i) writeServoRad(i, 0.0f);
    delay(250);
    setServosPower(true);
    chirp(2, 40);
    drawOledFace("HAPPY", "READY! PAT HEAD");
    lastLoopUs = micros();
}

void loop() {
    const unsigned long nowUs = micros();
    if (nowUs - lastLoopUs < 20000UL) return;  // Strict 50 Hz (20 ms) control loop
    const float dt = 0.02f;
    lastLoopUs = nowUs;

    sensors_event_t a, g, temp;
    mpu.getEvent(&a, &g, &temp);

    // Complementary IMU filter (matches MuJoCo roll/pitch!)
    float accRoll  = atan2f(a.acceleration.y, a.acceleration.z);
    float accPitch = atan2f(-a.acceleration.x, sqrtf(a.acceleration.y * a.acceleration.y + a.acceleration.z * a.acceleration.z));
    rollRad  = 0.96f * (rollRad  + g.gyro.x * dt) + 0.04f * accRoll;
    pitchRad = 0.96f * (pitchRad + g.gyro.y * dt) + 0.04f * accPitch;

    // HARD SAFETY CUTOFF: disable all servos if tilted past 42 degrees!
    if (fabsf(rollRad) > FALL_LIMIT_RAD || fabsf(pitchRad) > FALL_LIMIT_RAD) {
        if (!safetyTripped) {
            setServosPower(false);
            safetyTripped = true;
            drawOledFace("SAFE", "TILT CUTOFF!");
            chirp(3, 70);
        }
        return;
    }

    // Read TTP223 Head Touch Sensor -> Live online Contextual Bandit reward (+1.0)!
    if (digitalRead(HEAD_TOUCH_PIN) == HIGH && (millis() - lastPatMs > 1200UL)) {
        lastPatMs = millis();
        BANDIT_COUNTS[activeContext][activeAction] += 1;
        float lr = fmaxf(0.25f, 1.0f / BANDIT_COUNTS[activeContext][activeAction]);
        BANDIT_Q[activeContext][activeAction] += lr * (1.0f - BANDIT_Q[activeContext][activeAction]);
        gestureTimer = 1.4f;
        speedCmd = (speedCmd < 0.5f) ? 1.0f : 0.0f;  // Pat toggles walk/stand safely!
        chirp(2, 35);
        drawOledFace("HAPPY", speedCmd > 0.5f ? "WALKING + RL" : "HAPPY PAT!");
    }

    // Build 28-dim observation vector matching MuJoCo sim/env.py EXACTLY
    float obs[POLICY_OBS_DIM];
    obs[0]  = rollRad;
    obs[1]  = pitchRad;
    obs[2]  = g.gyro.x * 0.2f;
    obs[3]  = g.gyro.y * 0.2f;
    obs[4]  = g.gyro.z * 0.2f;
    obs[5]  = sinf(pitchRad);
    obs[6]  = -sinf(rollRad) * cosf(pitchRad);
    obs[7]  = -cosf(rollRad) * cosf(pitchRad);
    obs[8]  = speedCmd;
    obs[9]  = turnCmd;
    obs[10] = sinf(phaseRad);
    obs[11] = cosf(phaseRad);
    for (int i = 0; i < 8; ++i) obs[12 + i] = prevAct[i];
    for (int i = 0; i < 8; ++i) obs[20 + i] = prev2Act[i];

    float rlAct[POLICY_ACT_DIM];
    runPolicyMLP(obs, rlAct);

    // 2.05 Hz CPG baseline + IMU balance + RL residual leash
    float ramp = fminf(1.0f, simTimeSec / 0.8f) * speedCmd;
    float rStab = -0.16f * rollRad - 0.020f * g.gyro.x;
    float pStab = -0.22f * pitchRad - 0.025f * g.gyro.y;
    float rCmd  = -ramp * 0.19f * sinf(phaseRad) + ramp * 0.045f * turnCmd;
    float lHp   =  ramp * 0.22f * (1.0f - 0.12f * turnCmd) * cosf(phaseRad);
    float rHp   = -ramp * 0.22f * (1.0f + 0.12f * turnCmd) * cosf(phaseRad);

    float targets[NUM_SERVOS] = {
        rCmd + rStab, lHp, -lHp + pStab,
        rCmd + rStab, rHp, -rHp + pStab,
        -lHp, -rHp, 0.0f, 0.0f
    };

    if (gestureTimer > 0.0f) {
        targets[7] = -1.20f + 0.30f * sinf(14.0f * gestureTimer);  // Happy wave!
        gestureTimer = fmaxf(0.0f, gestureTimer - dt);
    }

    for (int i = 0; i < 8; ++i) {
        targets[i] += rlAct[i] * POLICY_RESIDUAL_SCALE;
        prev2Act[i] = prevAct[i];
        prevAct[i]  = rlAct[i];
    }

    for (int i = 0; i < NUM_SERVOS; ++i) {
        writeServoRad(i, targets[i]);
    }

    simTimeSec += dt;
    phaseRad = fmodf(phaseRad + 2.0f * 3.1415926f * 2.05f * dt, 2.0f * 3.1415926f);
}
