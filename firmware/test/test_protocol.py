#!/usr/bin/env python3
"""
Cross-language protocol test: compile the REAL firmware, capture one telemetry
frame, and assert studio/wifi_bridge.py decodes it.

This exists because the firmware and the bridge drifted apart twice:
once with JSON-vs-binary mismatch, and once with the magic writing "TBP1"
instead of "MTB1" because of a little-endian uint32_t literal.

    python3 firmware/test/test_protocol.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FW = HERE.parent
REPO = FW.parent
sys.path.insert(0, str(REPO))

from studio.wifi_bridge import FRAME, decode_telemetry  # noqa: E402


def main() -> int:
    fails = 0
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "probe"
        cmd = [
            "g++", "-std=gnu++17", "-O1", "-w",
            "-I", str(HERE / "stubs"), "-I", str(FW / "include"), "-I", str(FW / "src"),
            "-o", str(exe), str(HERE / "protocol_probe.cpp"),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("BUILD FAILED\n" + r.stderr[:2000])
            return 1
        frame_path = Path(td) / "mtb_frame.bin"
        r = subprocess.run([str(exe), str(frame_path)], cwd=td, capture_output=True, text=True)
        if not frame_path.exists():
            print("PROBE FAILED to emit a frame")
            print(r.stdout[:1000], r.stderr[:1000])
            return 1
        raw = frame_path.read_bytes()

    print("=== wire protocol test (firmware -> bridge) ===")
    print(f"  frame length : {len(raw)} bytes")

    def check(cond, msg):
        nonlocal fails
        print(f"  {'PASS' if cond else 'FAIL'}  {msg}")
        if not cond:
            fails += 1

    check(len(raw) == 32, "frame is exactly 32 bytes")
    check(raw[:4] == b"MTB1", f"magic is MTB1 (got {raw[:4]!r})")
    check(FRAME.size == 32, "bridge struct size is 32 bytes")

    t = decode_telemetry(raw)
    check(t is not None, "bridge decoder accepts the frame")
    if t:
        print(f"  INFO  roll={t['roll']:+.4f} pitch={t['pitch']:+.4f} "
              f"vbat={t['batt_v']:.2f}V context={t['context']} action={t['action']}")
        check(6.0 < t["batt_v"] < 9.0, "battery decodes in a plausible 2S range")
        check(abs(t["roll"]) < 1.6 and abs(t["pitch"]) < 1.6, "attitude decodes in radians")

    check(decode_telemetry(b"x" * 32) is None, "rejects a frame with the wrong magic")
    check(decode_telemetry(b"MTB1") is None, "rejects a truncated frame")

    print()
    print("RESULT: ALL PASSED" if fails == 0 else f"RESULT: {fails} FAILURE(S)")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
