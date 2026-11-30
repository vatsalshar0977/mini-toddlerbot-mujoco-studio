"""
ML Brain #3: 100% From-Scratch Social Companion Contextual Bandit.
------------------------------------------------------------------
Learns which social behavior (wave, happy chirp/nod, step closer, curious head tilt)
you enjoy most in each situation using ONLY your TTP223 head-touch pats as rewards!

Contexts (4 real sensor states):
  0: person_close     (Vision CNN sees you nearby!)
  1: person_far       (Vision CNN sees you far away!)
  2: person_offcenter (Vision CNN spots you to the side!)
  3: idle_alone       (Nobody in view)

Actions (4 companion reactions):
  0: wave_friendly      (Waves right arm + happy OLED eyes ^ ^)
  1: happy_chirp_nod    (Excited double nod + piezo chirp + sparkling eyes * *)
  2: step_closer        (Walks eagerly toward you + curious eyes o o)
  3: curious_head_tilt  (Tilts head playfully + blinking eyes - -)

Usage (standalone training demo):
    python ml/social_bandit.py --simulate 150
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BANDIT_PATH = PROJECT_ROOT / "models" / "social_bandit.json"

CONTEXTS: List[str] = [
    "person_close",
    "person_far",
    "person_offcenter",
    "idle_alone",
]

ACTIONS: List[str] = [
    "wave_friendly",
    "happy_chirp_nod",
    "step_closer",
    "curious_head_tilt",
]

OLED_MOODS: Dict[str, str] = {
    "wave_friendly": "HAPPY",
    "happy_chirp_nod": "EXCITED",
    "step_closer": "CURIOUS",
    "curious_head_tilt": "BLINK",
}


class SocialContextualBandit:
    """
    UCB1 + incremental Q-table contextual bandit learned completely from scratch.
    Persists Q-values, visit counts, and interaction log to JSON.
    """

    def __init__(
        self,
        save_path: Path = DEFAULT_BANDIT_PATH,
        alpha: float = 0.25,
        ucb_c: float = 0.65,
        seed: int = 42,
    ) -> None:
        self.save_path = Path(save_path)
        self.alpha = float(alpha)
        self.ucb_c = float(ucb_c)
        self.rng = np.random.default_rng(seed)

        self.q_table = np.zeros((len(CONTEXTS), len(ACTIONS)), dtype=np.float64)
        self.counts = np.zeros((len(CONTEXTS), len(ACTIONS)), dtype=np.int64)
        self.total_pats = 0
        self.total_episodes = 0
        self.last_context: Optional[int] = None
        self.last_action: Optional[int] = None

        if self.save_path.exists():
            self.load()

    @staticmethod
    def infer_context(vis_prob: float, x_norm: float, size_norm: float) -> int:
        """Map live Vision CNN detection into one of the 4 discrete contexts."""
        if vis_prob < 0.45:
            return 3  # idle_alone
        if abs(x_norm) > 0.35:
            return 2  # person_offcenter
        if size_norm >= 0.26:
            return 0  # person_close
        return 1  # person_far

    def select_action(self, context_id: int, explore: bool = True) -> int:
        """Pick an action using UCB1 exploration so untried tricks get tested first."""
        c = int(context_id)
        if explore:
            untried = np.where(self.counts[c] == 0)[0]
            if len(untried) > 0:
                act = int(self.rng.choice(untried))
            else:
                total_c = max(1, int(self.counts[c].sum()))
                bonuses = self.ucb_c * np.sqrt(math.log(total_c + 1.0) / self.counts[c])
                act = int(np.argmax(self.q_table[c] + bonuses))
        else:
            act = int(np.argmax(self.q_table[c]))

        self.last_context = c
        self.last_action = act
        return act

    def update(self, reward: float, context_id: Optional[int] = None, action_id: Optional[int] = None) -> None:
        """Update Q-value from a head-touch pat (+1.0) or no-pat timeout (-0.05)."""
        c = self.last_context if context_id is None else int(context_id)
        a = self.last_action if action_id is None else int(action_id)
        if c is None or a is None:
            return

        self.counts[c, a] += 1
        # Running step-size (decays gracefully while staying adaptable to new preferences!)
        lr = max(self.alpha, 1.0 / self.counts[c, a])
        self.q_table[c, a] += lr * (float(reward) - self.q_table[c, a])
        self.total_episodes += 1
        if reward > 0.5:
            self.total_pats += 1

    def best_action_name(self, context_id: int) -> str:
        return ACTIONS[int(np.argmax(self.q_table[int(context_id)]))]

    def summary_table(self) -> str:
        lines = ["Context            | " + " | ".join(f"{a[:11]:>11s}" for a in ACTIONS) + " | Favorite"]
        lines.append("-" * len(lines[0]))
        for ci, cname in enumerate(CONTEXTS):
            vals = " | ".join(f"{self.q_table[ci, ai]:+6.2f} ({self.counts[ci, ai]:2d})" for ai in range(len(ACTIONS)))
            lines.append(f"{cname:18s} | {vals} | {self.best_action_name(ci)}")
        return "\n".join(lines)

    def save(self) -> None:
        self.save_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "contexts": CONTEXTS,
            "actions": ACTIONS,
            "q_table": np.round(self.q_table, 4).tolist(),
            "counts": self.counts.tolist(),
            "total_pats": int(self.total_pats),
            "total_episodes": int(self.total_episodes),
        }
        self.save_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load(self) -> None:
        data = json.loads(self.save_path.read_text(encoding="utf-8"))
        self.q_table = np.array(data["q_table"], dtype=np.float64)
        self.counts = np.array(data["counts"], dtype=np.int64)
        self.total_pats = int(data.get("total_pats", 0))
        self.total_episodes = int(data.get("total_episodes", 0))

    def reset(self) -> None:
        self.q_table[:] = 0.0
        self.counts[:] = 0
        self.total_pats = 0
        self.total_episodes = 0
        self.last_context = None
        self.last_action = None


def simulate_head_pat_training(num_interactions: int = 160, save: bool = True) -> Tuple[SocialContextualBandit, float]:
    """
    Simulate an owner training Mini-ToddlerBot via head pats to verify bandit convergence.
    Simulated owner preferences:
      - person_close     -> loves wave_friendly (0) or happy_chirp_nod (1)
      - person_far       -> loves step_closer (2)
      - person_offcenter -> loves curious_head_tilt (3)
      - idle_alone       -> loves happy_chirp_nod (1)
    """
    bandit = SocialContextualBandit(save_path=DEFAULT_BANDIT_PATH)
    bandit.reset()

    owner_pat_prob = np.array(
        [
            [0.90, 0.70, 0.10, 0.20],  # person_close -> prefers wave_friendly
            [0.20, 0.15, 0.92, 0.15],  # person_far -> prefers step_closer
            [0.25, 0.20, 0.30, 0.88],  # person_offcenter -> prefers curious_head_tilt
            [0.15, 0.85, 0.10, 0.35],  # idle_alone -> prefers happy_chirp_nod
        ]
    )

    rng = np.random.default_rng(7)
    early_hits, late_hits = [], []
    for step in range(num_interactions):
        ctx = int(rng.integers(0, len(CONTEXTS)))
        act = bandit.select_action(ctx, explore=True)
        patted = rng.random() < owner_pat_prob[ctx, act]
        reward = 1.0 if patted else -0.05
        bandit.update(reward, ctx, act)
        if step < 30:
            early_hits.append(float(patted))
        elif step >= num_interactions - 40:
            late_hits.append(float(patted))

    if save:
        bandit.save()
    return bandit, float(np.mean(late_hits) - np.mean(early_hits))


def main() -> None:
    parser = argparse.ArgumentParser(description="Train / inspect Mini-ToddlerBot Social Contextual Bandit")
    parser.add_argument("--simulate", type=int, default=160, help="Simulated pat interactions to run")
    args = parser.parse_args()

    print("=" * 72)
    print("  MINI-TODDLERBOT ML BRAIN #3: SOCIAL CONTEXTUAL BANDIT (TTP223 PATS)")
    print("=" * 72)
    bandit, gain = simulate_head_pat_training(args.simulate, save=True)
    print(bandit.summary_table())
    print(f"\n[OK] Pat success gain (late vs early): {gain:+.1%} | Saved -> {bandit.save_path}")


if __name__ == "__main__":
    main()
