"""
Wi-Fi UDP Telemetry & Vision Control Bridge (Laptop <-> ESP32-S3-CAM)
----------------------------------------------------------------------

Wire protocol (matches firmware/src/main.cpp exactly)
=====================================================

OUTBOUND from the robot, 10 Hz, 32-byte binary frame (little-endian)::

    offset  type        field
    ------  ----------  ------------------------------------------------
      0     char[4]     magic b"MTB1"
      4     float32     roll   (rad)
      8     float32     pitch  (rad)
     12     float32     vbat   (V, 2S pack, already divider-corrected)
     16     float32     speedCmd  (-1..1)
     20     float32     turnCmd   (-1..1)
     24     uint8       social context (0..3)
     25     uint8       bandit action (0..3)
     26     uint8       safetyTripped (0/1)
     27     uint8       camera presence (0..100)
     28     uint8       camera ready (0/1)
     29     uint8       walking (0/1)
     30..31            reserved

INBOUND to the robot, either encoding is accepted by the firmware:

  * JSON (what this script sends)::

        {"speed":0.0..1.0,"turn":-1.0..1.0,"pan":rad,"tilt":rad,"ctx":0..3}

  * binary: [0]=0xA5 [1]=opcode(1=drive,2=head,3=context,4=stop)
            [2..5]=float arg0  [6..9]=float arg1

An earlier version of this file spoke JSON in BOTH directions while the
firmware emitted a packed struct, so the two could never have talked. The
decoder below is the contract.

Usage:
    python studio/wifi_bridge.py --robot-ip 192.168.4.1
    python studio/wifi_bridge.py --sim-loopback      # no hardware needed
"""

from __future__ import annotations

import argparse
import json
import math
import socket
import struct
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

MAGIC = b"MTB1"
FRAME = struct.Struct("<4sfffffBBBBBBBB")   # 4 magic + 5 f32 + 8 bytes = 32

CONTEXT_NAMES = ["person_close", "person_far", "person_offcenter", "idle_alone"]
ACTION_NAMES = ["wave_friendly", "happy_chirp_nod", "step_closer", "curious_head_tilt"]


def decode_telemetry(data: bytes) -> dict | None:
    """Decode a robot telemetry frame. Returns None if it is not one."""
    if len(data) < 32 or data[:4] != MAGIC:
        return None
    (magic, roll, pitch, vbat, speed, turn,
     ctx, act, tripped, presence, cam_ready, walking, _r0, _r1) = FRAME.unpack_from(data)
    return {
        "roll": roll,
        "pitch": pitch,
        "batt_v": vbat,
        "speed": speed,
        "turn": turn,
        "context": CONTEXT_NAMES[ctx] if ctx < len(CONTEXT_NAMES) else f"ctx{ctx}",
        "action": ACTION_NAMES[act] if act < len(ACTION_NAMES) else f"act{act}",
        "safe": bool(tripped),
        "presence": presence,
        "cam_ready": bool(cam_ready),
        "walking": bool(walking),
    }


def encode_fake_telemetry(t: float) -> bytes:
    """Synthesise a frame with the same layout, for --sim-loopback."""
    phase = 2.05 * 2 * math.pi * t
    return FRAME.pack(
        MAGIC,
        round(0.04 * math.sin(phase), 4),          # roll
        round(0.02 * math.cos(phase), 4),          # pitch
        7.92,                                      # vbat
        round(0.85 if math.sin(0.4 * t) > -0.5 else 0.0, 3),
        round(0.35 * math.sin(0.5 * t), 3),
        0,                                         # context
        0,                                         # action
        0,                                         # safetyTripped
        int(50 + 40 * math.sin(t)),                # camera presence
        1,                                         # camera ready
        1,                                         # walking
        0, 0,                                      # reserved
    )


def build_command(speed: float, turn: float, pan: float, tilt: float, ctx: int = 3) -> bytes:
    """JSON command, which the firmware parses with its tiny JSON reader."""
    return json.dumps({
        "speed": round(speed, 3),
        "turn": round(turn, 3),
        "pan": round(pan, 3),
        "tilt": round(tilt, 3),
        "ctx": int(ctx),
    }).encode("utf-8")


def run_bridge(robot_ip: str, port: int, sim_loopback: bool) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.05)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    listen_addr = ("127.0.0.1", port) if sim_loopback else ("0.0.0.0", port)
    target_addr = ("127.0.0.1", port) if sim_loopback else (robot_ip, port)
    sock.bind(listen_addr)

    print("=" * 70)
    print("  MINI-TODDLERBOT WI-FI UDP BRIDGE  (MTB1 binary telemetry)")
    print("=" * 70)
    print(f"  Mode      : {'SIM LOOPBACK (no hardware)' if sim_loopback else f'LIVE ESP32-S3 @ {robot_ip}:{port}'}")
    print(f"  Listening : {listen_addr[0]}:{listen_addr[1]}")
    print("  Press Ctrl+C to stop.")
    print("=" * 70)

    t0 = time.time()
    rx = tx = bad = 0
    last = None

    try:
        while True:
            t = time.time() - t0

            # Vision CNN output goes here; for now a smooth sweep.
            speed = 0.85 if math.sin(0.4 * t) > -0.5 else 0.0
            turn = 0.35 * math.sin(0.5 * t)
            pan = 0.50 * math.sin(0.7 * t)
            tilt = 0.10 * math.cos(0.7 * t)
            sock.sendto(build_command(speed, turn, pan, tilt), target_addr)
            tx += 1

            if sim_loopback:
                sock.sendto(encode_fake_telemetry(t), listen_addr)

            try:
                data, _addr = sock.recvfrom(1024)
            except socket.timeout:
                data = None

            if data:
                telem = decode_telemetry(data)
                if telem is None:
                    bad += 1
                    print(f"  [warn] ignored {len(data)}-byte non-MTB1 packet")
                else:
                    rx += 1
                    last = telem
                    if rx % 25 == 0:
                        print(
                            f"[t={t:5.1f}s] RX={rx:4d} TX={tx:4d} | "
                            f"r={math.degrees(telem['roll']):+5.1f}deg "
                            f"p={math.degrees(telem['pitch']):+5.1f}deg | "
                            f"{telem['batt_v']:.2f}V | cam={telem['presence']:3d}% "
                            f"| {telem['context']}/{telem['action']}"
                            f"{' | SAFE' if telem['safe'] else ''}"
                        )
            time.sleep(0.02)
    except KeyboardInterrupt:
        print(f"\n[Bridge stopped] TX={tx}  RX={rx}  ignored={bad}")
        if last:
            print(f"[Last frame] {last}")
    finally:
        sock.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Mini-ToddlerBot Wi-Fi UDP bridge (MTB1 protocol)")
    ap.add_argument("--robot-ip", default="192.168.4.1", help="ESP32-S3 SoftAP IP (default gateway)")
    ap.add_argument("--port", type=int, default=4210)
    ap.add_argument("--sim-loopback", action="store_true", help="no hardware: validate the protocol locally")
    args = ap.parse_args()
    run_bridge(args.robot_ip, args.port, args.sim_loopback)


if __name__ == "__main__":
    main()
