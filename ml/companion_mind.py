"""
Human-Like Companion Mind: Emotions, Feelings, Needs & Homeostasis
------------------------------------------------------------------
Models Mini-ToddlerBot's internal psychological & physiological state:
  - Needs (0..100%):
      * energy    : drains while walking/acting; triggers SEEK_CHARGER below 22%,
                    recharges on the green wireless charging dock at (-0.35, -0.35).
      * affection : boosted by head pats (P / TTP223) and seeing you; decays slowly.
      * curiosity : rises when idle/exploring; satisfied by tracking & approaching targets.
      * social    : rises when alone; triggers attention-seeking chirps/waves.
  - Emotions / Moods:
      HAPPY, EXCITED, AFFECTIONATE, CURIOUS, TIRED, CHARGING, LONELY, STARTLED
  - Integrates with SocialContextualBandit to pick & learn your favorite behaviors!
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Tuple

import numpy as np

from ml.social_bandit import ACTIONS, SocialContextualBandit

DOCK_POS = (-0.35, -0.35)
DOCK_RADIUS = 0.14


@dataclass
class CompanionMind:
    energy: float = 88.0
    affection: float = 65.0
    curiosity: float = 70.0
    boredom: float = 15.0

    mood: str = "CURIOUS"
    status_text: str = "Exploring room..."
    is_charging: bool = False
    seeking_charger: bool = False
    startle_timer: float = 0.0
    pat_glow_timer: float = 0.0

    bandit: SocialContextualBandit = field(default_factory=SocialContextualBandit)

    def on_head_pat(self) -> str:
        """Called when TTP223 head touch sensor is patted."""
        self.affection = min(100.0, self.affection + 22.0)
        self.boredom = max(0.0, self.boredom - 30.0)
        self.pat_glow_timer = 2.0
        self.bandit.update(+1.0)
        self.bandit.save()
        self.mood = "AFFECTIONATE"
        self.status_text = "Loved that head pat! (+Affection)"
        return self.mood

    def on_sudden_push(self, roll: float, pitch: float, gyro_mag: float) -> None:
        """Trigger STARTLED emotion if pushed hard."""
        if gyro_mag > 3.2 or abs(roll) > 0.35 or abs(pitch) > 0.35:
            self.startle_timer = 1.4
            self.mood = "STARTLED"
            self.status_text = "Whoa! Catching balance!"

    def step(
        self,
        dt: float,
        robot_xy: Tuple[float, float],
        speed_cmd: float,
        vis_prob: float,
        x_norm: float,
        size_norm: float,
    ) -> Dict[str, object]:
        """Update needs, emotions, and autonomous charging/social decisions."""
        dist_to_dock = math.hypot(robot_xy[0] - DOCK_POS[0], robot_xy[1] - DOCK_POS[1])

        # 1. Energy & Charging Homeostasis
        if dist_to_dock <= DOCK_RADIUS and (self.seeking_charger or self.energy < 95.0):
            self.is_charging = True
            self.energy = min(100.0, self.energy + 12.0 * dt)
            if self.energy >= 95.0:
                self.seeking_charger = False
                self.is_charging = False
        else:
            self.is_charging = False
            drain = (0.45 + 1.15 * abs(speed_cmd)) * dt
            self.energy = max(0.0, self.energy - drain)
            if self.energy <= 22.0:
                self.seeking_charger = True

        # 2. Psychological Needs
        if vis_prob > 0.50:
            self.boredom = max(0.0, self.boredom - 4.0 * dt)
            self.curiosity = min(100.0, self.curiosity + 2.0 * dt)
        else:
            self.boredom = min(100.0, self.boredom + 3.0 * dt)
            self.affection = max(0.0, self.affection - 0.8 * dt)

        if self.startle_timer > 0.0:
            self.startle_timer = max(0.0, self.startle_timer - dt)
        if self.pat_glow_timer > 0.0:
            self.pat_glow_timer = max(0.0, self.pat_glow_timer - dt)

        # 3. Determine Dominant Emotion / Mood
        if self.startle_timer > 0.0:
            self.mood = "STARTLED"
            self.status_text = "Whoa! Stabilizing..."
        elif self.is_charging:
            self.mood = "CHARGING"
            self.status_text = f"Charging on dock ({self.energy:.0f}%)"
        elif self.seeking_charger:
            self.mood = "TIRED"
            self.status_text = f"Low battery ({self.energy:.0f}%) -> Walking to dock"
        elif self.pat_glow_timer > 0.0:
            self.mood = "AFFECTIONATE"
            self.status_text = "Happy & affectionate!"
        elif vis_prob > 0.55 and size_norm > 0.25:
            self.mood = "EXCITED"
            self.status_text = "Found you! Excited!"
        elif vis_prob > 0.45:
            self.mood = "CURIOUS"
            self.status_text = "Tracking target..."
        elif self.boredom > 65.0:
            self.mood = "LONELY"
            self.status_text = "Bored... pat my head!"
        else:
            self.mood = "HAPPY"
            self.status_text = "Content & alert"

        # 4. Compute Navigation Target if Seeking Charger
        nav_turn = 0.0
        nav_speed = 0.0
        if self.seeking_charger and not self.is_charging:
            nav_speed = 0.90
            # Simple proportional heading toward dock
            dx = DOCK_POS[0] - robot_xy[0]
            dy = DOCK_POS[1] - robot_xy[1]
            nav_turn = float(np.clip(math.atan2(dy, dx) * 0.4, -0.7, 0.7))

        return {
            "mood": self.mood,
            "status": self.status_text,
            "energy": self.energy,
            "affection": self.affection,
            "curiosity": self.curiosity,
            "boredom": self.boredom,
            "is_charging": self.is_charging,
            "seeking_charger": self.seeking_charger,
            "nav_speed": nav_speed,
            "nav_turn": nav_turn,
            "dist_to_dock": dist_to_dock,
        }
