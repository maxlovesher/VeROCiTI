"""
controllers.py - the corridor controllers compared in the paper (V-B).
======================================================================
B0  fixed-time signals, no emergency priority at all.
B1  VeROCiTI's existing green corridor, moved onto the grid with its own rules intact:
      * dispatch of an enrolled ambulance -> fewest-hops route (ambulance.shortest_path), fixed;
      * ETA-triggered pre-emption with the early-start queue allowance (ambulance.should_trigger);
      * one emergency direction per junction, earliest arrival first, then severity, then dispatch
        order, handed over only if a rival is clearly sooner (agent.MultiAgentCoordinator rules);
      * camera plate matching with prototype/plate_match.py (fuzzy, >= 0.85, confusable = equal);
        an enrolled plate seen at a junction that isn't on a dispatched trip triggers a local
        pre-emption there, as the physical demo board does when it sees the ambulance card.
P   the proposed controller: everything B1 does for ordinary traffic, plus
      * authorisation: priority only for an ACTIVE mission in the registry (mission.py),
        including operator-created missions for private patient vehicles;
      * association with abstention (association.py) instead of fuzzy matching;
      * weighted route cost with re-routing around incidents and queues (routing.py);
      * downstream flush: if the road past a claimed junction is filling, claim the next
        junction too, so the ambulance isn't released into a queue it can't clear;
      * priority-aware arbitration (verified priority class first, then arrival);
      * a safety gateway: never truncate a green below SAFE_MIN_GREEN_S;
      * bounded look-ahead: no pre-emption further than LOOKAHEAD junctions past the last
        confirmed sighting (don't guess where an unseen vehicle is);
      * explicit closure: ARRIVAL_PENDING on the destination geofence, CLOSED on confirmation.
    Each of these can be switched off for the ablation study.

Both B1 and P estimate the emergency vehicle's position the same way (Track): last camera
evidence plus dead reckoning at V_EST, with a junction released on an attributed passage
event or, failing that, a timeout. Ground-truth vehicle ids from the simulator are used only
for evaluation bookkeeping (who caused a pre-emption, perception counts), never in a decision.
"""

import os
import sys
from collections import defaultdict
from typing import Dict, List, Optional

from . import routing
from .association import Associator, MissionContext, Observation
from .mission import MissionRegistry, MissionState
from .sim import CAMERA_OFFSET_M, DECISION_S, SAFE_MIN_GREEN_S, STOP_BACK_M

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (os.path.join(REPO, "city flow model"), os.path.join(REPO, "prototype")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ambulance  # noqa: E402  (VeROCiTI Feature 11)
import plate_match  # noqa: E402  (VeROCiTI Feature 18)

V_EST = 10.0                 # m/s assumed between sightings (both controllers)
LEAD_S = 15.0                # MultiAgentCoordinator.EMERGENCY_LEAD_TIME_S
HEADWAY_S = 2.0              # MultiAgentCoordinator.DISCHARGE_HEADWAY_S
HANDOVER_S = 5.0             # MultiAgentCoordinator.AMBULANCE_HANDOVER_MARGIN_S
RELEASE_TIMEOUT_S = 24.0     # release an unconfirmed junction this long after its estimated passing
LOCAL_HOLD_S = 30.0          # B1: camera-triggered local pre-emption lasts at most this long
FLUSH_MARGIN_VEH = 2         # P: receiving road must have room for the released queue + ambulance + this
FLUSH_DEPTH = 2
LOOKAHEAD = 3                # P: junctions past the last confirmed sighting
REROUTE_EVERY_S = 15.0
REROUTE_GAIN = 0.70          # switch only if the new tail costs < 70% of the current one, or the current is blocked
PRIVATE_OPERATOR_DELAY_S = 20.0
CLOSE_CONFIRM_S = 60.0


class Track:
    """The controller's belief about one emergency vehicle on a planned route."""

    def __init__(self, key, cause, spec_id, plate, nodes, priority, seq, t, link_m):
        self.key, self.cause, self.spec_id, self.plate = key, cause, spec_id, plate
        self.nodes = list(nodes)
        self.priority, self.seq = priority, seq
        self.link_m = link_m
        self.s_obs, self.t_obs = 0.0, t          # position along the route (m) at the last evidence
        self.confirmed_idx = 0                   # route index of the last junction we have evidence for
        self.cleared = set()
        self.last_reroute = t

    def pos(self, i: int) -> float:
        return i * self.link_m

    def s_hat(self, t: float) -> float:
        return self.s_obs + V_EST * max(0.0, t - self.t_obs)

    def eta(self, i: int, t: float) -> float:
        return max(0.0, self.pos(i) - self.s_hat(t)) / V_EST

    def see_approach(self, i: int, t: float):
        self.s_obs, self.t_obs = self.pos(i) - STOP_BACK_M - CAMERA_OFFSET_M, t
        self.confirmed_idx = max(self.confirmed_idx, i)

    def see_passage(self, i: int, t: float):
        self.s_obs, self.t_obs = self.pos(i) + 5.0, t
        self.confirmed_idx = max(self.confirmed_idx, i)
        for k in range(1, i + 1):
            self.cleared.add(k)

    def auto_release(self, t: float):
        s = self.s_hat(t)
        for i in range(1, len(self.nodes) - 1):
            if i not in self.cleared and s >= self.pos(i) + V_EST * RELEASE_TIMEOUT_S:
                self.cleared.add(i)

    def ahead(self) -> List[int]:
        """Route indices of junctions not yet cleared (the destination boundary node excluded)."""
        return [i for i in range(1, len(self.nodes) - 1) if i not in self.cleared]

    def index_of(self, junction: str) -> Optional[int]:
        for i in range(1, len(self.nodes) - 1):
            if self.nodes[i] == junction and i not in self.cleared:
                return i
        return None


class BaseController:
    name = "base"
    adaptive = True

    def __init__(self, fleet_plates: List[str] = ()):
        self.fleet_plates = list(fleet_plates)
        self.sim = None
        self.tracks: Dict[str, Track] = {}
        self.track_of_obs: Dict[str, str] = {}
        self.holder: Dict[str, str] = {}
        self.seq = 0
        self.perc = defaultdict(int)

    # --- simulator hooks ---
    def attach(self, sim):
        self.sim = sim

    def prepare(self, specs):
        pass

    def dispatch(self, spec, t) -> List[str]:
        return self.bfs_route(spec)

    def observe(self, obs: Observation):
        pass

    def passage(self, track_id: str, junction: str, t: float):
        key = self.track_of_obs.pop(track_id, None)
        tr = self.tracks.get(key) if key else None
        if tr:
            i = tr.index_of(junction)
            if i is not None:
                tr.see_passage(i, t)

    def arrived(self, spec_id: str, t: float):
        pass

    def tick(self, t: float):
        pass

    def perception_summary(self) -> Dict:
        return dict(self.perc)

    # --- shared pieces ---
    def bfs_route(self, spec) -> List[str]:
        g = self.sim.grid
        o, d = g.boundary_junction(spec.origin), g.boundary_junction(spec.dest)
        path = ambulance.shortest_path(o, d, g.junction_adjacency)
        return [spec.origin] + path + [spec.dest]

    def phase_at(self, tr: Track, i: int) -> str:
        return self.sim.grid.road_phase[self.sim.grid.road(tr.nodes[i - 1], tr.nodes[i])]

    def queue_on(self, junction: str, phase: str) -> int:
        return self.sim.agents[junction].local_obs.get(phase, {}).get("queue_length", 0)

    def eta_claims(self, tr: Track, t: float, max_idx: Optional[int] = None) -> List[Dict]:
        out = []
        for i in tr.ahead():
            if max_idx is not None and i > max_idx:
                break
            j, ph = tr.nodes[i], self.phase_at(tr, i)
            eta = tr.eta(i, t)
            if ambulance.should_trigger(eta, LEAD_S, self.queue_on(j, ph), HEADWAY_S):
                out.append({"j": j, "phase": ph, "eta": eta, "tr": tr, "i": i})
        return out

    def arbitrate(self, claims: Dict[str, List[Dict]], key_fn, gate=None):
        for j in set(self.holder) | set(claims):
            entries = claims.get(j, [])
            if not entries:
                self.holder.pop(j, None)
                self.sim.set_emergency(j, None)
                continue
            best = min(entries, key=key_fn)
            held = next((c for c in entries if c["tr"].key == self.holder.get(j)), None)
            if held is None:
                chosen = best
            elif best["phase"] != held["phase"] and best["eta"] + HANDOVER_S < held["eta"]:
                chosen = best
            else:
                chosen = held
            if gate is not None and not gate(j, chosen["phase"]):
                continue
            self.holder[j] = chosen["tr"].key
            self.sim.set_emergency(j, chosen["phase"], chosen["tr"].cause, self.name)

    def _count_read(self, obs: Observation, accepted_key: Optional[str], decision: str):
        """Perception bookkeeping against ground truth (evaluation only)."""
        target = next((tr for tr in self.tracks.values() if tr.cause == obs.true_id), None)
        if target is not None:
            self.perc["target_reads"] += 1
            if obs.read is None:
                self.perc["target_unreadable"] += 1
            elif accepted_key == target.key:
                self.perc["target_accepted"] += 1
            elif accepted_key is not None:
                self.perc["target_wrong_mission"] += 1
            else:
                self.perc[f"target_{decision.lower()}"] += 1
        elif obs.read is not None:
            self.perc["other_reads"] += 1
            if accepted_key is not None:
                self.perc["false_accepts"] += 1


class B0FixedTime(BaseController):
    name = "B0"
    adaptive = False


class B1Existing(BaseController):
    name = "B1"

    def __init__(self, fleet_plates=()):
        super().__init__(fleet_plates)
        self.local: Dict[str, Dict] = {}   # obs track id -> local hold

    def dispatch(self, spec, t):
        nodes = self.bfs_route(spec)
        if spec.enrolled:                 # B1 only knows the official fleet
            self.seq += 1
            self.tracks[spec.id] = Track(spec.id, f"emg-{spec.id}", spec.id, spec.plate, nodes, spec.priority,
                                         self.seq, t, self.sim.grid.link_m)
        return nodes

    def observe(self, obs):
        if obs.read is None:
            self._count_read(obs, None, "UNREADABLE")
            return
        m = plate_match.match_with_fallback(obs.read, self.fleet_plates)
        if not m["matched"]:
            self._count_read(obs, None, "REJECT")
            return
        plate = m["plate"]
        tr = next((x for x in self.tracks.values() if x.plate == plate), None)
        if tr is not None:
            i = tr.index_of(obs.junction)
            if i is not None:
                tr.see_approach(i, obs.t)
                self.track_of_obs[obs.track] = tr.key
            self._count_read(obs, tr.key, "ACCEPT")
            return
        # enrolled plate not on a dispatched trip: camera-triggered local pre-emption
        self.seq += 1
        self.local[obs.track] = {"j": obs.junction, "phase": self.sim.grid.road_phase[obs.road],
                                 "until": obs.t + LOCAL_HOLD_S, "cause": obs.true_id, "seq": self.seq}
        self._count_read(obs, "local", "ACCEPT")

    def passage(self, track_id, junction, t):
        self.local.pop(track_id, None)
        super().passage(track_id, junction, t)

    def arrived(self, spec_id, t):
        self.tracks.pop(spec_id, None)

    def tick(self, t):
        claims = defaultdict(list)
        for tr in list(self.tracks.values()):
            tr.auto_release(t)
            if not tr.ahead():
                self.tracks.pop(tr.key, None)
                continue
            for c in self.eta_claims(tr, t):
                claims[c["j"]].append(c)
        for tid, h in list(self.local.items()):
            if t >= h["until"]:
                self.local.pop(tid)
                continue
            pseudo = Track(f"local:{tid}", h["cause"], None, None, [], 2, h["seq"], t, 0)
            claims[h["j"]].append({"j": h["j"], "phase": h["phase"], "eta": 0.0, "tr": pseudo})
        self.arbitrate(claims, key_fn=lambda c: (c["eta"], -c["tr"].priority, c["tr"].seq))


class PProposed(BaseController):
    name = "P"

    def __init__(self, fleet_plates=(), flush=True, reroute=True, gateway=True, plausibility=True, margin=True,
                 lookahead=True, priority_arbitration=True, fuzzy=False, label=None):
        super().__init__(fleet_plates)
        self.fuzzy = fuzzy      # ablation: B1's fuzzy matcher against the active missions instead of association
        self.flush, self.reroute, self.gateway = flush, reroute, gateway
        self.lookahead, self.priority_arbitration = lookahead, priority_arbitration
        self.assoc = Associator(use_plausibility=plausibility, use_margin=margin)
        self.registry = MissionRegistry(no_show_s=240.0)
        self.mission_of_spec: Dict[str, str] = {}
        self.pending_activation: List[tuple] = []
        self.pending_close: List[tuple] = []
        if label:
            self.name = label

    # --- missions ---
    def prepare(self, specs):
        for s in specs:
            if s.role == "expired_ambulance":
                # its last mission was requested, approved, used and expired before the measured window
                m = self.registry.request("dispatch-108", "requester", s.plate, s.origin, s.dest, 0.0, 120.0,
                                          "ENROLLED_FLEET", s.priority, case_ref=f"old-{s.id}")
                self.registry.verify(m.id, "fleet-policy", "policy:enrolled_fleet", 0.0)
                self.registry.activate(m.id, "fleet-policy", "policy:enrolled_fleet", 0.0)

    def dispatch(self, spec, t):
        kind = "ENROLLED_FLEET" if spec.enrolled else "PRIVATE_PATIENT"
        m = self.registry.request("dispatch-108", "requester", spec.plate, spec.origin, spec.dest, t,
                                  30 * 60.0, kind, spec.priority, case_ref=f"case-{spec.id}")
        self.mission_of_spec[spec.id] = m.id
        nodes = self.best_route(spec.origin, spec.dest)
        if spec.enrolled:
            self.registry.verify(m.id, "fleet-policy", "policy:enrolled_fleet", t)
            self.registry.activate(m.id, "fleet-policy", "policy:enrolled_fleet", t)
            self._start_track(spec, m.id, nodes, t)
        else:
            # the call-taker confirms the private vehicle; the traffic authority approves after a short delay
            self.pending_activation.append((t + PRIVATE_OPERATOR_DELAY_S, spec, m.id, nodes))
        return nodes

    def _start_track(self, spec, mid, nodes, t):
        self.seq += 1
        self.tracks[mid] = Track(mid, f"emg-{spec.id}", spec.id, spec.plate, nodes, spec.priority, self.seq,
                                 t, self.sim.grid.link_m)

    def arrived(self, spec_id, t):
        mid = self.mission_of_spec.get(spec_id)
        if mid and self.registry.missions[mid].state == MissionState.ACTIVE:
            self.registry.mark_arrival_pending(mid, t, "destination geofence")
            self.pending_close.append((t + CLOSE_CONFIRM_S, mid))
        self.tracks.pop(mid, None)

    # --- routing ---
    def edge_cost_fn(self):
        stats = self.sim.road_stats()
        blocked = set(self.sim.blocked_roads())
        g = self.sim.grid

        def cost(a, b):
            # T_e: free-flow time - the signals ahead are pre-empted, so a red-light stop on e is not a
            # cost the ambulance pays; the queue it must get through is counted in Q_e instead.
            r = g.road(a, b)
            return routing.edge_cost(g.road_len[r] / routing.FREE_FLOW_MPS, stats[r]["waiting"], r in blocked)
        return cost

    def best_route(self, origin, dest, cost=None):
        g = self.sim.grid
        _, path = routing.dijkstra(g.neighbours, origin, dest, cost or self.edge_cost_fn(), passable=g.is_junction)
        return path

    def _maybe_reroute(self, tr: Track, t: float):
        if t - tr.last_reroute < REROUTE_EVERY_S:
            return
        tr.last_reroute = t
        ahead = tr.ahead()
        if not ahead:
            return
        k = ahead[0]
        g = self.sim.grid
        cost = self.edge_cost_fn()
        current = tr.nodes[k:]
        _, new = routing.dijkstra(g.neighbours, tr.nodes[k], tr.nodes[-1], cost, passable=g.is_junction,
                                  came_from=tr.nodes[k - 1])
        if not new or new == current:
            return
        blocked = set(self.sim.blocked_roads())
        current_blocked = any(r in blocked for r in g.roads_of(current))
        if current_blocked or routing.path_cost(new, cost) < REROUTE_GAIN * routing.path_cost(current, cost):
            if self.sim.apply_guidance(tr.spec_id, new):
                tr.nodes = tr.nodes[:k] + new
                self.registry.record_decision(t, tr.nodes[k], tr.key, "reroute", new_route=new)

    # --- perception ---
    def _contexts(self, t) -> List[MissionContext]:
        out = []
        for m in self.registry.active(t):
            tr = self.tracks.get(m.id)
            if tr is None:
                continue
            ahead = tr.ahead()
            # the dispatch position (route start) counts as evidence too, so time is always measured from t_obs
            dist = {tr.nodes[i]: tr.pos(i) - STOP_BACK_M - CAMERA_OFFSET_M - tr.s_obs for i in ahead}
            out.append(MissionContext(m.id, m.plate, [tr.nodes[i] for i in ahead], tr.nodes[max(1, tr.confirmed_idx)],
                                      tr.t_obs, m.activated_at or m.created_at, m.expires_at, dist))
        return out

    def observe(self, obs):
        contexts = self._contexts(obs.t)
        if not contexts:
            return          # no active mission: the read isn't compared with anything (data minimisation)
        g = self.sim.grid
        if self.fuzzy:
            if obs.read is None:
                res = {"decision": "UNREADABLE", "mission_id": None, "s1": 0.0}
            else:
                m = plate_match.match_with_fallback(obs.read, [c.plate for c in contexts])
                hit = next((c.mission_id for c in contexts if m["matched"] and c.plate == m["plate"]), None)
                res = {"decision": "ACCEPT" if hit else "REJECT", "mission_id": hit, "s1": m["score"]}
        else:
            res = self.assoc.associate(obs, contexts, g.hops, g.link_m)
        mid = res["mission_id"]
        self._count_read(obs, mid, res["decision"])
        if mid is None:
            return
        self.registry.record_association(mid, obs.t, obs.camera, res["s1"])
        tr = self.tracks.get(mid)
        if tr is not None:
            i = tr.index_of(obs.junction)
            if i is not None:
                tr.see_approach(i, obs.t)
                self.track_of_obs[obs.track] = tr.key

    # --- control ---
    def _gate(self, j, phase) -> bool:
        if not self.gateway:
            return True
        a = self.sim.agents[j]
        if a.emergency_override == phase:
            return True
        if a.is_yellow or a.is_all_red:
            # mid-transition: fine only if it is already heading for the phase we want; otherwise the
            # phase it is heading for would get a green of one decision step before being cut off
            return a.phase_names[a.target_phase] == phase
        if a.phase_names[a.current_phase] == phase:
            return True
        return (a.steps_on_phase + 1) * DECISION_S >= SAFE_MIN_GREEN_S

    def tick(self, t):
        self.registry.tick(t)
        for item in list(self.pending_activation):
            due, spec, mid, nodes = item
            if t >= due:
                self.pending_activation.remove(item)
                self.registry.verify(mid, "operator-ctrl-room", "traffic_authority", t)
                self.registry.activate(mid, "operator-ctrl-room", "traffic_authority", t)
                self._start_track(spec, mid, nodes, spec.t)
        for item in list(self.pending_close):
            due, mid = item
            if t >= due:
                self.pending_close.remove(item)
                self.registry.close(mid, "hospital-desk", "receiver", t)

        claims = defaultdict(list)
        stats = self.sim.road_stats()
        for key, tr in list(self.tracks.items()):
            if not self.registry.grants_priority(key, t):
                self.tracks.pop(key, None)          # revoked / expired / suspended: priority goes at once
                continue
            tr.auto_release(t)
            if not tr.ahead():
                continue
            if self.reroute:
                self._maybe_reroute(tr, t)
            max_idx = tr.confirmed_idx + LOOKAHEAD if self.lookahead else None
            mine = self.eta_claims(tr, t, max_idx)
            if self.flush:
                mine += self._flush_claims(tr, mine, stats, t)
            for c in mine:
                claims[c["j"]].append(c)
        if self.priority_arbitration:
            key_fn = lambda c: (-c["tr"].priority, c["eta"], c["tr"].seq)  # noqa: E731
        else:
            key_fn = lambda c: (c["eta"], -c["tr"].priority, c["tr"].seq)  # noqa: E731
        self.arbitrate(claims, key_fn, gate=self._gate)

    def _flush_claims(self, tr: Track, mine: List[Dict], stats, t: float) -> List[Dict]:
        """
        Downstream-capacity awareness: when junction i is pre-empted, the queue on the ambulance's
        approach plus the ambulance itself is released into road i -> i+1. If that road hasn't got
        the free space to take them, claim junction i+1 as well (front to back), so the receiving
        road drains instead of trapping the ambulance in the box. Up to FLUSH_DEPTH junctions on.
        """
        g = self.sim.grid
        claimed = {c["i"] for c in mine}
        extra = []
        for c in mine:
            i = c["i"]
            incoming = self.queue_on(tr.nodes[i], self.phase_at(tr, i)) + 1      # the queue ahead + the ambulance
            for _ in range(FLUSH_DEPTH):
                nxt = i + 1
                if nxt >= len(tr.nodes) - 1 or nxt in claimed or nxt in tr.cleared:
                    break
                road = g.road(tr.nodes[i], tr.nodes[nxt])
                free = self.sim.storage - stats[road]["n"]
                if free >= incoming + FLUSH_MARGIN_VEH:
                    break
                extra.append({"j": tr.nodes[nxt], "phase": self.phase_at(tr, nxt), "eta": tr.eta(nxt, t),
                              "tr": tr, "i": nxt})
                claimed.add(nxt)
                self.perc["flush_claims"] += 1
                incoming = stats[road]["n"] + incoming     # what the next junction now has to pass on
                i = nxt
        return extra

    def perception_summary(self):
        out = dict(self.perc)
        out["audit_ok"] = self.registry.audit.verify()
        out["audit_records"] = len(self.registry.audit.records)
        out["missions_closed"] = sum(m.state == MissionState.CLOSED for m in self.registry.missions.values())
        out["missions_unresolved"] = sum(m.state in (MissionState.ACTIVE, MissionState.SUSPENDED,
                                                     MissionState.ARRIVAL_PENDING)
                                         for m in self.registry.missions.values())
        return out


ABLATIONS = {
    "P": {},
    "P-flush": {"flush": False},
    "P-reroute": {"reroute": False},
    "P-gateway": {"gateway": False},
    "P-plausibility": {"plausibility": False},
    "P-margin": {"margin": False},
    "P-lookahead": {"lookahead": False},
    "P-priority": {"priority_arbitration": False},
    "P-fuzzy": {"fuzzy": True},
}


def make_controller(name: str, fleet_plates: List[str]) -> BaseController:
    if name == "B0":
        return B0FixedTime(fleet_plates)
    if name == "B1":
        return B1Existing(fleet_plates)
    if name not in ABLATIONS:
        raise ValueError(f"unknown controller {name}")
    return PProposed(fleet_plates, label=name, **ABLATIONS[name])
