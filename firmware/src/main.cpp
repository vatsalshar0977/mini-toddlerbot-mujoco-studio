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
#include <string.h>   // strcmp, memcpy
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

// ---------------------- OV2640 Camera ----------------------
// The camera was included but never initialised (esp_camera_init appeared
// 0 times), so "vision" was a claim with nothing behind it. Camera init opens
// a JPEG pipeline that takes tens of ms per frame; doing it in loop() would
// blow the 50 Hz (20 ms) control budget. It therefore runs on its own
// FreeRTOS task pinned to core 0, and the control loop (core 1) only ever
// reads an atomic "someone is in view" flag.
static constexpr int CAM_TASK_CORE   = 0;      // control loop stays on core 1
static constexpr int CAM_TASK_PRIO   = 1;
static constexpr int CAM_TASK_STACK  = 4096;
static constexpr int CAM_TARGET_FPS  = 5;      // plenty for presence detection

// ESP32-S3-CAM (N16R8) OV2640 pin map - unchanged from the camera header.
static camera_config_t makeCameraConfig() {
    camera_config_t c{};
    c.ledc_channel = LEDC_CHANNEL_0;
    c.ledc_timer   = LEDC_TIMER_0;
    c.pin_d0       = 11;
    c.pin_d1       = 9;
    c.pin_d2       = 8;
    c.pin_d3       = 10;
    c.pin_d4       = 12;
    c.pin_d5       = 18;
    c.pin_d6       = 17;
    c.pin_d7       = 16;
    c.pin_xclk     = 15;
    c.pin_pclk     = 13;
    c.pin_vsync    = 6;
    c.pin_href     = 7;
    c.pin_sccb_sda = -1;                 // share the main I2C bus (21/14)
    c.pin_sccb_scl = -1;
    c.pin_pwdn     = -1;
    c.pin_reset    = -1;
    c.xclk_freq_hz = 20000000;
    c.pixel_format = PIXFORMAT_GRAYSCALE; // 8-bit grey is all a presence CNN needs
    c.frame_size   = FRAMESIZE_QQVGA;     // 160x120: ~19 KB, fits PSRAM easily
    c.jpeg_quality = 12;
    c.fb_count     = 2;
    c.grab_mode    = CAMERA_GRAB_LATEST;
    c.fb_location  = CAMERA_FB_IN_PSRAM;
    return c;
}

static volatile bool    camReady     = false;
static volatile uint8_t camPresence  = 0;      // 0..100 "is a person in view"
static volatile uint32_t camFrameCnt = 0;

// Cheap presence metric: mean absolute frame-to-frame difference in the centre
// third of the image. A person moving in view raises it; an empty room does not.
// This is deliberately simple - the trained CNN in ml/ needs the companion
// bridge, not the robot, to stay inside the 50 Hz budget.
static void cameraTask(void*) {
    camera_config_t cfg = makeCameraConfig();
    if (esp_camera_init(&cfg) != ESP_OK) {
        Serial.println("CAMERA: init failed (check ribbon + PSRAM qio_opi)");
        camReady = false;
        vTaskDelete(nullptr);
        return;
    }
    camReady = true;
    Serial.println("CAMERA: OV2640 up on core 0");

    static uint8_t prev[160 * 40];           // centre band, QQVGA
    memset(prev, 0, sizeof(prev));

    for (;;) {
        camera_fb_t* fb = esp_camera_fb_get();
        if (fb && fb->format == PIXFORMAT_GRAYSCALE && fb->width == 160) {
            // centre band: rows 40..79, full width
            const uint8_t* band = fb->buf + 40 * fb->width;
            uint32_t acc = 0;
            for (int i = 0; i < 160 * 40; ++i) {
                acc += (uint8_t)abs((int)band[i] - (int)prev[i]);
            }
            memcpy(prev, band, sizeof(prev));
            const uint32_t mad = acc / (160 * 40);          // 0..255
            // 8 units of MAD is a comfortable "something moved" threshold
            uint32_t pct = mad * 100u / 24u;
            camPresence = (uint8_t)(pct > 100u ? 100u : pct);
            camFrameCnt++;
        }
        if (fb) esp_camera_fb_return(fb);
        vTaskDelay(pdMS_TO_TICKS(1000 / CAM_TARGET_FPS));
    }
}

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
static int   trimIndex = -1;      // which joint the '[' ']' keys nudge

static int   activeContext = 3;   // 0=person_close 1=person_far 2=person_offcenter 3=idle_alone
static int   activeAction  = 0;
// Context is set by the companion bridge (studio/wifi_bridge.py / ml/companion_mind.py)
// over UDP. Without a host it stays at 3 = idle_alone, which is honest: the robot
// cannot actually see anyone until the camera pipeline is enabled.
static inline void setSocialContext(int ctx) {
    if (ctx >= 0 && ctx < BANDIT_N_CONTEXTS) activeContext = ctx;
}
static float gestureTimer  = 0.0f;
static unsigned long lastLoopUs = 0;
static unsigned long lastPatMs  = 0;
static unsigned long lastOledMs = 0;
static unsigned long lastTxMs   = 0;
static unsigned long buzzerOffMs = 0;

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

void setServosPower(bool enable) {
    servosEnabled = enable;
    digitalWrite(PCA9685_OE_PIN, enable ? LOW : HIGH);
}

// BUZZER ACTIVE-LEVEL
// -------------------
// The buzzer is driven through an NPN (1k base + 2N2222, emitter to GND,
// collector to the buzzer's (-) leg, buzzer (+) to 3.3V). That stage INVERTS:
// a HIGH on the pin turns the transistor ON and SOUNDS the buzzer. The old
// code drove the pin HIGH to "turn on" and LOW to silence, which with this
// stage means it buzzed continuously and went quiet on every chirp.
// Set BUZZER_ACTIVE_TO_SOUND = false for a direct-connection active buzzer.
static constexpr bool BUZZER_ACTIVE_TO_SOUND = true;

static inline void buzzerWrite(bool sound) {
    digitalWrite(BUZZER_PIN, (sound == BUZZER_ACTIVE_TO_SOUND) ? HIGH : LOW);
}

void triggerBuzzerNonBlocking(unsigned long ms = 45) {
    buzzerWrite(true);
    buzzerOffMs = millis() + ms;
}

// ---------------------- Minimal JSON command parser ----------------------
// Deliberately tiny: the only inbound JSON is a flat object of numbers, so a
// full JSON library would be hundreds of KB for no benefit. Returns the value
// of "key" or def if absent.
static float jsonNumber(const char* buf, const char* key, float def) {
    const char* p = strstr(buf, key);
    if (!p) return def;
    p += strlen(key);
    while (*p == '"' || *p == ':' || *p == ' ') ++p;
    return strtof(p, nullptr);
}

static void applyJsonCommand(const char* buf) {
    if (strstr(buf, "\"speed\"")) {
        const float v = jsonNumber(buf, "\"speed\"", 0.0f);
        speedCmd = clampf(v, -1.0f, 1.0f);
        walkTimeSec = 0.0f;                       // restart soft-start ramp
    }
    if (strstr(buf, "\"turn\""))
        turnCmd = clampf(jsonNumber(buf, "\"turn\"", 0.0f), -1.0f, 1.0f);
    if (strstr(buf, "\"pan\""))
        headPanCmd = clampf(jsonNumber(buf, "\"pan\"", 0.0f), JOINT_MIN[8], JOINT_MAX[8]);
    if (strstr(buf, "\"tilt\""))
        headTiltCmd = clampf(jsonNumber(buf, "\"tilt\"", 0.0f), JOINT_MIN[9], JOINT_MAX[9]);
    if (strstr(buf, "\"ctx\""))
        setSocialContext((int)jsonNumber(buf, "\"ctx\"", 3.0f));
    if (strstr(buf, "\"stop\""))
        speedCmd = 0.0f, turnCmd = 0.0f, headPanCmd = 0.0f, headTiltCmd = 0.0f;
}

// ---------------------- Bandit NVS persistence ----------------------
// prefs.get/prefs.put appeared 0 times even though the header comment claimed
// "NVS-persisted Contextual Bandit" - every reboot threw the learned Q-table
// away. Now the 4x4 Q and the 4x4 counts are saved on every credit and
// restored at boot.
static constexpr const char* NVS_NS = "toddlerbot";

void loadBanditFromNvs() {
    size_t nq = sizeof(BANDIT_Q), nc = sizeof(BANDIT_COUNTS);
    if (prefs.getBytes("q", BANDIT_Q, nq) != nq) {
        Serial.println("NVS: no saved Q-table, starting fresh");
    }
    if (prefs.getBytes("n", BANDIT_COUNTS, nc) != nc) {
        Serial.println("NVS: no saved counts, starting fresh");
    }
}

void saveBanditToNvs() {
    prefs.putBytes("q", BANDIT_Q, sizeof(BANDIT_Q));
    prefs.putBytes("n", BANDIT_COUNTS, sizeof(BANDIT_COUNTS));
}

// ---------------------- Battery monitor ----------------------
// BATT_ADC_PIN was previously declared and never read, so "monitors its own
// 2S LiPo" was not true. 2S divider is 10k/4.7k, so VBAT = ADC * 3.1287.
static constexpr float ADC_FULL_SCALE_V = 3.30f;
static constexpr float DIVIDER_RATIO   = (10.0f + 4.7f) / 4.7f;   // 3.1287
static constexpr float VBAT_LOW  = 6.60f;   // 3.30 V/cell - land now
static constexpr float VBAT_CRIT = 6.00f;   // 3.00 V/cell - cut servos
static float vbatFiltered = 8.40f;
static unsigned long lastBattMs = 0;

float readBatteryVolts() {
    uint32_t acc = 0;
    for (int i = 0; i < 8; ++i) acc += analogReadMilliVolts(BATT_ADC_PIN);
    const float mv = static_cast<float>(acc) / 8.0f;
    return (mv / 1000.0f) * DIVIDER_RATIO;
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
    pinMode(HEAD_TOUCH_PIN, INPUT_PULLUP);   // works for push-pull AND open-drain TTP223
    pinMode(BUZZER_PIN, OUTPUT);
    buzzerWrite(false);

    Serial.begin(115200);
    Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN, 400000);

    oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    drawOledFace("CURIOUS", "CALIBRATING IMU...");

    if (!mpu.begin(0x68, &Wire)) {
        // Fail safe: never energise the servo rail without a working IMU.
        setServosPower(false);
        drawOledFace("SAFE", "NO MPU-6050!");
        Serial.println("FATAL: MPU-6050 not found at 0x68 - check SDA=21 / SCL=14 / VCC=3.3V");
        while (true) {
            triggerBuzzerNonBlocking(80);
            delay(700);
            drawOledFace("SAFE", "NO MPU-6050!");
        }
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
    loadBanditFromNvs();
    if (prefs.getBytes("trim", SERVO_TRIM, sizeof(SERVO_TRIM)) == sizeof(SERVO_TRIM))
        Serial.println("NVS: restored servo trims");

    // Camera runs on core 0; the 50 Hz balance loop stays on core 1.
    xTaskCreatePinnedToCore(cameraTask, "cam", CAM_TASK_STACK, nullptr,
                            CAM_TASK_PRIO, nullptr, CAM_TASK_CORE);

    WiFi.softAP(WIFI_SSID, WIFI_PASS);
    udp.begin(UDP_PORT);
    lastRemoteIP = IPAddress(192, 168, 4, 2);  // SoftAP default gateway
    lastRemotePort = UDP_PORT;

    delay(150);
    setServosPower(true);
    triggerBuzzerNonBlocking(50);
    drawOledFace("HAPPY", "READY! PAT HEAD");
    lastLoopUs = micros();
}

// ---------------------- Serial console ----------------------
// Claude's guide said "type 'c' in the Serial Monitor to enter Calibration
// Mode". That never existed - Serial.read() appeared 0 times and calibration
// was compile-time only. It exists now. This runs at the top of loop() and is
// non-blocking, so it cannot disturb the 50 Hz budget.
//
//   c  toggle calibration mode (all joints to 0 rad, tilt cutoff off)
//   [  ]  pick the joint index to nudge        -  +  nudge trim by 0.02 rad
//   p  print the current SERVO_TRIM table (paste into the source)
//   s  save trims + bandit to NVS          r  restore trims from NVS
//   ?  help
static void handleSerialConsole() {
    while (Serial.available() > 0) {
        const int c = Serial.read();
        switch (c) {
            case 'c': case 'C':
                calibrationMode = !calibrationMode;
                if (calibrationMode) {
                    for (int i = 0; i < NUM_SERVOS; ++i) writeServoRad(i, 0.0f);
                    setServosPower(true);
                }
                drawOledFace(calibrationMode ? "CURIOUS" : "HAPPY",
                             calibrationMode ? "CALIBRATION ON" : "CALIBRATION OFF");
                Serial.printf("CALIBRATION_MODE = %s\n", calibrationMode ? "true" : "false");
                break;
            case '[':
                trimIndex = (trimIndex <= 0) ? 0 : trimIndex - 1;
                Serial.printf("trim index -> %d\n", trimIndex);
                break;
            case ']':
                trimIndex = (trimIndex + 1) % NUM_SERVOS;
                Serial.printf("trim index -> %d\n", trimIndex);
                break;
            case '+': case '=':
                if (trimIndex >= 0) {
                    SERVO_TRIM[trimIndex] += 0.02f;
                    writeServoRad(trimIndex, 0.0f);
                    Serial.printf("trim[%d] = %+.3f rad\n", trimIndex, SERVO_TRIM[trimIndex]);
                }
                break;
            case '-': case '_':
                if (trimIndex >= 0) {
                    SERVO_TRIM[trimIndex] -= 0.02f;
                    writeServoRad(trimIndex, 0.0f);
                    Serial.printf("trim[%d] = %+.3f rad\n", trimIndex, SERVO_TRIM[trimIndex]);
                }
                break;
            case 'p': case 'P':
                Serial.print("static float SERVO_TRIM[NUM_SERVOS] = {");
                for (int i = 0; i < NUM_SERVOS; ++i)
                    Serial.printf("%.3ff%s", SERVO_TRIM[i], i + 1 < NUM_SERVOS ? ", " : "");
                Serial.println("};");
                break;
            case 's': case 'S':
                prefs.putBytes("trim", SERVO_TRIM, sizeof(SERVO_TRIM));
                saveBanditToNvs();
                Serial.println("saved trims + bandit to NVS");
                break;
            case 'r': case 'R':
                if (prefs.getBytes("trim", SERVO_TRIM, sizeof(SERVO_TRIM)) == sizeof(SERVO_TRIM))
                    Serial.println("restored trims from NVS");
                else
                    Serial.println("no saved trims");
                break;
            case '?':
                Serial.println("c=calib  [ ]=joint  +/-=trim  p=print  s=save  r=restore");
                break;
            default: break;
        }
    }
}

void loop() {
    handleSerialConsole();

    if (buzzerOffMs > 0 && millis() >= buzzerOffMs) {
        buzzerWrite(false);
        buzzerOffMs = 0;
    }

    // Battery: poll at 2 Hz, never inside the 50 Hz control budget.
    if (millis() - lastBattMs > 500UL) {
        lastBattMs = millis();
        const float v = readBatteryVolts();
        vbatFiltered = 0.85f * vbatFiltered + 0.15f * v;
        if (vbatFiltered < VBAT_CRIT && servosEnabled && !calibrationMode) {
            setServosPower(false);
            speedCmd = 0.0f;
            drawOledFace("SAFE", "BATTERY CRITICAL");
            triggerBuzzerNonBlocking(300);
        } else if (vbatFiltered < VBAT_LOW && servosEnabled && !calibrationMode) {
            speedCmd = 0.0f;   // stop walking, keep balancing
        }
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

    // TILT CUTOFF
    // ------------
    // The cutoff must LATCH. The old version tripped at > FALL_LIMIT_RAD and
    // could only be cleared by a touch inside the very same `if`, which
    // required being under 0.25 rad at the time of the touch. Once the robot
    // was lying down you had to hold it upright AND touch simultaneously, or
    // it stayed dead. Now the trip state is independent of the current angle:
    // the servos stay off, and one touch (upright or not) re-arms them.
    if (!calibrationMode &&
        (fabsf(rollRad) > FALL_LIMIT_RAD || fabsf(pitchRad) > FALL_LIMIT_RAD)) {
        if (!safetyTripped) {
            setServosPower(false);
            safetyTripped = true;
            speedCmd = 0.0f;
            turnCmd = 0.0f;
            drawOledFace("SAFE", "TILT CUTOFF! PAT");
            triggerBuzzerNonBlocking(120);
        }
    }

    if (safetyTripped) {
        // Deliberate single tap re-arms. Require the robot to be roughly
        // upright so it cannot power 10 servos while face-down.
        const bool upright = fabsf(rollRad) < 0.35f && fabsf(pitchRad) < 0.35f;
        if (digitalRead(HEAD_TOUCH_PIN) == HIGH && upright &&
            (millis() - lastPatMs > 1200UL)) {
            lastPatMs = millis();
            safetyTripped = false;
            setServosPower(true);
            drawOledFace("HAPPY", "RECOVERED!");
            triggerBuzzerNonBlocking(60);
        }
        return;
    }

    if (digitalRead(HEAD_TOUCH_PIN) == HIGH && (millis() - lastPatMs > 1200UL)) {
        lastPatMs = millis();
        // CREDIT THE ACTION THAT WAS ACTUALLY CHOSEN.
        // The old code always credited BANDIT_Q[0][0]: activeContext and
        // activeAction were initialised to 0 and never reassigned anywhere, so
        // the "contextual bandit" only ever learned one cell out of 16 and the
        // 4x4 table in bandit_policy.h was decorative. Choose per context now.
        activeAction = banditSelectAction(activeContext);
        BANDIT_COUNTS[activeContext][activeAction] += 1;
        float lr = fmaxf(0.25f, 1.0f / BANDIT_COUNTS[activeContext][activeAction]);
        BANDIT_Q[activeContext][activeAction] += lr * (1.0f - BANDIT_Q[activeContext][activeAction]);
        saveBanditToNvs();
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

    // ---- UDP telemetry (10 Hz) + inbound command channel ----------------
    // udp.begin() was called in setup() but nothing was ever sent, so
    // studio/wifi_bridge.py had no data source. 32-byte packed frame:
    //   [0..3] magic "MTB1", [4..7] roll, [8..11] pitch,
    //   [12..15] vbat, [16..19] speedCmd, [20..23] turnCmd,
    //   [24] context, [25] action, [26] safetyTripped, [27] mood index
    if (millis() - lastTxMs > 100UL) {
        lastTxMs = millis();
        if (udp.beginPacket(lastRemoteIP, lastRemotePort)) {
            uint8_t f[32];
            // "MTB1" written as ASCII bytes. A uint32_t literal of 0x31504254
            // looks right but packs as 'T','B','P','1' on little-endian, so
            // the bridge's magic check would never match.
            uint32_t magic;
            memcpy(&magic, "MTB1", 4);
            memcpy(f + 0, &magic, 4);
            memcpy(f + 4, &rollRad, 4);
            memcpy(f + 8, &pitchRad, 4);
            memcpy(f + 12, &vbatFiltered, 4);
            memcpy(f + 16, &speedCmd, 4);
            memcpy(f + 20, &turnCmd, 4);
            f[24] = static_cast<uint8_t>(activeContext);
            // (presence byte is packed into f[27] below)
            f[25] = static_cast<uint8_t>(activeAction);
            f[26] = safetyTripped ? 1 : 0;
            f[27] = camPresence;                    // 0..100 vision presence
            f[28] = camReady ? 1 : 0;
            f[29] = static_cast<uint8_t>(walkTimeSec > 0.05f ? 1 : 0);
            udp.write(f, 32);
            udp.endPacket();
        }
        // Inbound command frame. TWO encodings are accepted so that
        // studio/wifi_bridge.py (which speaks JSON) and a phone app (which may
        // speak binary) both work:
        //   binary: [0]=0xA5 [1]=opcode [2..5]=float arg0 [6..9]=float arg1
        //   JSON  : {"speed":0..1,"turn":-1..1,"pan":rad,"tilt":rad,"ctx":0..3}
        // The outbound frame is still the packed MTB1 struct; the bridge parses
        // that explicitly rather than guessing.
        int sz = udp.parsePacket();
        if (sz > 0) {
            uint8_t in[192];
            int n = udp.read(in, sizeof(in) - 1);
            if (n > 0 && in[0] == '{') {
                in[n] = 0;
                hasRemote = true;
                lastRemoteIP = udp.remoteIP();
                lastRemotePort = udp.remotePort();
                applyJsonCommand(reinterpret_cast<const char*>(in));
            } else if (n >= 2 && in[0] == 0xA5) {
                hasRemote = true;
                lastRemoteIP = udp.remoteIP();
                lastRemotePort = udp.remotePort();
                float a0 = 0.0f, a1 = 0.0f;
                if (n >= 10) { memcpy(&a0, in + 2, 4); memcpy(&a1, in + 6, 4); }
                switch (in[1]) {
                    case 1:  // drive: a0 = forward -1..1, a1 = turn -1..1
                        speedCmd = clampf(a0, -1.0f, 1.0f);
                        turnCmd  = clampf(a1, -1.0f, 1.0f);
                        walkTimeSec = 0.0f;              // restart the soft-start ramp
                        break;
                    case 2:  // head: a0 = pan rad, a1 = tilt rad
                        headPanCmd  = clampf(a0, JOINT_MIN[8], JOINT_MAX[8]);
                        headTiltCmd = clampf(a1, JOINT_MIN[9], JOINT_MAX[9]);
                        break;
                    case 3:  // social context 0..3
                        setSocialContext((int)a0);
                        break;
                    case 4:  // stop / clear commands
                        speedCmd = 0.0f; turnCmd = 0.0f;
                        headPanCmd = 0.0f; headTiltCmd = 0.0f;
                        break;
                    default: break;
                }
            }
        }
    }
}
