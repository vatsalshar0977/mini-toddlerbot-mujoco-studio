"""
Expressive 128x64 SSD1306 OLED Face Renderer
-------------------------------------------
Renders lifelike animated robot eyes + emotion status + battery bar
matching the 0.96" I2C OLED on the physical Mini-ToddlerBot!
"""

from __future__ import annotations

import math
import cv2
import numpy as np


def render_oled_face(
    mood: str,
    sim_time: float,
    energy: float,
    affection: float,
    subtitle: str = "",
    scale: int = 3,
) -> np.ndarray:
    """Return an RGB BGR-ready image of the 128x64 OLED display."""
    w, h = 128, 64
    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    cyan = (255, 225, 40)     # BGR bright cyan
    amber = (40, 190, 255)    # BGR warm amber
    green = (100, 255, 120)   # BGR charging green
    pink = (180, 110, 255)    # BGR affection pink

    color = cyan
    if mood in ("TIRED", "STARTLED"):
        color = amber
    elif mood == "CHARGING":
        color = green
    elif mood == "AFFECTIONATE":
        color = pink

    # Subtle periodic natural blink every ~4.2 seconds
    blink = (sim_time % 4.2) > 4.05

    lx, rx, ey = 40, 88, 26

    if blink and mood not in ("STARTLED", "CHARGING"):
        cv2.line(canvas, (lx - 11, ey), (lx + 11, ey), color, 2)
        cv2.line(canvas, (rx - 11, ey), (rx + 11, ey), color, 2)
    elif mood == "HAPPY" or mood == "AFFECTIONATE":
        # Happy ^ ^ arcs
        cv2.ellipse(canvas, (lx, ey + 4), (11, 10), 0, 190, 350, color, 2)
        cv2.ellipse(canvas, (rx, ey + 4), (11, 10), 0, 190, 350, color, 2)
        if mood == "AFFECTIONATE":
            # Little floating heart/sparkle
            cv2.circle(canvas, (64, 16), 2, pink, -1)
    elif mood == "EXCITED":
        # Big sparkling eyes
        cv2.circle(canvas, (lx, ey), 12, color, -1)
        cv2.circle(canvas, (rx, ey), 12, color, -1)
        cv2.circle(canvas, (lx - 3, ey - 3), 3, (0, 0, 0), -1)
        cv2.circle(canvas, (rx - 3, ey - 3), 3, (0, 0, 0), -1)
    elif mood == "STARTLED":
        # Wide O O eyes
        cv2.circle(canvas, (lx, ey), 12, color, 2)
        cv2.circle(canvas, (rx, ey), 12, color, 2)
        cv2.circle(canvas, (lx, ey), 3, color, -1)
        cv2.circle(canvas, (rx, ey), 3, color, -1)
    elif mood == "TIRED" or mood == "CHARGING":
        # Half-closed sleepy/charging eyes
        cv2.ellipse(canvas, (lx, ey), (11, 6), 0, 0, 180, color, 2)
        cv2.ellipse(canvas, (rx, ey), (11, 6), 0, 0, 180, color, 2)
        if mood == "CHARGING":
            # Lightning bolt in center
            pts = np.array([[66, 12], [60, 22], [65, 22], [61, 32], [69, 20], [64, 20]], np.int32)
            cv2.fillPoly(canvas, [pts], green)
    elif mood == "LONELY":
        # Looking side-to-side
        dx = int(4 * math.sin(1.8 * sim_time))
        cv2.rectangle(canvas, (lx - 10, ey - 9), (lx + 10, ey + 9), color, 2)
        cv2.rectangle(canvas, (rx - 10, ey - 9), (rx + 10, ey + 9), color, 2)
        cv2.circle(canvas, (lx + dx, ey), 4, color, -1)
        cv2.circle(canvas, (rx + dx, ey), 4, color, -1)
    else:  # CURIOUS
        cv2.circle(canvas, (lx, ey), 10, color, -1)
        cv2.circle(canvas, (rx, ey), 10, color, -1)
        cv2.circle(canvas, (lx + 2, ey - 2), 3, (20, 20, 20), -1)
        cv2.circle(canvas, (rx + 2, ey - 2), 3, (20, 20, 20), -1)

    # Top-right mini battery bar
    bx, by = 104, 4
    cv2.rectangle(canvas, (bx, by), (bx + 18, by + 8), color, 1)
    cv2.rectangle(canvas, (bx + 18, by + 2), (bx + 20, by + 6), color, -1)
    fill_w = max(1, int(14 * np.clip(energy / 100.0, 0.0, 1.0)))
    cv2.rectangle(canvas, (bx + 2, by + 2), (bx + 2 + fill_w, by + 6), color, -1)

    # Bottom status line
    cv2.line(canvas, (4, 48), (124, 48), (60, 60, 60), 1)
    text = subtitle[:20] if subtitle else mood
    cv2.putText(canvas, text, (6, 59), cv2.FONT_HERSHEY_SIMPLEX, 0.34, color, 1, cv2.LINE_AA)

    if scale > 1:
        canvas = cv2.resize(canvas, (w * scale, h * scale), interpolation=cv2.INTER_NEAREST)
    return canvas
