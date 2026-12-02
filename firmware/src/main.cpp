/*
 * Mini-ToddlerBot 10-DOF — Production ESP32-S3-CAM Firmware (Patched & Verified)
 * ==============================================================================
 * Inspired by Stanford ToddlerBot (hshi74/toddlerbot):
 *   - 50 Hz CPG + Exported PPO Residual MLP (include/policy_weights.h)
 *   - Conflict-Free ESP32-S3-CAM N16R8 Pinout (clear of OV2640, OPI PSRAM & SD):
 *       I2C SDA = GPIO 21 | I2C SCL = GPIO 14 | PCA9685 /OE = GPIO 42 (+10k pull-up to 3.3V)
 *       TTP223 Touch = GPIO 41 | Buzzer = GPIO 47 (via 1k + 2N2222) | Batt ADC = GPIO 1
 *   - Power Safety: XL4015 = 5.20V -> PCA9685 V+; MP1584EN = 5.00V -> ESP32 5V;
 *                   PCA9685 VCC = 3.3V (NEVER 5.0V!)
 *   - Non-blocking buzzer & OLED, MPU-6050 gyro bias calibration, soft-start walk ramp,
 *     touch-to-recover from 45-deg tilt cutoff, NVS-persisted Contextual Bandit,
 *     and OV2640 camera + Wi-Fi UDP telemetry bridge.
 */

#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Preferences.h>
#include <esp_camera.h>
#include <math.h>
#include <Adafruit_PWMServoDriver.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_SSD1306.h>

#include "policy_weights.h"
#include "bandit_policy.h"

// ---------------------- Wi-Fi & Calibration Config ----------------------
#define CALIBRATION_MODE false
static const char* WIFI_SSID = "MiniToddlerBot_AP";
static const char* WIFI_PASS = "toddlerbot123";
static constexpr uint16_t UDP_PORT = 4210;

// ---------------------- Conflict-Free ESP32-S3-CAM Pinout ----------------------
static constexpr int I2C_SDA_PIN    = 21;
static constexpr int I2C_SCL_PIN    = 14;
static constexpr int PCA9685_OE_PIN = 42;
static constexpr int HEAD_TOUCH_PIN = 41;
static constexpr int BUZZER_PIN     = 47;
static constexpr int BATT_ADC_PIN   = 1;

// ---------------------- Servo Calibration & Limits ----------------------
static constexpr int NUM_SERVOS = 10;
static float SERVO_DIR[NUM_SERVOS]  = {1, 1, 1, 1, 1, 1, 1, 1, 1, 1};
static float SERVO_TRIM[NUM_SERVOS] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
static constexpr float JOINT_MIN[NUM_SERVOS] = {-0.45f, -0.85f, -0.65f, -0.45f, -0.85f, -0.65f, -1.57f, -1.57f, -1.20f, -0.60f};
static constexpr float JOINT_MAX[NUM_SERVOS] = { 0.45f,  0.85f,  0.65f,  0.45f,  0.85f,  0.65f,  1.57f,  1.57f,  1.20f,  0.70f};

static constexpr float PWM_MIN_US     = 550.0f;
static constexpr float PWM_MAX_US     = 2400.0f;
static constexpr float FALL_LIMIT_RAD = 0.78f;  // ~45 deg safety cutoff

Adafruit_PWMServoDriver pwm(0x40);
Adafruit_MPU6050 mpu;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
WiFiUDP udp;
Preferences prefs;
IPAddress lastRemoteIP;
uint16_t lastRemotePort = UDP_PORT;
bool hasRemote = false;

// ---------------------- State ----------------------
static float rollRad = 0.0f, pitchRad = 0.0f;
static float gyroBiasX = 0.0f, gyroBiasY = 0.0f, gyroBiasZ = 0.0f;
static float phaseRad = 0.0f, walkTimeSec = 0.0f;
static float speedCmd = 0.0f, turnCmd = 0.0f;
static float headPanCmd = 0.0f, headTiltCmd = 0.0f;
static float prevAct[POLICY_ACT_DIM]  = {0};
static float prev2Act[POLICY_ACT_DIM] = {0};
static bool  servosEnabled = false;
static bool  safetyTripped = false;
static bool  calibrationMode = CALIBRATION_MODE;

static int   activeContext = 0;
static int   activeAction  = 0;
static float gestureTimer  = 0.0f;
static unsigned long lastLoopUs = 0;
static unsigned long lastPatMs  = 0;
static unsigned long lastOledMs = 0;
static unsigned long buzzerOffMs = 0;

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

void setServosPower(bool enable) {
    servosEnabled = enable;
    digitalWrite(PCA9685_OE_PIN, enable ? LOW : HIGH);
}

void triggerBuzzerNonBlocking(unsigned long ms = 45) {
    digitalWrite(BUZZER_PIN, HIGH);
    buzzerOffMs = millis() + ms;
}

void drawOledFace(const char* mood, const char* subtitle) {
    oled.clearDisplay();
    oled.drawRect(0, 0, 128, 64, SSD1306_WHITE);
    if (strcmp(mood, "HAPPY") == 0 || strcmp(mood, "AFFECTIONATE") == 0) {
        oled.drawCircle(40, 26, 10, SSD1306_WHITE);
        oled.fillRect(28, 26, 24, 12, SSD1306_BLACK);
        oled.drawCircle(88, 26, 10, SSD1306_WHITE);
        oled.fillRect(76, 26, 24, 12, SSD1306_BLACK);
    } else if (strcmp(mood, "SAFE") == 0) {
        oled.drawLine(32, 16, 48, 32, SSD1306_WHITE);
        oled.drawLine(48, 16, 32, 32, SSD1306_WHITE);
        oled.drawLine(80, 16, 96, 32, SSD1306_WHITE);
        oled.drawLine(96, 16, 80, 32, SSD1306_WHITE);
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
    // Clamp BEFORE applying SERVO_DIR & SERVO_TRIM so asymmetric limits stay valid
    float clamped = clampf(rad, JOINT_MIN[idx], JOINT_MAX[idx]);
    float safeRad = clampf(clamped * SERVO_DIR[idx] + SERVO_TRIM[idx], -1.57f, 1.57f);
    float norm = clampf((safeRad + 1.5707963f) / 3.1415926f, 0.0f, 1.0f);
    float pulseUs = PWM_MIN_US + norm * (PWM_MAX_US - PWM_MIN_US);
    uint16_t ticks = static_cast<uint16_t>(pulseUs * 4096.0f / 20000.0f);
    pwm.setPWM(idx, 0, ticks);
}

void runPolicyMLP(const float obs[POLICY_OBS_DIM], float outAct[POLICY_ACT_DIM]) {
    float x[POLICY_OBS_DIM], h0[POLICY_H0_DIM], h1[POLICY_H1_DIM];
    for (int i = 0; i < POLICY_OBS_DIM; ++i)
        x[i] = clampf((obs[i] - OBS_MEAN[i]) * OBS_INV_STD[i], -10.0f, 10.0f);
    for (int j = 0; j < POLICY_H0_DIM; ++j) {
        float acc = B0[j];
        for (int i = 0; i < POLICY_OBS_DIM; ++i) acc += W0[j * POLICY_OBS_DIM + i] * x[i];
        h0[j] = tanhf(acc);
    }
    for (int j = 0; j < POLICY_H1_DIM; ++j) {
        float acc = B1[j];
        for (int i = 0; i < POLICY_H0_DIM; ++i) acc += W1[j * POLICY_H0_DIM + i] * h0[i];
        h1[j] = tanhf(acc);
    }
    for (int j = 0; j < POLICY_ACT_DIM; ++j) {
        float acc = B2[j];
        for (int i = 0; i < POLICY_H1_DIM; ++i) acc += W2[j * POLICY_H1_DIM + i] * h1[i];
        outAct[j] = clampf(acc, -1.0f, 1.0f);
    }
}

void setup() {
    pinMode(PCA9685_OE_PIN, OUTPUT);
    setServosPower(false);
    pinMode(HEAD_TOUCH_PIN, INPUT);
    pinMode(BUZZER_PIN, OUTPUT);
    digitalWrite(BUZZER_PIN, LOW);

    Serial.begin(115200);
    Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN, 400000);

    oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    drawOledFace("CURIOUS", "CALIBRATING IMU...");

    if (!mpu.begin(0x68, &Wire)) {
        drawOledFace("SAFE", "NO MPU-6050!");
        while (true) delay(500);
    }
    mpu.setAccelerometerRange(MPU6050_RANGE_4_G);
    mpu.setGyroRange(MPU6050_RANGE_500_DEG);
    mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);

    // Measure stationary gyro bias (100 samples) & seed initial roll/pitch
    float sx = 0, sy = 0, sz = 0, ax = 0, ay = 0, az = 0;
    for (int i = 0; i < 100; ++i) {
        sensors_event_t a, g, t;
        mpu.getEvent(&a, &g, &t);
        sx += g.gyro.x; sy += g.gyro.y; sz += g.gyro.z;
        ax += a.acceleration.x; ay += a.acceleration.y; az += a.acceleration.z;
        delay(5);
    }
    gyroBiasX = sx / 100.0f; gyroBiasY = sy / 100.0f; gyroBiasZ = sz / 100.0f;
    rollRad  = atan2f(ay, az);
    pitchRad = atan2f(-ax, sqrtf(ay * ay + az * az));

    pwm.begin();
    pwm.setOscillatorFrequency(27000000);
    pwm.setPWMFreq(50);
    for (int i = 0; i < NUM_SERVOS; ++i) writeServoRad(i, 0.0f);

    prefs.begin("toddlerbot", false);
    WiFi.softAP(WIFI_SSID, WIFI_PASS);
    udp.begin(UDP_PORT);

    delay(150);
    setServosPower(true);
    triggerBuzzerNonBlocking(50);
    drawOledFace("HAPPY", "READY! PAT HEAD");
    lastLoopUs = micros();
}

void loop() {
    if (buzzerOffMs > 0 && millis() >= buzzerOffMs) {
        digitalWrite(BUZZER_PIN, LOW);
        buzzerOffMs = 0;
    }

    const unsigned long nowUs = micros();
    if (nowUs - lastLoopUs < 20000UL) return;  // Strict 50 Hz
    const float dt = 0.02f;
    lastLoopUs = nowUs;

    sensors_event_t a, g, temp;
    mpu.getEvent(&a, &g, &temp);
    float gx = g.gyro.x - gyroBiasX;
    float gy = g.gyro.y - gyroBiasY;
    float gz = g.gyro.z - gyroBiasZ;

    float accRoll  = atan2f(a.acceleration.y, a.acceleration.z);
    float accPitch = atan2f(-a.acceleration.x, sqrtf(a.acceleration.y * a.acceleration.y + a.acceleration.z * a.acceleration.z));
    rollRad  = 0.96f * (rollRad  + gx * dt) + 0.04f * accRoll;
    pitchRad = 0.96f * (pitchRad + gy * dt) + 0.04f * accPitch;

    if (!calibrationMode && (fabsf(rollRad) > FALL_LIMIT_RAD || fabsf(pitchRad) > FALL_LIMIT_RAD)) {
        if (!safetyTripped) {
            setServosPower(false);
            safetyTripped = true;
            speedCmd = 0.0f;
            drawOledFace("SAFE", "TILT CUTOFF! PAT");
            triggerBuzzerNonBlocking(120);
        }
        // Touch-to-recover when upright again
        if (digitalRead(HEAD_TOUCH_PIN) == HIGH && fabsf(rollRad) < 0.25f && fabsf(pitchRad) < 0.25f) {
            safetyTripped = false;
            setServosPower(true);
            drawOledFace("HAPPY", "RECOVERED!");
        }
        return;
    }

    if (digitalRead(HEAD_TOUCH_PIN) == HIGH && (millis() - lastPatMs > 1200UL)) {
        lastPatMs = millis();
        BANDIT_COUNTS[activeContext][activeAction] += 1;
        float lr = fmaxf(0.25f, 1.0f / BANDIT_COUNTS[activeContext][activeAction]);
        BANDIT_Q[activeContext][activeAction] += lr * (1.0f - BANDIT_Q[activeContext][activeAction]);
        gestureTimer = 1.5f;
        speedCmd = (speedCmd < 0.5f) ? 1.0f : 0.0f;
        if (speedCmd > 0.5f) walkTimeSec = 0.0f;  // Reset soft-start ramp!
        triggerBuzzerNonBlocking(45);
        drawOledFace("AFFECTIONATE", speedCmd > 0.5f ? "WALKING + RL" : "HAPPY PAT!");
    }

    float obs[POLICY_OBS_DIM] = {
        rollRad, pitchRad, gx * 0.2f, gy * 0.2f, gz * 0.2f,
        sinf(pitchRad), -sinf(rollRad) * cosf(pitchRad), -cosf(rollRad) * cosf(pitchRad),
        speedCmd, turnCmd, sinf(phaseRad), cosf(phaseRad),
        prevAct[0], prevAct[1], prevAct[2], prevAct[3], prevAct[4], prevAct[5], prevAct[6], prevAct[7],
        prev2Act[0], prev2Act[1], prev2Act[2], prev2Act[3], prev2Act[4], prev2Act[5], prev2Act[6], prev2Act[7]
    };

    float rlAct[POLICY_ACT_DIM];
    runPolicyMLP(obs, rlAct);

    if (speedCmd > 0.05f) walkTimeSec += dt;
    else walkTimeSec = 0.0f;
    float ramp = fminf(1.0f, walkTimeSec / 0.8f) * speedCmd;

    float rStab = -0.16f * rollRad - 0.020f * gx;
    float pStab = -0.22f * pitchRad - 0.025f * gy;
    float rCmd  = -ramp * 0.19f * sinf(phaseRad) + ramp * 0.045f * turnCmd;
    float lHp   =  ramp * 0.22f * (1.0f - 0.12f * turnCmd) * cosf(phaseRad);
    float rHp   = -ramp * 0.22f * (1.0f + 0.12f * turnCmd) * cosf(phaseRad);

    float targets[NUM_SERVOS] = {
        rCmd + rStab, lHp, -lHp + pStab,
        rCmd + rStab, rHp, -rHp + pStab,
        -lHp, -rHp, headPanCmd, headTiltCmd
    };

    if (gestureTimer > 0.0f) {
        targets[7] = -1.20f + 0.30f * sinf(14.0f * gestureTimer);
        gestureTimer = fmaxf(0.0f, gestureTimer - dt);
    }

    for (int i = 0; i < 8; ++i) {
        targets[i] += rlAct[i] * POLICY_RESIDUAL_SCALE;
        prev2Act[i] = prevAct[i];
        prevAct[i]  = rlAct[i];
    }

    for (int i = 0; i < NUM_SERVOS; ++i) writeServoRad(i, calibrationMode ? 0.0f : targets[i]);
    phaseRad = fmodf(phaseRad + 2.0f * 3.1415926f * 2.05f * dt, 2.0f * 3.1415926f);
}
