"""
mission.py - authorised, time-bounded emergency missions (paper section III-A, IV-C, IV-G).
=========================================================================================
A mission is the only thing that can grant signal priority. A camera seeing a plate never
creates one; it can only add evidence to a mission that an authorised person already
created, verified and activated.

    REQUESTED -> VERIFIED -> ACTIVE -> ARRIVAL_PENDING -> CLOSED
                                  \\-> SUSPENDED -> ACTIVE
    terminal alternatives: REJECTED, CANCELLED, REVOKED, EXPIRED

Every action is checked against the actor's role and written to a hash-chained audit log
(tamper-evident: editing or deleting any earlier record breaks verify()). The log stores a
salted hash of the plate, never the plate itself, and never any clinical detail - only the
case reference the dispatcher supplies.

Pure logic: no simulator, Flask or database dependency.
"""

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class MissionState(str, Enum):
    REQUESTED = "REQUESTED"
    VERIFIED = "VERIFIED"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    ARRIVAL_PENDING = "ARRIVAL_PENDING"
    CLOSED = "CLOSED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


S = MissionState
TERMINAL = {S.CLOSED, S.REJECTED, S.CANCELLED, S.REVOKED, S.EXPIRED}
TRANSITIONS = {
    S.REQUESTED: {S.VERIFIED, S.REJECTED, S.CANCELLED, S.EXPIRED},
    S.VERIFIED: {S.ACTIVE, S.CANCELLED, S.REVOKED, S.EXPIRED},
    S.ACTIVE: {S.ARRIVAL_PENDING, S.SUSPENDED, S.CANCELLED, S.REVOKED, S.EXPIRED},
    S.SUSPENDED: {S.ACTIVE, S.CANCELLED, S.REVOKED, S.EXPIRED},
    S.ARRIVAL_PENDING: {S.CLOSED, S.REVOKED, S.EXPIRED},
}

# Who may do what. "system" is the trip service itself (expiry, no-show, geofence arrival).
ROLE_ACTIONS = {
    "requester": {"request", "cancel"},                       # 108/112 call-taker, hospital operator
    "traffic_authority": {"verify", "reject", "activate", "revoke", "resume", "cancel", "close"},
    "policy:enrolled_fleet": {"verify", "activate"},          # documented auto-approval for official fleets
    "receiver": {"close"},                                    # hospital / dispatch confirming arrival
    "system": {"expire", "suspend", "arrival_pending"},
}

VEHICLE_KINDS = ("ENROLLED_FLEET", "PRIVATE_PATIENT")
# Private vehicles are the higher-risk case (paper IV-C): shorter maximum validity.
MAX_VALIDITY_S = {"ENROLLED_FLEET": 90 * 60, "PRIVATE_PATIENT": 45 * 60}


class MissionError(Exception):
    pass


def normalise_plate(plate: str) -> str:
    return "".join(ch for ch in (plate or "").upper() if ch.isalnum())


@dataclass
class Mission:
    id: str
    plate: str
    kind: str
    origin: str
    destination: str
    priority: int
    case_ref: str
    created_at: float
    expires_at: float
    state: MissionState = S.REQUESTED
    requested_by: str = ""
    authorised_by: Optional[str] = None
    policy: Optional[str] = None
    activated_at: Optional[float] = None
    last_seen_at: Optional[float] = None
    closed_reason: Optional[str] = None
    history: List[tuple] = field(default_factory=list)   # (time, from_state, to_state, actor)

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL


class AuditLog:
    """Append-only, hash-chained record of every authorisation, detection and decision."""

    GENESIS = "0" * 64

    def __init__(self):
        self.records: List[Dict] = []

    def append(self, t: float, actor: str, role: str, action: str, mission_id: Optional[str], **details) -> Dict:
        prev = self.records[-1]["hash"] if self.records else self.GENESIS
        body = {"seq": len(self.records), "t": round(float(t), 3), "actor": actor, "role": role,
                "action": action, "mission_id": mission_id, "details": details, "prev": prev}
        body["hash"] = self._digest(body)
        self.records.append(body)
        return body

    @staticmethod
    def _digest(body: Dict) -> str:
        payload = {k: v for k, v in body.items() if k != "hash"}
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

    def verify(self) -> bool:
        prev = self.GENESIS
        for i, rec in enumerate(self.records):
            if rec["seq"] != i or rec["prev"] != prev or rec["hash"] != self._digest(rec):
                return False
            prev = rec["hash"]
        return True

    def for_mission(self, mission_id: str) -> List[Dict]:
        return [r for r in self.records if r["mission_id"] == mission_id]


class MissionRegistry:
    """
    The trip service. `grants_priority()` is the single question the corridor controller asks.
    no_show_s: an ACTIVE mission with no associated observation for this long is SUSPENDED
    pending operator review (paper IV-B). None disables the check.
    """

    def __init__(self, salt: str = "verociti-research", no_show_s: Optional[float] = None):
        self.missions: Dict[str, Mission] = {}
        self.audit = AuditLog()
        self.salt = salt
        self.no_show_s = no_show_s
        self._seq = 0

    # -- helpers --
    def _plate_hash(self, plate: str) -> str:
        return hashlib.sha256((self.salt + plate).encode()).hexdigest()[:16]

    def _check_role(self, role: str, action: str) -> None:
        if action not in ROLE_ACTIONS.get(role, set()):
            raise PermissionError(f"role '{role}' may not '{action}'")

    def _get(self, mission_id: str) -> Mission:
        if mission_id not in self.missions:
            raise MissionError(f"unknown mission {mission_id}")
        return self.missions[mission_id]

    def _move(self, m: Mission, new: MissionState, t: float, actor: str, role: str, action: str, **details) -> Mission:
        if new not in TRANSITIONS.get(m.state, set()):
            raise MissionError(f"{m.id}: {m.state.value} -> {new.value} is not allowed")
        m.history.append((t, m.state.value, new.value, actor))
        old = m.state
        m.state = new
        self.audit.append(t, actor, role, action, m.id, from_state=old.value, to_state=new.value, **details)
        return m

    # -- lifecycle --
    def request(self, actor: str, role: str, plate: str, origin: str, destination: str, t: float,
                validity_s: float, kind: str = "ENROLLED_FLEET", priority: int = 2, case_ref: str = "") -> Mission:
        self._check_role(role, "request")
        if kind not in VEHICLE_KINDS:
            raise MissionError(f"unknown vehicle kind {kind}")
        if validity_s <= 0 or validity_s > MAX_VALIDITY_S[kind]:
            raise MissionError(f"validity {validity_s}s outside (0, {MAX_VALIDITY_S[kind]}] for {kind}")
        if not destination:
            raise MissionError("destination must be an approved facility")
        plate = normalise_plate(plate)
        if not plate:
            raise MissionError("plate required")
        if any(m.plate == plate and not m.terminal for m in self.missions.values()):
            raise MissionError("this vehicle already has an open mission")
        self._seq += 1
        m = Mission(id=f"M{self._seq:04d}", plate=plate, kind=kind, origin=origin, destination=destination,
                    priority=max(1, min(3, int(priority))), case_ref=case_ref, created_at=t,
                    expires_at=t + validity_s, requested_by=actor)
        self.missions[m.id] = m
        self.audit.append(t, actor, role, "request", m.id, plate_hash=self._plate_hash(plate), kind=kind,
                          origin=origin, destination=destination, priority=m.priority, case_ref=case_ref,
                          expires_at=m.expires_at)
        return m

    def verify(self, mission_id: str, actor: str, role: str, t: float, policy: Optional[str] = None) -> Mission:
        self._check_role(role, "verify")
        m = self._get(mission_id)
        if role.startswith("policy:") and m.kind != "ENROLLED_FLEET":
            raise PermissionError("automatic policy approval only covers enrolled fleets")
        m.authorised_by, m.policy = actor, policy or role
        return self._move(m, S.VERIFIED, t, actor, role, "verify", policy=m.policy)

    def reject(self, mission_id: str, actor: str, role: str, t: float, reason: str) -> Mission:
        self._check_role(role, "reject")
        m = self._get(mission_id)
        m.closed_reason = reason
        return self._move(m, S.REJECTED, t, actor, role, "reject", reason=reason)

    def activate(self, mission_id: str, actor: str, role: str, t: float) -> Mission:
        self._check_role(role, "activate")
        m = self._get(mission_id)
        if t >= m.expires_at:
            self.expire_due(t)
            raise MissionError(f"{m.id} has expired")
        m.activated_at = t
        return self._move(m, S.ACTIVE, t, actor, role, "activate")

    def cancel(self, mission_id: str, actor: str, role: str, t: float, reason: str = "cancelled") -> Mission:
        self._check_role(role, "cancel")
        m = self._get(mission_id)
        m.closed_reason = reason
        return self._move(m, S.CANCELLED, t, actor, role, "cancel", reason=reason)

    def revoke(self, mission_id: str, actor: str, role: str, t: float, reason: str) -> Mission:
        self._check_role(role, "revoke")
        m = self._get(mission_id)
        m.closed_reason = reason
        return self._move(m, S.REVOKED, t, actor, role, "revoke", reason=reason)

    def suspend(self, mission_id: str, t: float, reason: str) -> Mission:
        m = self._get(mission_id)
        return self._move(m, S.SUSPENDED, t, "trip-service", "system", "suspend", reason=reason)

    def resume(self, mission_id: str, actor: str, role: str, t: float) -> Mission:
        self._check_role(role, "resume")
        m = self._get(mission_id)
        m.last_seen_at = t
        return self._move(m, S.ACTIVE, t, actor, role, "resume")

    def mark_arrival_pending(self, mission_id: str, t: float, evidence: str) -> Mission:
        m = self._get(mission_id)
        return self._move(m, S.ARRIVAL_PENDING, t, "trip-service", "system", "arrival_pending", evidence=evidence)

    def close(self, mission_id: str, actor: str, role: str, t: float, reason: str = "arrival confirmed") -> Mission:
        """Closure needs an authenticated confirmation, never just 'the vehicle vanished from view' (IV-G)."""
        self._check_role(role, "close")
        m = self._get(mission_id)
        m.closed_reason = reason
        return self._move(m, S.CLOSED, t, actor, role, "close", reason=reason)

    # -- time and evidence --
    def expire_due(self, t: float) -> List[Mission]:
        out = []
        for m in self.missions.values():
            if not m.terminal and t >= m.expires_at:
                m.closed_reason = "expired"
                self._move(m, S.EXPIRED, t, "trip-service", "system", "expire")
                out.append(m)
        return out

    def check_no_show(self, t: float) -> List[Mission]:
        if self.no_show_s is None:
            return []
        out = []
        for m in self.missions.values():
            if m.state == S.ACTIVE:
                last = m.last_seen_at if m.last_seen_at is not None else m.activated_at
                if last is not None and t - last > self.no_show_s:
                    self.suspend(m.id, t, f"no associated observation for {t - last:.0f}s")
                    out.append(m)
        return out

    def tick(self, t: float) -> None:
        self.expire_due(t)
        self.check_no_show(t)

    def record_association(self, mission_id: str, t: float, camera: str, score: float) -> None:
        m = self._get(mission_id)
        m.last_seen_at = t
        self.audit.append(t, "association", "system", "observation", m.id, camera=camera, score=round(score, 4))

    def record_decision(self, t: float, junction: str, mission_id: Optional[str], decision: str, **details) -> None:
        self.audit.append(t, "coordinator", "system", decision, mission_id, junction=junction, **details)

    def grants_priority(self, mission_id: str, t: float) -> bool:
        m = self.missions.get(mission_id)
        return bool(m and m.state == S.ACTIVE and m.created_at <= t < m.expires_at)

    def active(self, t: float) -> List[Mission]:
        return [m for m in self.missions.values() if self.grants_priority(m.id, t)]
