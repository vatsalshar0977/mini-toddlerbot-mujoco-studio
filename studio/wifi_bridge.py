"""
Wi-Fi UDP Telemetry & Vision Control Bridge (Laptop <-> ESP32-S3-CAM)
----------------------------------------------------------------------
Runs on your laptop:
  - Listens for 50 Hz UDP telemetry packets from ESP32-S3-CAM:
      {"roll": ..., "pitch": ..., "gx": ..., "gy": ..., "pat": 0/1, "batt_v": ...}
  - Sends high-level velocity & head-tracking commands back at 15-30 Hz:
      {"speed": 0..1, "turn": -1..1, "pan": -1.1..1.1, "tilt": -0.5..0.5}
  - Includes `--sim-loopback` mode to test the full UDP protocol locally on your
    laptop without needing the physical ESP32-S3-CAM yet!

Usage:
    python studio/wifi_bridge.py --sim-loopback
    python studio/wifi_bridge.py --robot-ip 192.168.1.50 --port 4210
"""

from __future__ import annotations

import argparse
import json
import math
import socket
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def run_bridge(robot_ip: str, port: int, sim_loopback: bool) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.05)

    listen_addr = ("127.0.0.1", port) if sim_loopback else ("0.0.0.0", port)
    sock.bind(listen_addr)
    target_addr = ("127.0.0.1", port) if sim_loopback else (robot_ip, port)

    print("=" * 68)
    print("  MINI-TODDLERBOT WI-FI UDP TELEMETRY & VISION BRIDGE")
    print("=" * 68)
    print(f"  Mode        : {'SIM LOOPBACK (Local Test)' if sim_loopback else f'LIVE ESP32-S3 ({robot_ip}:{port})'}")
    print(f"  Listening   : {listen_addr[0]}:{listen_addr[1]}")
    print("  Press Ctrl+C to stop.")
    print("=" * 68)

    t0 = time.time()
    packets_rx = 0
    packets_tx = 0

    try:
        while True:
            t = time.time() - t0
            # Generate smooth test command (or hook up Vision CNN output here)
            cmd = {
                "speed": round(0.85 if math.sin(0.4 * t) > -0.5 else 0.0, 3),
                "turn": round(0.35 * math.sin(0.5 * t), 3),
                "pan": round(0.50 * math.sin(0.7 * t), 3),
                "tilt": round(0.10 * math.cos(0.7 * t), 3),
            }
            sock.sendto(json.dumps(cmd).encode("utf-8"), target_addr)
            packets_tx += 1

            if sim_loopback:
                # Echo a simulated ESP32-S3 IMU telemetry packet back to ourselves
                sim_telem = {
                    "roll": round(0.04 * math.sin(2.05 * 2 * math.pi * t), 4),
                    "pitch": round(0.02 * math.cos(2.05 * 2 * math.pi * t), 4),
                    "pat": 1 if int(t) % 10 == 5 and (t % 1.0) < 0.05 else 0,
                    "batt_v": 7.92,
                }
                sock.sendto(json.dumps(sim_telem).encode("utf-8"), listen_addr)

            try:
                data, addr = sock.recvfrom(1024)
                msg = json.loads(data.decode("utf-8"))
                packets_rx += 1
                if packets_rx % 25 == 0 and "roll" in msg:
                    print(
                        f"[t={t:5.1f}s] RX={packets_rx:4d} TX={packets_tx:4d} | "
                        f"IMU r={math.degrees(msg['roll']):+5.1f}° p={math.degrees(msg['pitch']):+5.1f}° | "
                        f"Batt={msg.get('batt_v', 0):.2f}V | Cmd speed={cmd['speed']:.2f} turn={cmd['turn']:+.2f}"
                    )
            except socket.timeout:
                pass

            time.sleep(0.02)  # 50 Hz
    except KeyboardInterrupt:
        print(f"\n[Bridge stopped] Total TX={packets_tx}, RX={packets_rx}")
    finally:
        sock.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Mini-ToddlerBot Wi-Fi UDP Bridge")
    parser.add_argument("--robot-ip", default="192.168.4.1", help="ESP32-S3 IP address")
    parser.add_argument("--port", type=int, default=4210, help="UDP port")
    parser.add_argument("--sim-loopback", action="store_true", help="Run local loopback test without hardware")
    args = parser.parse_args()
    run_bridge(args.robot_ip, args.port, args.sim_loopback)


if __name__ == "__main__":
    main()
