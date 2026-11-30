/*
 * Mini-ToddlerBot 10-DOF Physical Robot Firmware (ESP32-S3-CAM)
 * =============================================================
 * Architecture inspired by Stanford ToddlerBot (hshi74/toddlerbot):
 *   1. Real-Time 50 Hz Control Loop (CPG + Exported PPO Residual MLP)
 *   2. Onboard MPU-6050 Complementary Filter + Ankle/Hip Balance Stabilization
 *   3. Wi-Fi UDP Telemetry & High-Level Command Bridge (matches studio/wifi_bridge.py)
 *   4. Interactive USB-C Serial Servo Calibration Mode (type 'c' to zero each joint)
 *   5. Online Social Contextual Bandit driven by TTP223 Head Touch (GPIO 41)
 *   6. Expressive 0.96" SSD1306 OLED Face + Active Piezo Buzzer Chirps (GPIO 40)
 *   7. Hardware Safety Layer:
 *        - PCA9685 OE pin kill-switch (GPIO 42, active-LOW; 10k pull-up on PCB)
 *        - Auto-cutoff if |roll| > 42 deg or |pitch| > 42 deg
 *        - Joint angle clamping before PWM output
 */

#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <math.h>
#include <Adafruit_PWMServoDriver.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_SSD1306.h>

#include "policy_weights.h"
#include "bandit_policy.h"

// ---------------------- Wi-Fi Config (Edit for your router or use AP mode) ----------------------
static const char* WIFI_SSID     = "MiniToddlerBot_AP";
static const char* WIFI_PASS     = "toddlerbot123";
static constexpr uint16_t UDP_PORT = 4210;
static constexpr bool USE_SOFT_AP  = true;  // true = robot creates its own Wi-Fi!

// ---------------------- Hardware Pinout (ESP32-S3-CAM) ----------------------
static constexpr int I2C_SDA_PIN    = 1;
static constexpr int I2C_SCL_PIN    = 2;
static constexpr int PCA9685_OE_PIN = 42;
static constexpr int HEAD_TOUCH_PIN = 41;
static constexpr int BUZZER_PIN     = 40;

// ---------------------- Servo Calibration (ToddlerBot-style Joint Mapping) ----------------------
static constexpr int NUM_SERVOS = 10;
static const char* JOINT_NAMES[NUM_SERVOS] = {
    "l_hip_roll", "l_hip_pitch", "l_ankle_pitch",
    "r_hip_roll", "r_hip_pitch", "r_ankle_pitch",
    "l_shoulder_pitch", "r_shoulder_pitch",
    "head_pan", "head_tilt"
};
static float SERVO_DIR[NUM_SERVOS]  = {1, 1, 1, 1, 1, 1, 1, 1, 1, 1};
static float SERVO_TRIM[NUM_SERVOS] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
static constexpr float JOINT_MIN[NUM_SERVOS] = {-0.45f, -0.85f, -0.65f, -0.45f, -0.85f, -0.65f, -1.57f, -1.57f, -1.20f, -0.60f};
static constexpr float JOINT_MAX[NUM_SERVOS] = { 0.45f,  0.85f,  0.65f,  0.45f,  0.85f,  0.65f,  1.57f,  1.57f,  1.20f,  0.70f};

static constexpr float PWM_MIN_US     = 550.0f;
static constexpr float PWM_MAX_US     = 2400.0f;
static constexpr float FALL_LIMIT_RAD = 0.73f;  // ~42 deg safety cutoff

Adafruit_PWMServoDriver pwm(0x40);
Adafruit_MPU6050 mpu;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
WiFiUDP udp;
IPAddress lastRemoteIP;
uint16_t lastRemotePort = UDP_PORT;
bool hasRemote = false;

// ---------------------- Control & Emotion State ----------------------
static float rollRad = 0.0f, pitchRad = 0.0f;
static float phaseRad = 0.0f, simTimeSec = 0.0f;
static float speedCmd = 0.0f, turnCmd = 0.0f;
static float headPanCmd = 0.0f, headTiltCmd = 0.0f;
static float prevAct[POLICY_ACT_DIM]  = {0};
static float prev2Act[POLICY_ACT_DIM] = {0};
static bool  servosEnabled = false;
static bool  safetyTripped = false;
static bool  calibrationMode = false;
static int   calibJointIdx = 0;

static int   activeContext = 0;
static int   activeAction  = 0;
static float gestureTimer  = 0.0f;
static unsigned long lastLoopUs = 0;
static unsigned long lastPatMs  = 0;
static unsigned long lastUdpRxMs = 0;

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

void setServosPower(bool enable) {
    servosEnabled = enable;
    digitalWrite(PCA9685_OE_PIN, enable ? LOW : HIGH);
}

void chirp(int pulses, int msOn = 40) {
    for (int i = 0; i < pulses; ++i) {
        digitalWrite(BUZZER_PIN, HIGH);
        delay(msOn);
        digitalWrite(BUZZER_PIN, LOW);
        if (i + 1 < pulses) delay(35);
    }
}

void drawOledFace(const char* mood, const char* subtitle) {
    oled.clearDisplay();
    oled.drawRect(0, 0, 128, 64, SSD1306_WHITE);
    if (strcmp(mood, "HAPPY") == 0 || strcmp(mood, "AFFECTIONATE") == 0) {
        oled.drawCircle(40, 28, 10, SSD1306_WHITE);
        oled.fillRect(28, 28, 24, 12, SSD1306_BLACK);
        oled.drawCircle(88, 28, 10, SSD1306_WHITE);
        oled.fillRect(76, 28, 24, 12, SSD1306_BLACK);
    } else if (strcmp(mood, "SAFE") == 0 || strcmp(mood, "STARTLED") == 0) {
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

void handleSerialCalibration() {
    if (!Serial.available()) return;
    char ch = Serial.read();
    if (ch == 'c' || ch == 'C') {
        calibrationMode = !calibrationMode;
        Serial.printf("\n[CALIB] %s\n", calibrationMode ? "ENABLED (n=next, +/-=trim, r=reset, c=exit)" : "EXITED");
        if (calibrationMode) {
            for (int i = 0; i < NUM_SERVOS; ++i) writeServoRad(i, 0.0f);
            Serial.printf("Selected joint [%d] %s | trim=%.3f rad\n", calibJointIdx, JOINT_NAMES[calibJointIdx], SERVO_TRIM[calibJointIdx]);
        }
    } else if (calibrationMode) {
        if (ch == 'n') {
            calibJointIdx = (calibJointIdx + 1) % NUM_SERVOS;
        } else if (ch == '+') {
            SERVO_TRIM[calibJointIdx] += 0.02f;
        } else if (ch == '-') {
            SERVO_TRIM[calibJointIdx] -= 0.02f;
        } else if (ch == 'r') {
            safetyTripped = false;
            setServosPower(true);
        }
        writeServoRad(calibJointIdx, 0.0f);
        Serial.printf("Joint [%d] %s | trim=%.3f rad\n", calibJointIdx, JOINT_NAMES[calibJointIdx], SERVO_TRIM[calibJointIdx]);
    }
}

void pollUdpCommands() {
    int pktSize = udp.parsePacket();
    if (pktSize <= 0) return;
    char buf[256];
    int n = udp.read(buf, sizeof(buf) - 1);
    if (n <= 0) return;
    buf[n] = '\0';
    lastRemoteIP = udp.remoteIP();
    lastRemotePort = udp.remotePort();
    hasRemote = true;
    lastUdpRxMs = millis();

    // Lightweight JSON field parser (zero external ArduinoJson dependency!)
    float v = 0.0f;
    if (const char* p = strstr(buf, "\"speed\":")) { if (sscanf(p + 8, "%f", &v) == 1) speedCmd = clampf(v, 0.0f, 1.2f); }
    if (const char* p = strstr(buf, "\"turn\":"))  { if (sscanf(p + 7, "%f", &v) == 1) turnCmd  = clampf(v, -1.0f, 1.0f); }
    if (const char* p = strstr(buf, "\"pan\":"))   { if (sscanf(p + 6, "%f", &v) == 1) headPanCmd  = clampf(v, -1.15f, 1.15f); }
    if (const char* p = strstr(buf, "\"tilt\":"))  { if (sscanf(p + 7, "%f", &v) == 1) headTiltCmd = clampf(v, -0.55f, 0.65f); }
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

    if (USE_SOFT_AP) {
        WiFi.softAP(WIFI_SSID, WIFI_PASS);
        Serial.printf("WiFi AP '%s' IP: %s\n", WIFI_SSID, WiFi.softAPIP().toString().c_str());
    } else {
        WiFi.begin(WIFI_SSID, WIFI_PASS);
    }
    udp.begin(UDP_PORT);

    for (int i = 0; i < NUM_SERVOS; ++i) writeServoRad(i, 0.0f);
    delay(250);
    setServosPower(true);
    chirp(2, 40);
    drawOledFace("HAPPY", "READY! PAT HEAD");
    Serial.println("Type 'c' in Serial Monitor to enter Servo Calibration Mode.");
    lastLoopUs = micros();
}

void loop() {
    handleSerialCalibration();
    pollUdpCommands();

    const unsigned long nowUs = micros();
    if (nowUs - lastLoopUs < 20000UL) return;  // Strict 50 Hz (20 ms) loop
    const float dt = 0.02f;
    lastLoopUs = nowUs;

    sensors_event_t a, g, temp;
    mpu.getEvent(&a, &g, &temp);

    float accRoll  = atan2f(a.acceleration.y, a.acceleration.z);
    float accPitch = atan2f(-a.acceleration.x, sqrtf(a.acceleration.y * a.acceleration.y + a.acceleration.z * a.acceleration.z));
    rollRad  = 0.96f * (rollRad  + g.gyro.x * dt) + 0.04f * accRoll;
    pitchRad = 0.96f * (pitchRad + g.gyro.y * dt) + 0.04f * accPitch;

    if (fabsf(rollRad) > FALL_LIMIT_RAD || fabsf(pitchRad) > FALL_LIMIT_RAD) {
        if (!safetyTripped) {
            setServosPower(false);
            safetyTripped = true;
            drawOledFace("SAFE", "TILT CUTOFF!");
            chirp(3, 70);
        }
        return;
    }

    if (calibrationMode) return;

    int patNow = 0;
    if (digitalRead(HEAD_TOUCH_PIN) == HIGH && (millis() - lastPatMs > 1200UL)) {
        lastPatMs = millis();
        patNow = 1;
        BANDIT_COUNTS[activeContext][activeAction] += 1;
        float lr = fmaxf(0.25f, 1.0f / BANDIT_COUNTS[activeContext][activeAction]);
        BANDIT_Q[activeContext][activeAction] += lr * (1.0f - BANDIT_Q[activeContext][activeAction]);
        gestureTimer = 1.5f;
        speedCmd = (speedCmd < 0.5f) ? 1.0f : 0.0f;
        chirp(2, 35);
        drawOledFace("AFFECTIONATE", speedCmd > 0.5f ? "WALKING + RL" : "HAPPY PAT!");
    }

    float obs[POLICY_OBS_DIM] = {
        rollRad, pitchRad,
        g.gyro.x * 0.2f, g.gyro.y * 0.2f, g.gyro.z * 0.2f,
        sinf(pitchRad), -sinf(rollRad) * cosf(pitchRad), -cosf(rollRad) * cosf(pitchRad),
        speedCmd, turnCmd, sinf(phaseRad), cosf(phaseRad),
        prevAct[0], prevAct[1], prevAct[2], prevAct[3], prevAct[4], prevAct[5], prevAct[6], prevAct[7],
        prev2Act[0], prev2Act[1], prev2Act[2], prev2Act[3], prev2Act[4], prev2Act[5], prev2Act[6], prev2Act[7]
    };

    float rlAct[POLICY_ACT_DIM];
    runPolicyMLP(obs, rlAct);

    float ramp = fminf(1.0f, simTimeSec / 0.8f) * speedCmd;
    float rStab = -0.16f * rollRad - 0.020f * g.gyro.x;
    float pStab = -0.22f * pitchRad - 0.025f * g.gyro.y;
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

    for (int i = 0; i < NUM_SERVOS; ++i) writeServoRad(i, targets[i]);

    // Stream 50 Hz telemetry back to laptop studio/wifi_bridge.py if connected
    if (hasRemote) {
        char telem[128];
        snprintf(telem, sizeof(telem), "{\"roll\":%.4f,\"pitch\":%.4f,\"pat\":%d,\"batt_v\":7.85}", rollRad, pitchRad, patNow);
        udp.beginPacket(lastRemoteIP, lastRemotePort);
        udp.print(telem);
        udp.endPacket();
    }

    simTimeSec += dt;
    phaseRad = fmodf(phaseRad + 2.0f * 3.1415926f * 2.05f * dt, 2.0f * 3.1415926f);
}
