# Adjudicating Claude's second code review

Claude's review of `firmware/src/main.cpp` is quoted in full at the bottom of this
file's companion commit. This document checks every claim against the actual file,
and records what was done about each one.

**Method.** Every claim was tested mechanically — `grep` for the symbol, a host
compile of the real `main.cpp` against the stubs, and targeted probes that drive
`loop()` with synthetic IMU data. Nothing is accepted or dismissed on plausibility.

**Bottom line: 9 correct, 3 wrong, 2 half-right, 1 not applicable.** The two most
serious are real and are now fixed.

---

## Correct, and fixed

### 1. Servos jump to a stale pose on tilt recovery ★ confirmed by probe

`/OE` only gates the PCA9685 outputs; the chip keeps its last PWM. Recovery
re-enabled the rail without writing anything, so all ten channels came back at the
pose they held while the robot was falling.

Probe output before the fix:

```
pose while tripped:  308 313 291 310 291 312 290 313 302 302
pose at recovery :  308 313 291 310 291 312 290 313 302 302   <- identical
neutral (0 rad)  :  302
```

Fixed: recovery now writes neutral with the rail still off, clears `prevAct`,
`prev2Act`, `gestureTimer`, `walkTimeSec`, `phaseRad`, `speedCmd` and `turnCmd`,
waits 40 ms, and only then re-enables. Regression test `[8]` asserts the channels
land within 4 ticks of neutral.

> A fourth state bug fell out of writing that test: recovery never cleared
> `speedCmd`, so the robot re-armed into neutral and walked again on the very next
> control step. Fixed too.

### 2. `SERVO_DIR` is all `+1`, so mirrored legs will walk wrong ★ correct, half-right on the symptom

All ten entries are `+1`. Left and right servos are mounted as mirror images, so
the same commanded angle does move them in opposite directions — Claude is right
that this must be calibrated per joint.

Claude is **wrong about the symptom**, though. It predicted "the legs will move in
phase (hopping)". They do not: the gait already emits exact opposites.

```
phase=0.00  L-hipPitch=+0.2200  R-hipPitch=-0.2200  L+R=+0.0000
phase=2.09  L-hipPitch=-0.1100  R-hipPitch=+0.1100  L+R=+0.0000
```

`rHp = -ramp * 0.22 * cos(phase)` is the exact negation of `lHp`, and the ankles
are anti-phase too. The double negation (intentional sign flip × physical mirror)
would cancel, so with all-`+1` the legs would move **in the same world direction**
— a stiff shuffle, not a hop. The roll channel is the one that really suffers: it
is a single shared value, so one leg's stabiliser correction pushes the wrong way.

Fixed: added a `d` serial command that flips `SERVO_DIR` for the selected joint and
persists it to NVS alongside the trims, so this is calibrated in the field rather
than by recompiling. The correct per-joint sign still has to be found by hand on
real hardware — the firmware cannot infer it.

### 3. The OLED blocks the loop ★ correct, and the header comment was a lie

`oled.display()` pushes 1 KB over I2C ≈ 25 ms at 400 kHz. The file header called
it "Non-blocking buzzer & OLED". It was not: `drawOledFace()` ended in a direct
`oled.display()` and was called from inside the control step on the pat, trip,
recovery and battery paths.

Fixed: `requestOledFace()` now parks the text, and `loop()` paints at most one
pending face per 250 ms **before** the 50 Hz gate. `lastOledMs` existed but was
never used — it is now the rate limiter.

### 4. Power-on surge — mitigated, with the caveat Claude gave

Ten servos snapping to neutral on one enable edge is a real several-amp step.
Fixed in firmware by staging the two four-servo groups with the rail interrupted
between them. **This does not replace the bulk capacitor** — a 1000 µF+ across V+
is still required, and no firmware change can substitute for it.

### 5. `/OE` boot glitch ★ correct

```c
pinMode(PCA9685_OE_PIN, OUTPUT);   // was here
setServosPower(false);             // ...then driven HIGH
```

Fixed: `digitalWrite(PCA9685_OE_PIN, HIGH)` now runs *before* `pinMode`, so the
latch is already high the instant the pad starts driving. The 10k pull-up covers
the residual.

### 6. Array sizes unchecked ★ correct

Added the three `static_assert`s Claude asked for, plus one for the bandit table.

### 7. `oled.begin()` return not checked ★ correct

Now checked; on failure the firmware prints a warning and `drawOledFace()` becomes
a no-op via an `oledOk` guard, instead of drawing into a dead display object.

### 8. Calibration still applies `SERVO_TRIM` ★ correct

"All joints to 0 rad" still added the stored trim, so you were never at the centre
you thought you were. `writeServoRad()` gained a `rawCentre` flag that bypasses
both `SERVO_DIR` and `SERVO_TRIM`; the calibration paths use it.

### 9. `POLICY_RESIDUAL_SCALE` / pins / RL risk ★ fair warnings, unchanged

`POLICY_RESIDUAL_SCALE = 0.14f` is a live residual on an untested policy. Left as
is but flagged in the fix list. GPIO 41/42 are JTAG on the S3 — using them is fine
when you are not debugging, but a debugger will fight the robot.

---

## Wrong

### A. "`policy_weights.h` and `bandit_policy.h` weren't uploaded"

**Both are present and both compile.** `firmware/include/policy_weights.h` is 862
lines and `bandit_policy.h` is 44. `g++ -fsyntax-only` over the real `main.cpp`
against the stubs succeeds, and the 35-assertion harness links against them.

This matters because Claude prefaced its whole review with "anything depending on
them is unverified". Almost everything in `main.cpp` depends on them, so that
caveat quietly invalidated its own headline conclusions.

### B. "Loop timing drifts — use `lastLoopUs += 20000UL`"

**This is backwards and I did not apply it.** `lastLoopUs = nowUs` cannot drift: it
re-anchors to the true clock every cycle, so the period is exactly the next
multiple of 20 ms after the gate opens. The proposed `+= 20000` accumulates
lateness without bound — in the limit it would skip cycles outright.

Measured with the real `loop()`:

| loop() call period | control rate achieved |
|---|---|
| 100 µs (normal polling) | **50.00 Hz** |

The real timing defect is the *fixed* `dt = 0.02f`, not the anchor: when a step
runs long (see the OLED above) the filter and gait phase under-integrate because
`dt` claims 20 ms that did not elapse. I left `dt` alone rather than silently
change the balance behaviour — that needs a hardware log to tune safely — but the
OLED fix removes the main cause of long steps.

### C. "UDP is opened but never read or sent, and `hasRemote` is unused"

False at every point:

| line | what |
|---|---|
| 613 | `udp.beginPacket(lastRemoteIP, lastRemotePort)` |
| 633 | `udp.write(f, 32)` — 10 Hz telemetry |
| 643 | `udp.parsePacket()` |
| 646 | `udp.read(in, ...)` |
| 649, 654 | `hasRemote = true` |

Same for `Preferences` ("nothing is saved"): `prefs.putBytes("q", ...)` at 256,
`loadBanditFromNvs()` at 380. These read like a review of an older revision.

---

## Half right

### D. "Camera: `esp_camera_init()` is never called"

**Half right, and the half that was right is a real bug.** It *is* called — line 99,
inside `cameraTask`, which `setup()` pins to core 0.

But Claude's related warning was worth chasing, and it exposed a genuine fault:

```c
c.pin_sccb_sda = -1;   // comment claimed: "share the main I2C bus (21/14)"
```

In esp32-camera, `pin_sccb_sda = -1` does **not** mean "share my bus". It means
*"use the already-installed I2C port numbered `sccb_i2c_port`"*, and `sccb_i2c_port`
was never set. So `SCCB_Init()` ran with no port and no pins — the camera would fail
to answer.

Fixed by pointing SCCB explicitly at 21/14. Safe to share: PCA9685 0x40, MPU-6050
0x68, OV2640 0x60, no collision.

### E. "Head and turning commands are never set"

They are set — from the JSON path (lines 227-231) and the binary opcodes (662-667) —
but the observation vector feeds `headPanCmd`/`headTiltCmd` nowhere and `turnCmd`
only into `rCmd`. So they reach the servos but not the policy. Correct fix is a
policy retrain with those as observations, not a firmware patch.

---

## Not applicable

### F. "`activeContext`/`activeAction` never change, so it only ever updates `[0][0]`"

Both are now set: `activeContext` via `setSocialContext()` from JSON `"ctx"` and
binary opcode 3; `activeAction` via `banditSelectAction(activeContext)` on every
pat, and the Q-update writes `BANDIT_Q[activeContext][activeAction]`.

One fair remainder: with no host, `activeContext` stays at its `3 = idle_alone`
default, so all pats do credit one row of the table. That is a consequence of there
being no camera-driven context source, not of the bandit code.

---

## Found while checking Claude's list

- **Telemetry frame shipped uninitialised stack bytes.** `uint8_t f[32];` with only
  `f[0..29]` assigned — `f[30]` and `f[31]` went out over UDP as whatever was on the
  stack, and `studio/wifi_bridge.py` unpacks 32 bytes. Now `= {0}`.
- **Recovery did not clear `speedCmd`** (see fix 1).

## Verification

```
$ ./firmware/test/run_tests.sh
... 35 assertions, 0 failures

$ python3 firmware/test/test_protocol.py
RESULT: ALL PASSED

$ g++ -std=gnu++17 -fsyntax-only -Wall -Wextra -I stubs -I include -I src main.cpp
SYNTAX OK
```
