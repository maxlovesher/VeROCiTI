"""
association.py - confidence-aware plate-to-mission association with abstention (paper IV-D).
=============================================================================================
For one camera observation o (plate read + per-character OCR confidence, camera junction,
time) and the set of ACTIVE missions, compute a calibrated score S(m | o) for every mission
and for the "null" explanation (the vehicle is some other, non-mission vehicle). Accept only
if

        S1 >= tau   and   S1 - S2 >= delta

where S1 is the best mission score and S2 the best competing explanation (another mission or
the null). Otherwise abstain (ambiguous -> operator review) or reject (nothing close).

Why this and not fuzzy matching: prototype/plate_match.py treats 8/B, 0/O and 1/I as equal
and accepts at 85% similarity, so a *different, valid* plate one confusable character away
from an enrolled ambulance (OD02OB1234 vs OD02DB1234) is accepted outright. Here a
confusion only counts as evidence for the mission when the OCR itself was unsure about that
character, and the null hypothesis "the read is correct, so this is a different vehicle"
competes directly.

Likelihood of read r (confidences c) given true plate q, per character:
    r_i == q_i               -> c_i
    r_i confusable with q_i  -> (1 - c_i) * W_CONF
    otherwise                -> (1 - c_i) * W_OTHER
Score: S_m = pi_m L(r|p_m) / (sum_k pi_k L(r|p_k) + PI_NULL L_null(r) + KAPPA)
pi_m is the route/time plausibility of the observation under mission m (1.0 when the
plausibility check is ablated); KAPPA is a floor for explanations the model doesn't cover.
"""

import json
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from . import plates

W_CONF = 0.7      # share of a misread that goes to a visually similar character
W_OTHER = 0.012   # ~0.3 spread over the ~25 other characters of the class
PI_NULL = 1.0
KAPPA = 0.01
REJECT_BELOW = 0.05

CALIBRATION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calibration.json")
DEFAULT_TAU, DEFAULT_DELTA = 0.80, 0.30


def load_thresholds() -> Dict[str, float]:
    if os.path.exists(CALIBRATION_FILE):
        with open(CALIBRATION_FILE, encoding="utf-8") as f:
            cal = json.load(f)
        return {"tau": float(cal["tau"]), "delta": float(cal["delta"])}
    return {"tau": DEFAULT_TAU, "delta": DEFAULT_DELTA}


def _char_lik(r: str, c: float, q: str) -> float:
    if r == q:
        return c
    if q in plates.CONFUSABLE.get(r, ()):
        return (1.0 - c) * W_CONF
    return (1.0 - c) * W_OTHER


def likelihood(read: str, confs: Sequence[float], plate: str) -> float:
    if len(read) != len(plate):
        return 0.0
    out = 1.0
    for r, c, q in zip(read, confs, plate):
        out *= _char_lik(r, c, q)
    return out


def null_likelihood(read: str, confs: Sequence[float], mission_plates: Sequence[str]) -> float:
    """
    Likelihood of the read under the best *valid, non-mission* plate: keep each character if
    it fits the format, otherwise the best class-valid substitute. If that plate is itself a
    mission plate, take the best single-character deviation from it instead.
    """
    if len(read) != len(plates.FORMAT):
        return 0.0
    per_pos = []   # for each position: the best two (lik, char), best first
    for r, c, cls in zip(read, confs, plates.FORMAT):
        options = sorted(((_char_lik(r, c, ch), ch) for ch in plates.class_chars(cls)), reverse=True)
        per_pos.append(options[:2])
    best = "".join(opts[0][1] for opts in per_pos)
    lik = 1.0
    for opts in per_pos:
        lik *= opts[0][0]
    if best not in set(mission_plates):
        return lik
    # best explanation is a mission plate: the null needs at least one more deviation
    alt = 0.0
    for opts in per_pos:
        if opts[0][0] > 0:
            alt = max(alt, lik / opts[0][0] * opts[1][0])
    return alt


@dataclass
class Observation:
    t: float
    camera: str            # camera id, here the junction id it watches
    junction: str
    read: Optional[str]    # None = unreadable
    confs: Optional[List[float]]
    road: Optional[str] = None      # approach the vehicle was on
    track: Optional[str] = None     # camera-local track id (links this read to the later passage event)
    true_id: Optional[str] = None   # ground truth for evaluation only - never used by the matcher


@dataclass
class MissionContext:
    """What the associator knows about one ACTIVE mission."""
    mission_id: str
    plate: str
    route: List[str]                 # remaining planned junctions, next first
    last_junction: Optional[str]
    last_time: Optional[float]
    valid_from: float
    valid_until: float
    # metres from the last evidence point to each upcoming on-route camera (exact route geometry);
    # cameras not listed fall back to hop count x link length from last_junction
    dist_to_camera_m: Optional[Dict[str, float]] = None


V_MAX_MPS = 20.0   # no road vehicle in this network covers ground faster than this
V_MIN_MPS = 2.0    # slower than this on average means stuck or diverted


def plausibility(obs: Observation, m: MissionContext, hops: Dict[str, Dict[str, int]], link_m: float) -> float:
    """Route x time plausibility in [0, 1]. Outside the mission's validity window it is 0 (hard gate)."""
    if not (m.valid_from <= obs.t < m.valid_until):
        return 0.0
    if obs.junction in m.route:
        route_term = 1.0
    elif any(hops.get(obs.junction, {}).get(j, 99) <= 1 for j in m.route):
        route_term = 0.5      # one junction off the plan: a diversion, possible but less likely
    else:
        route_term = 0.1
    time_term = 1.0
    if m.last_time is not None:
        dist = (m.dist_to_camera_m or {}).get(obs.junction)
        if dist is None and m.last_junction is not None:
            d = hops.get(m.last_junction, {}).get(obs.junction)
            dist = None if d is None else d * link_m
        dt = obs.t - m.last_time
        if dist is None:
            time_term = 0.1
        elif dt < 0.7 * max(0.0, dist) / V_MAX_MPS:
            time_term = 0.02  # faster than physically possible between the two sightings
        elif dt > max(0.0, dist) / V_MIN_MPS + 2 * link_m / V_MIN_MPS:
            time_term = 0.5   # much later than expected: stale but possible
    return route_term * time_term


class Associator:
    def __init__(self, tau: Optional[float] = None, delta: Optional[float] = None, use_plausibility: bool = True,
                 use_margin: bool = True):
        th = load_thresholds()
        self.tau = th["tau"] if tau is None else tau
        self.delta = th["delta"] if delta is None else delta
        self.use_plausibility = use_plausibility
        self.use_margin = use_margin

    def score(self, obs: Observation, missions: List[MissionContext], hops, link_m: float) -> Optional[Dict]:
        if not obs.read or not obs.confs or len(obs.read) != len(plates.FORMAT):
            return None
        liks, priors = {}, {}
        for m in missions:
            if self.use_plausibility:
                priors[m.mission_id] = plausibility(obs, m, hops, link_m)
            else:
                priors[m.mission_id] = 1.0 if m.valid_from <= obs.t < m.valid_until else 0.0
            liks[m.mission_id] = likelihood(obs.read, obs.confs, m.plate)
        l_null = null_likelihood(obs.read, obs.confs, [m.plate for m in missions])
        denom = sum(priors[k] * liks[k] for k in liks) + PI_NULL * l_null + KAPPA
        return {"scores": {k: priors[k] * liks[k] / denom for k in liks}, "s_null": PI_NULL * l_null / denom}

    def associate(self, obs: Observation, missions: List[MissionContext], hops, link_m: float) -> Dict:
        res = self.score(obs, missions, hops, link_m)
        if res is None:
            return {"decision": "UNREADABLE", "mission_id": None, "candidate": None, "s1": 0.0, "s2": 0.0}
        scores, s_null = res["scores"], res["s_null"]
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        if not ranked:
            return {"decision": "REJECT", "mission_id": None, "candidate": None, "s1": 0.0, "s2": s_null}
        best_id, s1 = ranked[0]
        s2 = max([s_null] + [s for _, s in ranked[1:]])
        if s1 < REJECT_BELOW:
            decision = "REJECT"
        elif s1 >= self.tau and (not self.use_margin or s1 - s2 >= self.delta):
            decision = "ACCEPT"
        else:
            decision = "ABSTAIN"
        return {"decision": decision, "mission_id": best_id if decision == "ACCEPT" else None,
                "candidate": best_id, "s1": s1, "s2": s2}
