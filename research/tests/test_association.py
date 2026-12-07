import random

from corridor import association as A
from corridor import plates

HOPS = {"J20": {"J21": 1, "J22": 2}, "J21": {"J20": 1, "J22": 1}, "J22": {"J21": 1, "J20": 2}}


def ctx(plate, mid="M1", route=("J21", "J22"), last_j=None, last_t=None):
    return A.MissionContext(mid, plate, list(route), last_j, last_t, 0.0, 1e9)


def obs(read, conf=0.95, t=10.0, j="J21"):
    return A.Observation(t, j, j, read, [conf] * len(read))


def test_plate_format_and_lookalike():
    rng = random.Random(0)
    for _ in range(200):
        p = plates.random_plate(rng)
        assert plates.is_valid(p)
        q = plates.lookalike(p, rng)
        assert plates.is_valid(q) and q != p
        assert sum(a != b for a, b in zip(p, q)) == 1


def test_ocr_channel_is_seeded():
    ch = plates.OCRChannel(char_error=0.2, unreadable=0.1)
    a = [ch.read("OD02AB1234", random.Random(5)) for _ in range(3)]
    b = [ch.read("OD02AB1234", random.Random(5)) for _ in range(3)]
    assert a == b


def test_clean_read_is_accepted():
    r = A.Associator(tau=0.4, delta=0.35).associate(obs("OD02AB1234"), [ctx("OD02AB1234")], HOPS, 200)
    assert r["decision"] == "ACCEPT" and r["mission_id"] == "M1"


def test_confident_lookalike_is_not_accepted():
    # OD02OB1234 is a different, valid plate one confusable character (O/D) from the mission's;
    # read with high confidence, it is evidence AGAINST the mission (fuzzy matching accepts it)
    assoc = A.Associator(tau=0.4, delta=0.35)
    r = assoc.associate(obs("OD02OB1234", conf=0.97), [ctx("OD02DB1234")], HOPS, 200)
    assert r["decision"] != "ACCEPT"


def test_unsure_confusion_is_not_a_confident_accept_of_wrong_plate():
    # the read's uncertain character could be either; the null (a different plate) competes
    read = "OD02OB1234"
    confs = [0.95] * 10
    confs[4] = 0.40
    o = A.Observation(10.0, "J21", "J21", read, confs)
    r = A.Associator(tau=0.4, delta=0.35).associate(o, [ctx("OD02DB1234")], HOPS, 200)
    assert r["s1"] < 0.99   # never certain


def test_unreadable():
    o = A.Observation(10.0, "J21", "J21", None, None)
    assert A.Associator().associate(o, [ctx("OD02AB1234")], HOPS, 200)["decision"] == "UNREADABLE"


def test_random_plate_rejected():
    r = A.Associator(tau=0.4, delta=0.35).associate(obs("OD17XY9876"), [ctx("OD02AB1234")], HOPS, 200)
    assert r["decision"] == "REJECT"


def test_validity_window_is_a_hard_gate():
    m = A.MissionContext("M1", "OD02AB1234", ["J21"], None, None, 0.0, 5.0)
    r = A.Associator(tau=0.4, delta=0.35).associate(obs("OD02AB1234", t=10.0), [m], HOPS, 200)
    assert r["decision"] != "ACCEPT"


def test_plausibility_penalises_impossible_speed_and_off_route():
    m = ctx("OD02AB1234", last_j="J20", last_t=9.0)
    # J20 -> J22 is 400 m; 1 s later would be 400 m/s
    assert A.plausibility(obs("OD02AB1234", t=10.0, j="J22"), m, HOPS, 200) < 0.05
    m2 = ctx("OD02AB1234", route=("J22",))
    far = A.plausibility(obs("OD02AB1234", j="J99"), m2, HOPS, 200)
    near = A.plausibility(obs("OD02AB1234", j="J22"), m2, HOPS, 200)
    assert far < near


def test_two_missions_margin_forces_abstain():
    # two active missions whose plates differ only in O vs D at position 5; the camera read that
    # character with low confidence, so it cannot tell them apart -> must abstain, not guess
    read = "OD02OB1234"
    confs = [0.95] * 10
    confs[4] = 0.40
    o = A.Observation(10.0, "J21", "J21", read, confs)
    ms = [ctx("OD02OB1234", "M1"), ctx("OD02DB1234", "M2")]
    r = A.Associator(tau=0.4, delta=0.35).associate(o, ms, HOPS, 200)
    assert r["decision"] == "ABSTAIN"
    # without the margin rule the same read is accepted for whichever scores higher
    r2 = A.Associator(tau=0.4, delta=0.35, use_margin=False).associate(o, ms, HOPS, 200)
    assert r2["s1"] >= r2["s2"]


def test_calibration_file_meets_target():
    import json
    with open(A.CALIBRATION_FILE, encoding="utf-8") as f:
        cal = json.load(f)
    assert cal["calibration"]["far_lookalike"] <= cal["target_far_lookalike"]
    assert 0 < cal["tau"] <= 1 and 0 <= cal["delta"] <= 1
