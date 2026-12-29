import pytest

from corridor.mission import MissionError, MissionRegistry, MissionState as S


def new_active(reg, plate="OD02AB1234", t=0.0, kind="ENROLLED_FLEET"):
    m = reg.request("call-taker", "requester", plate, "W2", "E3", t, 600, kind=kind)
    reg.verify(m.id, "officer", "traffic_authority", t + 1)
    reg.activate(m.id, "officer", "traffic_authority", t + 2)
    return m


def test_happy_path_and_closure():
    reg = MissionRegistry()
    m = new_active(reg)
    assert reg.grants_priority(m.id, 10)
    reg.mark_arrival_pending(m.id, 100, "geofence")
    assert not reg.grants_priority(m.id, 101)
    reg.close(m.id, "hospital", "receiver", 110)
    assert m.state == S.CLOSED
    assert [h[2] for h in m.history] == ["VERIFIED", "ACTIVE", "ARRIVAL_PENDING", "CLOSED"]


def test_requested_mission_grants_nothing():
    reg = MissionRegistry()
    m = reg.request("call-taker", "requester", "OD02AB1234", "W2", "E3", 0, 600)
    assert not reg.grants_priority(m.id, 1)
    reg.verify(m.id, "officer", "traffic_authority", 1)
    assert not reg.grants_priority(m.id, 2)


def test_roles_are_enforced():
    reg = MissionRegistry()
    m = reg.request("call-taker", "requester", "OD02AB1234", "W2", "E3", 0, 600)
    with pytest.raises(PermissionError):
        reg.verify(m.id, "call-taker", "requester", 1)
    with pytest.raises(PermissionError):
        reg.request("x", "receiver", "OD02AB9999", "W2", "E3", 0, 600)


def test_policy_auto_approval_only_for_enrolled_fleet():
    reg = MissionRegistry()
    m = reg.request("call-taker", "requester", "OD02AB1234", "W2", "E3", 0, 600, kind="PRIVATE_PATIENT")
    with pytest.raises(PermissionError):
        reg.verify(m.id, "auto", "policy:enrolled_fleet", 1)
    m2 = reg.request("call-taker", "requester", "OD02CD1234", "W2", "E3", 0, 600)
    reg.verify(m2.id, "auto", "policy:enrolled_fleet", 1)
    assert m2.state == S.VERIFIED


def test_illegal_transition_rejected():
    reg = MissionRegistry()
    m = reg.request("call-taker", "requester", "OD02AB1234", "W2", "E3", 0, 600)
    with pytest.raises(MissionError):
        reg.activate(m.id, "officer", "traffic_authority", 1)     # not verified yet
    with pytest.raises(MissionError):
        reg.close(m.id, "officer", "traffic_authority", 1)        # closure needs arrival first


def test_validity_limits_and_expiry():
    reg = MissionRegistry()
    with pytest.raises(MissionError):
        reg.request("c", "requester", "OD02AB1234", "W2", "E3", 0, 46 * 60, kind="PRIVATE_PATIENT")
    m = new_active(reg)
    assert reg.grants_priority(m.id, 599)
    reg.tick(600)
    assert m.state == S.EXPIRED and not reg.grants_priority(m.id, 600)


def test_activation_after_expiry_fails():
    reg = MissionRegistry()
    m = reg.request("c", "requester", "OD02AB1234", "W2", "E3", 0, 60)
    reg.verify(m.id, "officer", "traffic_authority", 1)
    with pytest.raises(MissionError):
        reg.activate(m.id, "officer", "traffic_authority", 61)
    assert m.state == S.EXPIRED


def test_one_open_mission_per_plate():
    reg = MissionRegistry()
    new_active(reg, plate="OD02AB1234")
    with pytest.raises(MissionError):
        reg.request("c", "requester", "od 02 ab 1234", "W2", "E3", 5, 600)


def test_no_show_suspends_then_resume():
    reg = MissionRegistry(no_show_s=60)
    m = new_active(reg)
    reg.tick(50)
    assert m.state == S.ACTIVE
    reg.tick(70)
    assert m.state == S.SUSPENDED and not reg.grants_priority(m.id, 70)
    reg.resume(m.id, "officer", "traffic_authority", 80)
    assert reg.grants_priority(m.id, 81)


def test_audit_chain_detects_tampering_and_hides_plate():
    reg = MissionRegistry()
    m = new_active(reg, plate="OD02AB1234")
    reg.record_association(m.id, 20, "J21", 0.97)
    assert reg.audit.verify()
    assert "OD02AB1234" not in str(reg.audit.records)
    reg.audit.records[1]["actor"] = "someone-else"
    assert not reg.audit.verify()


def test_audit_chain_detects_deletion():
    reg = MissionRegistry()
    new_active(reg)
    del reg.audit.records[1]
    assert not reg.audit.verify()
