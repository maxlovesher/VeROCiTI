"""
run_experiments.py - the evaluation protocol of the paper (section V), end to end.
==================================================================================
Experiments (all on a 4x4 grid of 200 m links, 300 s warm-up, 900 s measured, same seeds for
every controller):

  table1     single ambulance, low / medium / high demand, B0 vs B1 vs P          (RQ1, RQ2)
  scenarios  every scenario of V-B at medium demand, B0 vs B1 vs P                 (RQ1-RQ3)
  ablation   P with one component removed at a time, on the scenarios it targets  (V-D)
  rq4        OCR character-error rate x camera coverage, B1 vs P                  (RQ4)

Writes research/results/raw.jsonl (one row per run), summary.json and RESULTS.md.

    python research/run_experiments.py                 # everything, 10 seeds
    python research/run_experiments.py --exp table1 --seeds 3
"""

import argparse
import datetime
import json
import math
import multiprocessing as mp
import os
import random
import statistics
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from corridor import association  # noqa: E402
from corridor.controllers import make_controller  # noqa: E402
from corridor.grid import Grid  # noqa: E402
from corridor.plates import OCRChannel, lookalike, random_plate  # noqa: E402
from corridor.sim import EmergencySpec, IncidentSpec, Sim  # noqa: E402

import ambulance  # noqa: E402  (path set up by corridor.sim)

RESULTS = os.path.join(HERE, "results")
GRID = dict(rows=4, cols=4, link_m=200.0)
WARMUP_S, MEASURE_S = 300, 900
DISPATCH_T = 300
DEMAND = {"low": 120, "medium": 200, "high": 280}       # vehicles kept in the network
DEFAULT_OCR = dict(char_error=0.03, unreadable=0.10)
# Seeds 1-99 were used while developing the controllers; reported results use seeds from 201 on,
# which were never looked at during development. Calibration uses 1000-2999 (plate RNG only).
FINAL_SEED_START = 201
SCENARIOS = ["single", "private", "two_compatible", "two_conflicting", "blocked", "degraded", "expired",
             "lookalike", "lookalike_active"]
SCENARIO_TITLES = {
    "single": "Single emergency (enrolled ambulance)",
    "private": "Private vehicle carrying a patient (operator-authorised mission)",
    "two_compatible": "Two emergencies, compatible routes",
    "two_conflicting": "Two emergencies crossing at one junction",
    "blocked": "Blocked downstream link on the baseline route",
    "degraded": "Missed / late observations (50% camera coverage, 10% OCR char error, 25% unreadable)",
    "expired": "Enrolled ambulance with an expired mission (no genuine emergency)",
    "lookalike": "Unauthorised plate one confusable character from an off-duty enrolled ambulance (no genuine emergency)",
    "lookalike_active": "Genuine ambulance plus a car whose plate is one confusable character from it, crossing its route",
}
ABLATION_SCENARIOS = ["single", "blocked", "degraded", "two_conflicting", "lookalike_active"]
ABLATIONS = ["P", "P-flush", "P-reroute", "P-gateway", "P-plausibility", "P-margin", "P-lookahead", "P-priority",
             "P-fuzzy"]
RQ4_ERRORS = [0.0, 0.05, 0.10, 0.20]
RQ4_COVERAGE = [1.0, 0.5, 0.25]


def bfs_nodes(grid, origin, dest):
    path = ambulance.shortest_path(grid.boundary_junction(origin), grid.boundary_junction(dest),
                                   grid.junction_adjacency)
    return [origin] + path + [dest]


def build(scenario, seed):
    """Specs, incidents, OCR channel, camera coverage and enrolled fleet plates for one run."""
    grid = Grid(**GRID)
    rng = random.Random(seed * 1000 + 17)
    fleet = [random_plate(rng) for _ in range(6)]
    ocr = dict(DEFAULT_OCR)
    coverage = 1.0
    incidents = []
    a = EmergencySpec("A", fleet[0], "W2", "E3", DISPATCH_T, "ambulance", priority=2)
    if scenario == "single":
        specs = [a]
    elif scenario == "private":
        specs = [EmergencySpec("A", random_plate(rng), "W2", "E3", DISPATCH_T, "private", priority=2)]
    elif scenario == "two_compatible":
        specs = [a, EmergencySpec("B", fleet[1], "W2", "E2", DISPATCH_T + 15, "ambulance", priority=2)]
    elif scenario == "two_conflicting":
        specs = [a, EmergencySpec("B", fleet[1], "N3", "S3", DISPATCH_T, "ambulance", priority=3)]
    elif scenario == "blocked":
        specs = [a]
        js = [n for n in bfs_nodes(grid, "W2", "E3") if grid.is_junction(n)]
        incidents = [IncidentSpec(grid.road(js[1], js[2]), 100.0, 120, WARMUP_S + MEASURE_S)]
    elif scenario == "degraded":
        specs = [a]
        coverage = 0.5
        ocr = dict(char_error=0.10, unreadable=0.25)
    elif scenario == "expired":
        specs = [EmergencySpec("X", fleet[2], "W2", "E3", DISPATCH_T, "expired_ambulance",
                               nodes=bfs_nodes(grid, "W2", "E3"))]
    elif scenario == "lookalike_active":
        fake = lookalike(fleet[0], rng)
        specs = [a, EmergencySpec("L", fake, "N3", "S3", DISPATCH_T + 10, "lookalike",
                                  nodes=bfs_nodes(grid, "N3", "S3"))]
    elif scenario == "lookalike":
        specs = [EmergencySpec("L", lookalike(fleet[0], rng), "W2", "E3", DISPATCH_T, "lookalike",
                               nodes=bfs_nodes(grid, "W2", "E3"))]
    else:
        raise ValueError(scenario)
    return grid, specs, incidents, ocr, coverage, fleet


def run_one(job):
    t0 = time.time()
    grid, specs, incidents, ocr, coverage, fleet = build(job["scenario"], job["seed"])
    if job.get("char_error") is not None:
        ocr["char_error"] = job["char_error"]
    if job.get("coverage") is not None:
        coverage = job["coverage"]
    ctrl = make_controller(job["controller"], fleet)
    sim = Sim(grid, ctrl, DEMAND[job["demand"]], job["seed"], specs, incidents, OCRChannel(**ocr), coverage,
              WARMUP_S, MEASURE_S)
    res = sim.run()
    times = [v for v in res["emergency_time_s"].values() if v is not None]
    res["emergency_mean_s"] = statistics.mean(times) if times else None
    res.update(job)
    res["ocr_char_error"], res["camera_coverage"] = ocr["char_error"], coverage
    res["wall_s"] = round(time.time() - t0, 2)
    return res


def jobs_for(exp, seeds, start=FINAL_SEED_START):
    out = []
    seeds = list(range(start, start + seeds))
    if exp in ("table1", "all"):
        for d in DEMAND:
            for c in ("B0", "B1", "P"):
                out += [{"exp": "table1", "scenario": "single", "demand": d, "controller": c, "seed": s}
                        for s in seeds]
    if exp in ("scenarios", "all"):
        for sc in SCENARIOS:
            for c in ("B0", "B1", "P"):
                out += [{"exp": "scenarios", "scenario": sc, "demand": "medium", "controller": c, "seed": s}
                        for s in seeds]
    if exp in ("ablation", "all"):
        for sc in ABLATION_SCENARIOS:
            for c in ABLATIONS:
                out += [{"exp": "ablation", "scenario": sc, "demand": "medium", "controller": c, "seed": s}
                        for s in seeds]
    if exp in ("rq4", "all"):
        for e in RQ4_ERRORS:
            for cov in RQ4_COVERAGE:
                for c in ("B1", "P"):
                    out += [{"exp": "rq4", "scenario": "single", "demand": "medium", "controller": c, "seed": s,
                             "char_error": e, "coverage": cov} for s in seeds]
    return out


# ---------------------------------------------------------------- statistics
def mean_sd(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not vals:
        return None
    return [statistics.mean(vals), statistics.stdev(vals) if len(vals) > 1 else 0.0, len(vals)]


def paired(a_rows, b_rows, key):
    """Paired comparison on matching seeds: mean(b - a), 95% CI, Wilcoxon signed-rank p."""
    from scipy import stats
    a = {r["seed"]: r[key] for r in a_rows}
    b = {r["seed"]: r[key] for r in b_rows}
    seeds = sorted(s for s in a if s in b and a[s] is not None and b[s] is not None)
    if len(seeds) < 3:
        return None
    d = [b[s] - a[s] for s in seeds]
    m = statistics.mean(d)
    sd = statistics.stdev(d)
    half = stats.t.ppf(0.975, len(d) - 1) * sd / math.sqrt(len(d)) if sd > 0 else 0.0
    try:
        p = float(stats.wilcoxon(d).pvalue) if any(x != 0 for x in d) else 1.0
    except ValueError:
        p = 1.0
    return {"mean_diff": m, "ci95": [m - half, m + half], "p_wilcoxon": p, "n": len(d)}


METRICS = [
    ("emergency_mean_s", "Emergency travel time (s)"),
    ("ordinary_delay_s", "Ordinary-vehicle delay (s/veh)"),
    ("qmax_veh", "Maximum queue (vehicles)"),
    ("throughput_vph", "Throughput (veh/h)"),
    ("emergency_completion", "Emergency completion (%)"),
    ("safety_violations", "Safety violations (count)"),
    ("false_preemptions", "False pre-emptions (count)"),
    ("wasted_priority_s", "Priority time with no genuine emergency approaching (s)"),
]


def fmt(ms, key):
    if ms is None:
        return "–"
    m, sd, _ = ms
    if key == "emergency_completion":
        return f"{100 * m:.0f}"
    if key in ("safety_violations", "false_preemptions"):
        return f"{m:.1f} ± {sd:.1f}"
    return f"{m:.0f} ± {sd:.0f}" if abs(m) >= 10 else f"{m:.1f} ± {sd:.1f}"


def group_rows(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["exp"], r["scenario"], r["demand"], r["controller"], r.get("char_error"), r.get("coverage"))].append(r)
    return groups


def summarise(groups):
    summary = {}
    for k, rs in groups.items():
        entry = {key: mean_sd([r[key] for r in rs]) for key, _ in METRICS}
        perc = defaultdict(int)
        for r in rs:
            for pk, pv in r["perception"].items():
                perc[pk] += int(pv)
        entry["perception"] = dict(perc)
        ids = sorted({mid for r in rs for mid in r["emergency_time_s"]})
        entry["per_mission"] = {mid: mean_sd([r["emergency_time_s"].get(mid) for r in rs]) for mid in ids}
        entry["n"] = len(rs)
        summary["|".join(str(x) for x in k)] = entry
    return summary


def write_markdown(groups, path, seeds):
    g = lambda exp, sc, d, c, e=None, cov=None: groups.get((exp, sc, d, c, e, cov), [])  # noqa: E731
    cal = association.load_thresholds()
    out = [
        "# Green-corridor evaluation results",
        "",
        f"Generated {datetime.date.today().isoformat()} by `research/run_experiments.py`. **Simulation results** "
        f"on a {GRID['rows']}x{GRID['cols']} grid of {GRID['link_m']:.0f} m links with mixed Indian traffic; every "
        f"junction runs VeROCiTI's own signal agent (`city flow model/agent.py`). {seeds} independent seeds per "
        f"cell, identical for every controller; {WARMUP_S} s warm-up, {MEASURE_S} s measured, emergency dispatched "
        f"at t = {DISPATCH_T} s. Mean ± standard deviation over seeds.",
        "",
        "Camera observations are **simulated** (synthetic plates read through a noisy OCR channel, "
        f"default {DEFAULT_OCR['char_error']:.0%} character error, {DEFAULT_OCR['unreadable']:.0%} unreadable). "
        "None of these figures is real ANPR accuracy.",
        "",
        f"Association thresholds: tau = {cal['tau']}, delta = {cal['delta']} (calibrated on separate seeds by "
        "`research/calibrate.py`, before any of these runs).",
        "",
        "B0 = fixed-time signals, no priority. B1 = VeROCiTI's existing corridor (fewest-hops route, ETA trigger, "
        "fuzzy plate matching, camera-triggered pre-emption for enrolled plates). P = proposed controller.",
        "",
    ]
    for d in DEMAND:
        if not g("table1", "single", d, "P"):
            continue
        out += [f"## Table I — single emergency, {d} demand ({DEMAND[d]} vehicles in the network)", "",
                "| Metric | B0 | B1 | P |", "|---|---:|---:|---:|"]
        for key, label in METRICS:
            cells = [fmt(mean_sd([r[key] for r in g("table1", "single", d, c)]), key) for c in ("B0", "B1", "P")]
            out.append(f"| {label} | " + " | ".join(cells) + " |")
        out.append("")
        for a, label in (("B1", "P − B1"), ("B0", "P − B0")):
            pr = paired(g("table1", "single", d, a), g("table1", "single", d, "P"), "emergency_mean_s")
            if pr:
                out.append(f"- Emergency time, {label} (paired by seed): {pr['mean_diff']:+.1f} s, 95% CI "
                           f"[{pr['ci95'][0]:+.1f}, {pr['ci95'][1]:+.1f}], Wilcoxon p = {pr['p_wilcoxon']:.3g} "
                           f"(n = {pr['n']})")
        od = paired(g("table1", "single", d, "B1"), g("table1", "single", d, "P"), "ordinary_delay_s")
        if od:
            out.append(f"- Ordinary delay, P − B1: {od['mean_diff']:+.2f} s/veh, 95% CI [{od['ci95'][0]:+.2f}, "
                       f"{od['ci95'][1]:+.2f}], p = {od['p_wilcoxon']:.3g}")
        out.append("")

    if any(g("scenarios", sc, "medium", "P") for sc in SCENARIOS):
        out += ["## Scenarios (medium demand)", ""]
    for sc in SCENARIOS:
        if not g("scenarios", sc, "medium", "P"):
            continue
        out += [f"### {SCENARIO_TITLES[sc]}", "", "| Metric | B0 | B1 | P |", "|---|---:|---:|---:|"]
        for key, label in METRICS:
            cells = [fmt(mean_sd([r[key] for r in g("scenarios", sc, "medium", c)]), key) for c in ("B0", "B1", "P")]
            out.append(f"| {label} | " + " | ".join(cells) + " |")
        ids = sorted({mid for r in g("scenarios", sc, "medium", "P") for mid in r["emergency_time_s"]})
        if len(ids) > 1:
            for mid in ids:
                cells = [fmt(mean_sd([r["emergency_time_s"].get(mid) for r in g("scenarios", sc, "medium", c)]),
                             "emergency_mean_s") for c in ("B0", "B1", "P")]
                out.append(f"| Emergency {mid} travel time (s) | " + " | ".join(cells) + " |")
        pr = paired(g("scenarios", sc, "medium", "B1"), g("scenarios", sc, "medium", "P"), "emergency_mean_s")
        if pr:
            out += ["", f"P − B1 emergency time: {pr['mean_diff']:+.1f} s, 95% CI [{pr['ci95'][0]:+.1f}, "
                        f"{pr['ci95'][1]:+.1f}], p = {pr['p_wilcoxon']:.3g}."]
        out.append("")

    if any(g("ablation", sc, "medium", "P") for sc in ABLATION_SCENARIOS):
        out += ["## Ablation (medium demand): P with one component removed", "",
                "| Scenario | Variant | Emergency time (s) | Ordinary delay (s/veh) | Safety violations | "
                "False pre-emptions | Wasted priority (s) |", "|---|---|---:|---:|---:|---:|---:|"]
        for sc in ABLATION_SCENARIOS:
            for c in ABLATIONS:
                rs = g("ablation", sc, "medium", c)
                if rs:
                    out.append(f"| {sc} | {c} | " + " | ".join(fmt(mean_sd([r[k] for r in rs]), k) for k in (
                        "emergency_mean_s", "ordinary_delay_s", "safety_violations", "false_preemptions",
                        "wasted_priority_s")) + " |")
        out.append("")

    if g("rq4", "single", "medium", "P", RQ4_ERRORS[0], RQ4_COVERAGE[0]):
        out += ["## RQ4 — perception quality (single emergency, medium demand)", "",
                "Emergency travel time (s), B1 / P. Rows: OCR character-error rate; columns: share of junctions "
                "with a camera.", "",
                "| char error | " + " | ".join(f"coverage {c:.0%}" for c in RQ4_COVERAGE) + " |",
                "|---|" + "---:|" * len(RQ4_COVERAGE)]
        for e in RQ4_ERRORS:
            cells = []
            for cov in RQ4_COVERAGE:
                b1 = mean_sd([r["emergency_mean_s"] for r in g("rq4", "single", "medium", "B1", e, cov)])
                p = mean_sd([r["emergency_mean_s"] for r in g("rq4", "single", "medium", "P", e, cov)])
                cells.append(f"{b1[0]:.0f} / {p[0]:.0f}" if b1 and p else "–")
            out.append(f"| {e:.0%} | " + " | ".join(cells) + " |")
        out.append("")

    if g("scenarios", "single", "medium", "P"):
        out += ["## Table II (simulated observations only) — association outcomes", "",
                "Counts pooled over seeds. *Target* reads are camera reads of a genuine, authorised emergency "
                "vehicle; *other* reads are every other vehicle compared against the active missions (P) or the "
                "enrolled fleet list (B1).", "",
                "| Scenario | Controller | Target reads | Accepted | Missed-match rate | Other reads | False accepts | "
                "False-accept rate |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for sc in ("single", "private", "degraded", "lookalike", "lookalike_active", "expired"):
            for c in ("B1", "P"):
                perc = defaultdict(int)
                for r in g("scenarios", sc, "medium", c):
                    for k, v in r["perception"].items():
                        perc[k] += int(v)
                tr, acc = perc["target_reads"], perc["target_accepted"]
                readable = tr - perc["target_unreadable"]
                oth, fa = perc["other_reads"], perc["false_accepts"]
                miss = f"{1 - acc / readable:.1%}" if readable else "–"
                far = f"{fa / oth:.4%}" if oth else "–"
                out.append(f"| {sc} | {c} | {tr} | {acc} | {miss} | {oth} | {fa} | {far} |")
        out += ["", "Missed-match rate is over readable target reads (an unreadable plate is a coverage gap, not a "
                    "miss).", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="all", choices=["all", "table1", "scenarios", "ablation", "rq4"])
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--seed-start", type=int, default=FINAL_SEED_START)
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", default=RESULTS)
    args = ap.parse_args()
    jobs = jobs_for(args.exp, args.seeds, args.seed_start)
    os.makedirs(args.out, exist_ok=True)
    t0 = time.time()
    rows = []
    with mp.Pool(args.procs) as pool:
        for i, r in enumerate(pool.imap_unordered(run_one, jobs, chunksize=2), 1):
            rows.append(r)
            if i % 50 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)} runs, {time.time() - t0:.0f}s", flush=True)
    rows.sort(key=lambda r: (r["exp"], r["scenario"], r["demand"], r["controller"], str(r.get("char_error")),
                             str(r.get("coverage")), r["seed"]))
    with open(os.path.join(args.out, "raw.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    groups = group_rows(rows)
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"generated": datetime.datetime.now().isoformat(timespec="seconds"), "seeds": args.seeds,
                   "grid": GRID, "demand": DEMAND, "thresholds": association.load_thresholds(),
                   "summary": summarise(groups)}, f, indent=1)
    write_markdown(groups, os.path.join(args.out, "RESULTS.md"), args.seeds)
    print(f"done: {len(rows)} runs in {time.time() - t0:.0f}s -> {args.out}")


if __name__ == "__main__":
    main()
