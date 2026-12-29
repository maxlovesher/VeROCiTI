"""
calibrate.py - choose the association thresholds (tau, delta) on held-out synthetic reads.
==========================================================================================
The paper requires tau and delta to be calibrated on data separate from the test runs, and
never tuned after looking at test outcomes (IV-D). This script:

  1. generates calibration reads with seeds 1000-1999 (positives: the mission plate read through
     the OCR channel; hard negatives: a different valid plate one confusable character away;
     easy negatives: random plates), at several OCR error rates;
  2. scores them with plausibility switched OFF (text evidence only: the worst case, where the
     route/time check gives no help);
  3. picks the (tau, delta) with the highest positive acceptance subject to a false-acceptance
     rate on hard negatives of at most TARGET_FAR_LOOKALIKE;
  4. reports the chosen point on a second, disjoint set (seeds 2000-2999);
  5. writes corridor/calibration.json, which association.Associator loads by default.

The experiment runs use seeds 1-30 for traffic and never touch these seeds.
Simulated reads only: these numbers are NOT real ANPR accuracy.

    python research/calibrate.py
"""

import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from corridor import association as A  # noqa: E402
from corridor import plates  # noqa: E402

TARGET_FAR_LOOKALIKE = 0.005
ERROR_RATES = [0.01, 0.03, 0.05, 0.10]
PER_SEED = 4


def make_set(seeds):
    pos, hard, easy = [], [], []
    for seed in seeds:
        rng = random.Random(seed)
        for err in ERROR_RATES:
            ch = plates.OCRChannel(char_error=err, unreadable=0.0)
            for _ in range(PER_SEED):
                p = plates.random_plate(rng)
                pos.append((p, ch.read(p, rng)))
                hard.append((p, ch.read(plates.lookalike(p, rng), rng)))
                easy.append((p, ch.read(plates.random_plate(rng), rng)))
    return pos, hard, easy


def score_all(samples):
    assoc = A.Associator(tau=0.0, delta=0.0, use_plausibility=False)
    out = []
    for plate, (read, confs) in samples:
        mc = A.MissionContext("M", plate, ["J"], None, None, 0.0, 1e9)
        obs = A.Observation(1.0, "J", "J", read, confs)
        r = assoc.associate(obs, [mc], {}, 200.0)
        out.append((r["s1"], r["s2"]))
    return out


def rate(scores, tau, delta):
    if not scores:
        return 0.0
    return sum(1 for s1, s2 in scores if s1 >= tau and s1 - s2 >= delta) / len(scores)


def main():
    cal = [score_all(s) for s in make_set(range(1000, 2000))]
    best = None
    for ti in range(5, 50):
        tau = round(ti * 0.02, 2)
        for di in range(0, 19):
            delta = round(di * 0.05, 2)
            far_hard = rate(cal[1], tau, delta)
            if far_hard > TARGET_FAR_LOOKALIKE:
                continue
            rec = rate(cal[0], tau, delta)
            key = (rec, -far_hard, tau, delta)
            if best is None or key > best[0]:
                best = (key, tau, delta, far_hard, rate(cal[2], tau, delta))
    _, tau, delta, far_hard, far_easy = best
    held = [score_all(s) for s in make_set(range(2000, 3000))]
    result = {
        "tau": tau,
        "delta": delta,
        "target_far_lookalike": TARGET_FAR_LOOKALIKE,
        "calibration": {"recall": round(rate(cal[0], tau, delta), 4), "far_lookalike": round(far_hard, 5),
                        "far_random": round(far_easy, 6), "n_per_class": len(cal[0])},
        "held_out": {"recall": round(rate(held[0], tau, delta), 4),
                     "far_lookalike": round(rate(held[1], tau, delta), 5),
                     "far_random": round(rate(held[2], tau, delta), 6), "n_per_class": len(held[0])},
        "seeds": {"calibration": [1000, 1999], "held_out": [2000, 2999]},
        "error_rates": ERROR_RATES,
        "note": "simulated OCR reads only; plausibility off (text evidence alone)",
    }
    with open(A.CALIBRATION_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
