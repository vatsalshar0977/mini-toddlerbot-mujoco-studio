#!/usr/bin/env bash
# Host-side firmware tests. Compiles the REAL firmware/src/main.cpp against
# stubbed Arduino/ESP-IDF headers and runs it, so behaviour bugs (buzzer
# polarity, latch logic, battery thresholds, NVS, serial console) are caught
# on a laptop instead of on the robot.
#
#   ./firmware/test/run_tests.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
FW="$(dirname "$HERE")"
OUT="${TMPDIR:-/tmp}/mtb_fw_tests"
mkdir -p "$OUT"

CXX="${CXX:-g++}"
FLAGS=(-std=gnu++17 -O1 -Wall -Wextra -Wno-unused-parameter
       -I "$HERE/stubs" -I "$FW/include" -I "$FW/src")

echo "== syntax check =="
"$CXX" "${FLAGS[@]}" -fsyntax-only "$FW/src/main.cpp"

echo "== build + run behaviour tests =="
"$CXX" "${FLAGS[@]}" -I "$HERE" -o "$OUT/tests" "$HERE/firmware_host_tests.cpp"
"$OUT/tests"
