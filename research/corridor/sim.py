"""
sim.py - microscopic grid simulator for the green-corridor experiments.
=======================================================================
Same vehicle physics as city flow model/server_standalone.py (smooth car-following, braking
for red inside a 55 m zone, mixed Indian traffic), with three changes the corridor study
needs:

  * any grid (grid.py) instead of the hard-coded 5-junction demo;
  * car-following continues across junctions, so a full receiving road holds vehicles at the
    stop line (spillback is physical, which is what downstream-aware control is about);
  * the emergency vehicle is a real vehicle in the stream: it is delayed by the queue in front
    of it and never runs a red. Pre-emption helps only by turning the signal and draining
    that queue early.

Every junction is run by VeROCiTI's own TrafficAgent (city flow model/agent.py, unchanged).
Corridor logic lives in controllers.py; the simulator only exposes cameras (approach plate
reads and in-junction passage), a destination geofence, and set/release emergency calls,
and keeps the ground truth needed for evaluation.
"""

import os
import random
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
CFM = os.path.join(REPO, "city flow model")
if CFM not in sys.path:
    sys.path.insert(0, CFM)

from agent import TrafficAgent  # noqa: E402  (VeROCiTI's controller, unchanged)

from .association import Observation  # noqa: E402
from .grid import Grid  # noqa: E402
from .plates import OCRChannel, random_plate  # noqa: E402

SUBSTEPS = 5                 # physics slices per simulated second
DECISION_S = 3               # controller cadence, as in the app (AGENT_INTERVAL)
STOP_BACK_M = 18.0           # stop line sits this far before the road end (junction box)
SIGNAL_ZONE_M = 55.0
MIN_GAP_M, DESIRED_GAP_M = 12.0, 22.0
SPAWN_CLEARANCE_M = 14.0
CAMERA_OFFSET_M = 80.0       # plates are read this far upstream of the stop line
SAFE_MIN_GREEN_S = 6.0       # declared constraint: no green may be truncated below this
EMERGENCY_SPEED = {"ambulance": 15.0, "private": 13.9}
VEHICLE_MIX = [("car", 0.48), ("motorbike", 0.26), ("auto-rickshaw", 0.12), ("bus", 0.07), ("truck", 0.07)]
IDLE_MPS = 5.0 / 3.6


@dataclass
class EmergencySpec:
    """
    One special vehicle in a scenario.
    role: ambulance          genuine emergency, enrolled fleet plate
          private            genuine emergency in a private car (not enrolled; needs an operator mission)
          expired_ambulance  enrolled ambulance whose mission already ended, driving normally
          lookalike          ordinary car whose plate is one confusable character from an enrolled one
    """
    id: str
    plate: str
    origin: str
    dest: str
    t: int
    role: str = "ambulance"
    priority: int = 2
    nodes: List[str] = field(default_factory=list)

    @property
    def genuine(self) -> bool:
        return self.role in ("ambulance", "private")

    @property
    def enrolled(self) -> bool:
        return self.role in ("ambulance", "expired_ambulance")


@dataclass
class IncidentSpec:
    road: str
    pos_m: float
    t0: float
    t1: float


class Vehicle:
    __slots__ = ("vid", "plate", "nodes", "roads", "idx", "dist", "speed", "target_speed", "vclass", "waiting",
                 "idle", "spawn_t", "partial", "ff_s", "emg")

    def __init__(self, vid, plate, nodes, roads, vclass, target_speed, speed, spawn_t, partial, link_m, emg=None):
        self.vid, self.plate, self.nodes, self.roads = vid, plate, nodes, roads
        self.idx, self.dist, self.speed = 0, 0.0, speed
        self.target_speed, self.vclass = target_speed, vclass
        self.waiting, self.idle = False, 0.0
        self.spawn_t, self.partial, self.emg = spawn_t, partial, emg
        self.ff_s = len(roads) * link_m / target_speed

    @property
    def road(self):
        return self.roads[self.idx]

    def next_road(self):
        return self.roads[self.idx + 1] if self.idx + 1 < len(self.roads) else None

    def update(self, dt, leader, red, road_len):
        """0 = same road, 1 = moved onto the next road, 2 = finished the route."""
        stop_line = road_len - STOP_BACK_M
        to_stop = stop_line - self.dist
        stopping = red and 0.0 <= to_stop < SIGNAL_ZONE_M
        if leader is not None and leader < DESIRED_GAP_M:
            if leader <= MIN_GAP_M:
                self.speed = max(0.0, self.speed - 12.0 * dt)
            else:
                tgt = self.target_speed * (leader - MIN_GAP_M) / (DESIRED_GAP_M - MIN_GAP_M)
                self.speed = max(tgt, self.speed - 5.0 * dt) if self.speed > tgt else min(tgt, self.speed + 3.0 * dt)
            if stopping and to_stop <= 2.0:
                self.dist, self.speed = min(self.dist, stop_line), 0.0
        elif stopping:
            if to_stop <= 2.0:
                self.dist, self.speed = min(self.dist, stop_line), 0.0
            else:
                brake = max(2.5, min(8.5, self.speed * self.speed / (2.0 * max(1.5, to_stop))))
                self.speed = max(0.0, self.speed - brake * dt)
        else:
            self.speed = min(self.target_speed, self.speed + 4.5 * dt)
        self.waiting = self.speed < 0.3
        if self.speed <= IDLE_MPS:
            self.idle += dt
        self.dist += self.speed * dt
        if self.dist >= road_len:
            self.idx += 1
            if self.idx >= len(self.roads):
                return 2
            self.dist -= road_len
            return 1
        return 0


class Engine:
    """The CityFlow-style calls TrafficAgent makes, answered from the simulator's fleet."""

    def __init__(self, sim):
        self.sim = sim
        self.lanes: Dict[str, List[str]] = {}
        self.waiting: Dict[str, int] = {}

    def snapshot(self):
        lanes = {f"{r}_0": [] for r in self.sim.grid.roads}
        waiting = dict.fromkeys(lanes, 0)
        for v in self.sim.fleet:
            lane = f"{v.road}_0"
            lanes[lane].append(v.vid)
            if v.waiting:
                waiting[lane] += 1
        self.lanes, self.waiting = lanes, waiting

    def get_current_time(self):
        return float(self.sim.time)

    def get_lane_vehicles(self):
        return self.lanes

    def get_lane_vehicle_count(self):
        return {k: len(v) for k, v in self.lanes.items()}

    def get_lane_waiting_vehicle_count(self):
        return self.waiting

    def set_tl_phase(self, junction_id, phase_idx):
        pass


class Sim:
    def __init__(self, grid: Grid, controller, fleet_target: int, seed: int, specs: List[EmergencySpec] = (),
                 incidents: List[IncidentSpec] = (), ocr: Optional[OCRChannel] = None, coverage: float = 1.0,
                 warmup_s: int = 300, measure_s: int = 900):
        self.grid, self.controller = grid, controller
        self.fleet_target = fleet_target
        self.seed = seed
        self.specs = {s.id: s for s in specs}
        self.incidents = list(incidents)
        self.ocr = ocr or OCRChannel()
        self.warmup_s, self.measure_s = warmup_s, measure_s
        self.end_s = warmup_s + measure_s
        self.rng = random.Random(seed)                       # traffic
        self.plate_rng = random.Random(seed * 7919 + 1)
        self.ocr_rng = random.Random(seed * 104729 + 3)
        cam_rng = random.Random(seed * 31 + 555)              # same cameras whatever the controller
        self.cameras = set(cam_rng.sample(grid.junctions, round(coverage * len(grid.junctions))))
        self.od = grid.od_pairs()
        self.storage = grid.link_m / MIN_GAP_M
        self.time = 0
        self.fleet: List[Vehicle] = []
        self.pending: List[Vehicle] = []          # emergency vehicles waiting for space to enter
        self.veh_seq = 0
        self.engine = Engine(self)
        self.agents: Dict[str, TrafficAgent] = {}
        for j in grid.junctions:
            a = TrafficAgent(f"Agent-{j}", j, self.engine, incoming_roads=grid.incoming[j],
                             outgoing_neighbors={"EW": f"{j}:EW", "NS": f"{j}:NS"})
            if not controller.adaptive:
                a.set_control_mode("FIXED_TIME")
            self.agents[j] = a
        # evaluation state (ground truth; controllers never read it)
        self.emg_vehicle: Dict[str, Vehicle] = {}
        self.arrival: Dict[str, float] = {}
        self.trips: List[Dict] = []
        self.finished_in_window = 0
        self.qmax = 0
        self.queue_samples: List[int] = []
        self.safety_violations = 0
        self._sig_state: Dict[str, tuple] = {}
        self._green_start: Dict[str, float] = {}
        self.preempt_cause: Dict[str, Optional[str]] = {}
        self.claim_events: List[Dict] = []
        self.priority_s = 0.0
        self.wasted_priority_s = 0.0

        controller.attach(self)
        controller.prepare(list(self.specs.values()))
        self._populate()

    # ---------- network helpers ----------
    def signal_red(self, road: str) -> bool:
        a = self.agents.get(self.grid.road_to[road])
        if a is None:
            return False
        if a.is_yellow or a.is_all_red:
            return True
        return a.phase_names[a.current_phase] != self.grid.road_phase[road]

    def incident_on(self, road: str) -> Optional[float]:
        for inc in self.incidents:
            if inc.road == road and inc.t0 <= self.time < inc.t1:
                return inc.pos_m
        return None

    def blocked_roads(self) -> List[str]:
        """Incidents the traffic authority knows about (VeROCiTI's incident detection feeds this)."""
        return [inc.road for inc in self.incidents if inc.t0 <= self.time < inc.t1]

    def road_stats(self) -> Dict[str, Dict[str, float]]:
        """Live per-road vehicle count, waiting count and summed speed (what detectors / cameras give)."""
        out = {r: {"n": 0, "waiting": 0, "speed_sum": 0.0} for r in self.grid.roads}
        for v in self.fleet:
            s = out[v.road]
            s["n"] += 1
            s["waiting"] += v.waiting
            s["speed_sum"] += v.speed
        return out

    def occupancy(self, road: str, stats) -> float:
        return min(1.0, stats[road]["n"] / self.storage)

    # ---------- vehicles ----------
    def _pick_class(self):
        x, acc = self.rng.random(), 0.0
        for cls, share in VEHICLE_MIX:
            acc += share
            if x <= acc:
                return cls
        return VEHICLE_MIX[-1][0]

    def _new_ordinary(self, partial=False) -> Vehicle:
        a, b = self.rng.choice(self.od)
        nodes = self.grid.random_shortest_path(a, b, self.rng)
        cls = self._pick_class()
        heavy = cls in ("bus", "truck")
        tgt = self.rng.uniform(8.5, 11.5) if heavy else self.rng.uniform(10.0, 14.5)
        self.veh_seq += 1
        return Vehicle(f"v{self.veh_seq}", random_plate(self.plate_rng), nodes, self.grid.roads_of(nodes), cls, tgt,
                       self.rng.uniform(5.0, 9.0), self.time, partial, self.grid.link_m)

    def _populate(self):
        tries = 0
        while len(self.fleet) < self.fleet_target and tries < self.fleet_target * 20:
            tries += 1
            v = self._new_ordinary(partial=True)
            v.idx = self.rng.randrange(len(v.roads))
            v.dist = self.rng.uniform(10.0, 160.0)
            if all(abs(o.dist - v.dist) >= MIN_GAP_M for o in self.fleet if o.road == v.road):
                self.fleet.append(v)
        self.engine.snapshot()

    def _spawn(self):
        for v in list(self.pending):
            closest = min((o.dist for o in self.fleet if o.road == v.road), default=None)
            if closest is None or closest >= SPAWN_CLEARANCE_M:
                self.pending.remove(v)
                self.fleet.append(v)
        attempts = 0
        while len(self.fleet) < self.fleet_target and attempts < 6:
            attempts += 1
            v = self._new_ordinary()
            closest = min((o.dist for o in self.fleet if o.road == v.road), default=None)
            if closest is not None and closest < SPAWN_CLEARANCE_M + 2.0:
                continue
            v.dist = 0.0 if closest is None else self.rng.uniform(0.0, closest - SPAWN_CLEARANCE_M)
            self.fleet.append(v)

    def _launch_specials(self):
        for s in self.specs.values():
            if s.t != self.time:
                continue
            if s.genuine:
                s.nodes = list(self.controller.dispatch(s, float(self.time)))
            elif not s.nodes:
                raise ValueError(f"{s.id}: non-genuine vehicles need a fixed route")
            speed = EMERGENCY_SPEED["ambulance" if s.enrolled else "private"]
            v = Vehicle(f"emg-{s.id}", s.plate, list(s.nodes), self.grid.roads_of(s.nodes),
                        "ambulance" if s.enrolled else "car", speed, 8.0, self.time, False, self.grid.link_m, emg=s.id)
            self.emg_vehicle[s.id] = v
            self.pending.append(v)

    def apply_guidance(self, spec_id: str, new_tail: List[str]) -> bool:
        """
        Route guidance to an emergency vehicle (navigation app / radio). new_tail starts at a junction
        the vehicle has not reached yet; the vehicle follows it from there. Returns False if it can't.
        """
        v = self.emg_vehicle.get(spec_id)
        if v is None or not new_tail:
            return False
        try:
            k = v.nodes.index(new_tail[0], v.idx + 1)
        except ValueError:
            return False
        v.nodes = v.nodes[:k] + list(new_tail)
        v.roads = self.grid.roads_of(v.nodes)
        self.specs[spec_id].nodes = v.nodes
        return True

    # ---------- emergency calls (all corridor logic goes through here) ----------
    def set_emergency(self, junction: str, phase: Optional[str], cause_vehicle: Optional[str] = None, why: str = ""):
        a = self.agents[junction]
        if phase is None:
            if a.emergency_override is not None:
                a.set_emergency(None)
            self.preempt_cause.pop(junction, None)
            return
        if a.emergency_override != phase or self.preempt_cause.get(junction) != cause_vehicle:
            self.claim_events.append({"t": self.time, "junction": junction, "phase": phase, "cause": cause_vehicle,
                                      "genuine": self._is_genuine(cause_vehicle), "why": why})
        self.preempt_cause[junction] = cause_vehicle
        if a.emergency_override != phase:
            a.set_emergency(phase)

    def _is_genuine(self, vid: Optional[str]) -> bool:
        if not vid or not vid.startswith("emg-"):
            return False
        return self.specs[vid[4:]].genuine

    # ---------- main loop ----------
    def run(self) -> Dict:
        while self.time < self.end_s:
            self.advance()
        return self.results()

    def advance(self):
        self._launch_specials()
        dt = 1.0 / SUBSTEPS
        for _ in range(SUBSTEPS):
            self._substep(dt)
        self.time += 1
        self._spawn()
        if self.time % DECISION_S == 0:
            self._decide()

    def _substep(self, dt):
        groups = defaultdict(list)
        for v in self.fleet:
            groups[v.road].append(v)
        tails = {}
        for road, lst in groups.items():
            lst.sort(key=lambda x: x.dist, reverse=True)
            tails[road] = lst[-1].dist
        survivors = []
        cam_point = self.grid.link_m - STOP_BACK_M - CAMERA_OFFSET_M
        t_now = float(self.time)
        for road, lst in groups.items():
            red = self.signal_red(road)
            road_len = self.grid.road_len[road]
            inc = self.incident_on(road)
            end_j = self.grid.road_to[road]
            cam = end_j in self.cameras
            for i, v in enumerate(lst):
                if i > 0:
                    leader = lst[i - 1].dist - v.dist
                else:
                    nxt = v.next_road()
                    leader = (road_len - v.dist) + tails[nxt] if nxt in tails else None
                if inc is not None and v.dist < inc:
                    gap = inc - v.dist
                    leader = gap if leader is None else min(leader, gap)
                old = v.dist
                status = v.update(dt, leader, red, road_len)
                if cam and old < cam_point <= (v.dist if status == 0 else road_len):
                    self._camera_read(v, road, end_j, t_now)
                if status == 2:
                    self._finish(v)
                    continue
                if status == 1:
                    if cam:
                        self.controller.passage(f"{end_j}:{v.vid}", end_j, t_now)
                    if v.emg and v.idx == len(v.roads) - 1 and v.emg not in self.arrival:
                        self.arrival[v.emg] = t_now            # entered the hospital road
                        self.controller.arrived(v.emg, t_now)  # destination geofence / hospital confirmation
                survivors.append(v)
        self.fleet[:] = survivors

    def _camera_read(self, v: Vehicle, road: str, junction: str, t: float):
        r = self.ocr.read(v.plate, self.ocr_rng)
        obs = Observation(t=t, camera=junction, junction=junction, read=r[0] if r else None,
                          confs=r[1] if r else None, road=road, track=f"{junction}:{v.vid}", true_id=v.vid)
        self.controller.observe(obs)

    def _finish(self, v: Vehicle):
        if v.emg:
            return
        if self.warmup_s <= self.time <= self.end_s and not v.partial:
            self.finished_in_window += 1
            if v.spawn_t >= self.warmup_s:
                travel = self.time - v.spawn_t
                self.trips.append({"travel_s": travel, "delay_s": travel - v.ff_s, "idle_s": v.idle})

    def _decide(self):
        self.engine.snapshot()
        self.controller.tick(float(self.time))
        vim = {v.vid: {"speed": v.speed, "road": v.road, "vehicle_type": v.vclass} for v in self.fleet}
        for a in self.agents.values():
            a.observe(vim)
        stats = self.road_stats()
        msgs = {j: a.get_broadcast_message() for j, a in self.agents.items()}
        for j in self.grid.junctions:
            for ph in ("EW", "NS"):
                outs = self.grid.outgoing[j][ph]
                msgs[f"{j}:{ph}"] = {"overall_density": max((self.occupancy(r, stats) for r in outs), default=0.0)}
        for a in self.agents.values():
            a.decide_and_act(msgs)
        self._safety_check()
        self._sample(stats)

    def _safety_check(self):
        now = float(self.time)
        for j, a in self.agents.items():
            state = ("Y",) if a.is_yellow else ("R",) if a.is_all_red else ("G", a.current_phase)
            prev = self._sig_state.get(j)
            if prev is not None and prev != state:
                if prev[0] == "G" and state[0] in ("Y", "R") and now - self._green_start.get(j, -1e9) < SAFE_MIN_GREEN_S:
                    self.safety_violations += 1        # green truncated below the declared minimum
                if prev[0] == "G" and state[0] == "G":
                    self.safety_violations += 1        # green to a conflicting green with no clearance
            if state[0] == "G" and prev != state:
                self._green_start[j] = now if prev is not None else -1e9
            self._sig_state[j] = state

    def _sample(self, stats):
        if not (self.warmup_s <= self.time <= self.end_s):
            return
        self.qmax = max(self.qmax, max(s["waiting"] for s in stats.values()))
        self.queue_samples.append(sum(s["waiting"] for s in stats.values()))
        for j, a in self.agents.items():
            if a.emergency_override is None:
                continue
            self.priority_s += DECISION_S
            if not self._genuine_approaching(j):
                self.wasted_priority_s += DECISION_S

    def _genuine_approaching(self, j: str) -> bool:
        live = set(id(v) for v in self.fleet) | set(id(v) for v in self.pending)
        for sid, v in self.emg_vehicle.items():
            if not self.specs[sid].genuine or sid in self.arrival or id(v) not in live:
                continue
            if j in v.nodes[v.idx + 1: v.idx + 4]:     # within its next three nodes
                return True
        return False

    # ---------- results ----------
    def results(self) -> Dict:
        n = len(self.trips) or 1
        emg = {s.id: (self.arrival[s.id] - s.t if s.id in self.arrival else None)
               for s in self.specs.values() if s.genuine}
        return {
            "emergency_time_s": emg,
            "emergency_completion": (sum(v is not None for v in emg.values()) / len(emg)) if emg else None,
            "ordinary_delay_s": sum(t["delay_s"] for t in self.trips) / n,
            "ordinary_travel_s": sum(t["travel_s"] for t in self.trips) / n,
            "throughput_vph": self.finished_in_window / (self.measure_s / 3600.0),
            "qmax_veh": self.qmax,
            "mean_queued_veh": sum(self.queue_samples) / (len(self.queue_samples) or 1),
            "safety_violations": self.safety_violations,
            "preemptions": len(self.claim_events),
            "false_preemptions": sum(not e["genuine"] for e in self.claim_events),
            "priority_s": self.priority_s,
            "wasted_priority_s": self.wasted_priority_s,
            "perception": self.controller.perception_summary(),
            "trips": len(self.trips),
        }
