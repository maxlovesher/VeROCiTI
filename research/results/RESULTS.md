# Green-corridor evaluation results

Generated 2026-12-08 by `research/run_experiments.py`. **Simulation results** on a 4x4 grid of 200 m links with mixed Indian traffic; every junction runs VeROCiTI's own signal agent (`city flow model/agent.py`). 10 independent seeds per cell, identical for every controller; 300 s warm-up, 900 s measured, emergency dispatched at t = 300 s. Mean ± standard deviation over seeds.

Camera observations are **simulated** (synthetic plates read through a noisy OCR channel, default 3% character error, 10% unreadable). None of these figures is real ANPR accuracy.

Association thresholds: tau = 0.4, delta = 0.35 (calibrated on separate seeds by `research/calibrate.py`, before any of these runs).

B0 = fixed-time signals, no priority. B1 = VeROCiTI's existing corridor (fewest-hops route, ETA trigger, fuzzy plate matching, camera-triggered pre-emption for enrolled plates). P = proposed controller.

## Table I — single emergency, low demand (120 vehicles in the network)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 224 ± 7 | 90 ± 8 | 87 ± 11 |
| Ordinary-vehicle delay (s/veh) | 100 ± 4 | 68 ± 2 | 67 ± 2 |
| Maximum queue (vehicles) | 11 ± 1 | 8.9 ± 0.9 | 9.2 ± 0.8 |
| Throughput (veh/h) | 2112 ± 52 | 2641 ± 43 | 2661 ± 54 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.2 ± 0.4 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 20 ± 23 | 18 ± 15 |

- Emergency time, P − B1 (paired by seed): -3.6 s, 95% CI [-13.4, +6.2], Wilcoxon p = 0.652 (n = 10)
- Emergency time, P − B0 (paired by seed): -137.4 s, 95% CI [-146.5, -128.3], Wilcoxon p = 0.00195 (n = 10)
- Ordinary delay, P − B1: -0.51 s/veh, 95% CI [-1.81, +0.79], p = 0.496

## Table I — single emergency, medium demand (200 vehicles in the network)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 225 ± 5 | 97 ± 7 | 96 ± 13 |
| Ordinary-vehicle delay (s/veh) | 104 ± 2 | 72 ± 1 | 73 ± 1 |
| Maximum queue (vehicles) | 14 ± 1 | 13 ± 1 | 13 ± 1 |
| Throughput (veh/h) | 3452 ± 50 | 4266 ± 63 | 4235 ± 61 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.2 ± 0.4 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 22 ± 18 | 25 ± 23 |

- Emergency time, P − B1 (paired by seed): -0.4 s, 95% CI [-10.6, +9.8], Wilcoxon p = 1 (n = 10)
- Emergency time, P − B0 (paired by seed): -128.7 s, 95% CI [-138.4, -119.0], Wilcoxon p = 0.00195 (n = 10)
- Ordinary delay, P − B1: +1.15 s/veh, 95% CI [+0.04, +2.26], p = 0.0488

## Table I — single emergency, high demand (280 vehicles in the network)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 227 ± 7 | 94 ± 10 | 95 ± 12 |
| Ordinary-vehicle delay (s/veh) | 109 ± 2 | 79 ± 2 | 79 ± 2 |
| Maximum queue (vehicles) | 16 ± 1 | 16 ± 1 | 16 ± 1 |
| Throughput (veh/h) | 4719 ± 64 | 5753 ± 110 | 5730 ± 90 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.1 ± 0.3 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 1.8 ± 5.7 | 15 ± 21 |

- Emergency time, P − B1 (paired by seed): +1.1 s, 95% CI [-12.2, +14.4], Wilcoxon p = 0.93 (n = 10)
- Emergency time, P − B0 (paired by seed): -131.7 s, 95% CI [-143.9, -119.5], Wilcoxon p = 0.00195 (n = 10)
- Ordinary delay, P − B1: -0.00 s/veh, 95% CI [-1.45, +1.45], p = 0.846

## Scenarios (medium demand)

### Single emergency (enrolled ambulance)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 225 ± 5 | 97 ± 7 | 96 ± 13 |
| Ordinary-vehicle delay (s/veh) | 104 ± 2 | 72 ± 1 | 73 ± 1 |
| Maximum queue (vehicles) | 14 ± 1 | 13 ± 1 | 13 ± 1 |
| Throughput (veh/h) | 3452 ± 50 | 4266 ± 63 | 4235 ± 61 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.2 ± 0.4 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 22 ± 18 | 25 ± 23 |

P − B1 emergency time: -0.4 s, 95% CI [-10.6, +9.8], p = 1.

### Private vehicle carrying a patient (operator-authorised mission)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 226 ± 5 | 146 ± 10 | 99 ± 10 |
| Ordinary-vehicle delay (s/veh) | 103 ± 2 | 71 ± 2 | 72 ± 3 |
| Maximum queue (vehicles) | 14 ± 1 | 13 ± 1 | 13 ± 1 |
| Throughput (veh/h) | 3463 ± 49 | 4305 ± 78 | 4282 ± 95 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 0.0 ± 0.0 | 16 ± 13 |

P − B1 emergency time: -47.4 s, 95% CI [-57.6, -37.2], p = 0.00195.

### Two emergencies, compatible routes

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 161 ± 22 | 85 ± 4 | 84 ± 7 |
| Ordinary-vehicle delay (s/veh) | 105 ± 2 | 72 ± 2 | 72 ± 1 |
| Maximum queue (vehicles) | 14 ± 2 | 13 ± 2 | 12 ± 1 |
| Throughput (veh/h) | 3428 ± 57 | 4241 ± 58 | 4257 ± 34 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.8 ± 0.4 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 13 ± 12 | 28 ± 25 |
| Emergency A travel time (s) | 225 ± 4 | 97 ± 7 | 98 ± 11 |
| Emergency B travel time (s) | 96 ± 43 | 73 ± 5 | 71 ± 11 |

P − B1 emergency time: -0.9 s, 95% CI [-6.5, +4.7], p = 0.791.

### Two emergencies crossing at one junction

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 182 ± 3 | 92 ± 7 | 94 ± 6 |
| Ordinary-vehicle delay (s/veh) | 104 ± 3 | 73 ± 2 | 73 ± 2 |
| Maximum queue (vehicles) | 14 ± 1 | 14 ± 1 | 13 ± 1 |
| Throughput (veh/h) | 3456 ± 65 | 4222 ± 59 | 4232 ± 96 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 1.1 ± 0.3 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 16 ± 20 | 35 ± 22 |
| Emergency A travel time (s) | 225 ± 4 | 104 ± 9 | 103 ± 11 |
| Emergency B travel time (s) | 139 ± 5 | 80 ± 8 | 84 ± 5 |

P − B1 emergency time: +1.9 s, 95% CI [-4.4, +8.2], p = 0.311.

### Blocked downstream link on the baseline route

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | – | – | 94 ± 9 |
| Ordinary-vehicle delay (s/veh) | 101 ± 6 | 65 ± 4 | 64 ± 3 |
| Maximum queue (vehicles) | 20 ± 1 | 20 ± 1 | 20 ± 1 |
| Throughput (veh/h) | 1548 ± 217 | 1506 ± 290 | 1553 ± 277 |
| Emergency completion (%) | 0 | 0 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 1.0 ± 0.5 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 40 ± 3 | 21 ± 19 |

### Missed / late observations (50% camera coverage, 10% OCR char error, 25% unreadable)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 225 ± 5 | 100 ± 6 | 114 ± 16 |
| Ordinary-vehicle delay (s/veh) | 104 ± 2 | 73 ± 2 | 74 ± 2 |
| Maximum queue (vehicles) | 14 ± 1 | 13 ± 1 | 13 ± 1 |
| Throughput (veh/h) | 3452 ± 50 | 4215 ± 71 | 4204 ± 49 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.1 ± 0.3 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 76 ± 16 | 66 ± 13 |

P − B1 emergency time: +14.4 s, 95% CI [+4.3, +24.5], p = 0.00977.

### Enrolled ambulance with an expired mission (no genuine emergency)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | – | – | – |
| Ordinary-vehicle delay (s/veh) | 104 ± 2 | 72 ± 2 | 71 ± 2 |
| Maximum queue (vehicles) | 14 ± 1 | 13 ± 1 | 13 ± 1 |
| Throughput (veh/h) | 3452 ± 50 | 4276 ± 60 | 4311 ± 78 |
| Emergency completion (%) | – | – | – |
| Safety violations (count) | 0.0 ± 0.0 | 0.5 ± 0.7 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 4.4 ± 0.7 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 58 ± 13 | 0.0 ± 0.0 |

### Unauthorised plate one confusable character from an off-duty enrolled ambulance (no genuine emergency)

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | – | – | – |
| Ordinary-vehicle delay (s/veh) | 103 ± 2 | 71 ± 1 | 71 ± 2 |
| Maximum queue (vehicles) | 14 ± 1 | 13 ± 1 | 13 ± 1 |
| Throughput (veh/h) | 3463 ± 49 | 4290 ± 57 | 4305 ± 78 |
| Emergency completion (%) | – | – | – |
| Safety violations (count) | 0.0 ± 0.0 | 0.2 ± 0.4 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 3.1 ± 1.1 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 41 ± 15 | 0.0 ± 0.0 |

### Genuine ambulance plus a car whose plate is one confusable character from it, crossing its route

| Metric | B0 | B1 | P |
|---|---:|---:|---:|
| Emergency travel time (s) | 225 ± 5 | 97 ± 7 | 97 ± 12 |
| Ordinary-vehicle delay (s/veh) | 105 ± 2 | 72 ± 2 | 72 ± 2 |
| Maximum queue (vehicles) | 14 ± 1 | 13 ± 1 | 14 ± 2 |
| Throughput (veh/h) | 3425 ± 41 | 4264 ± 71 | 4237 ± 73 |
| Emergency completion (%) | 100 | 100 | 100 |
| Safety violations (count) | 0.0 ± 0.0 | 0.2 ± 0.4 | 0.0 ± 0.0 |
| False pre-emptions (count) | 0.0 ± 0.0 | 0.8 ± 0.4 | 0.0 ± 0.0 |
| Priority time with no genuine emergency approaching (s) | 0.0 ± 0.0 | 14 ± 13 | 26 ± 17 |

P − B1 emergency time: -0.1 s, 95% CI [-10.7, +10.5], p = 1.

## Ablation (medium demand): P with one component removed

| Scenario | Variant | Emergency time (s) | Ordinary delay (s/veh) | Safety violations | False pre-emptions | Wasted priority (s) |
|---|---|---:|---:|---:|---:|---:|
| single | P | 96 ± 13 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 25 ± 23 |
| single | P-flush | 97 ± 13 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 23 |
| single | P-reroute | 96 ± 13 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 25 ± 23 |
| single | P-gateway | 92 ± 8 | 73 ± 1 | 1.0 ± 0.7 | 0.0 ± 0.0 | 25 ± 25 |
| single | P-plausibility | 96 ± 13 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 25 ± 23 |
| single | P-margin | 96 ± 13 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 25 ± 23 |
| single | P-lookahead | 94 ± 9 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 25 ± 22 |
| single | P-priority | 96 ± 13 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 25 ± 23 |
| single | P-fuzzy | 96 ± 13 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 20 ± 20 |
| blocked | P | 94 ± 9 | 64 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 21 ± 19 |
| blocked | P-flush | 94 ± 9 | 64 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 21 ± 19 |
| blocked | P-reroute | 94 ± 9 | 64 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 21 ± 19 |
| blocked | P-gateway | 91 ± 11 | 63 ± 2 | 0.9 ± 0.7 | 0.0 ± 0.0 | 29 ± 25 |
| blocked | P-plausibility | 94 ± 9 | 64 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 21 ± 19 |
| blocked | P-margin | 94 ± 9 | 64 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 21 ± 19 |
| blocked | P-lookahead | 94 ± 9 | 64 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 21 ± 19 |
| blocked | P-priority | 94 ± 9 | 64 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 21 ± 19 |
| blocked | P-fuzzy | 92 ± 10 | 65 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 10 ± 13 |
| degraded | P | 114 ± 16 | 74 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 66 ± 13 |
| degraded | P-flush | 114 ± 16 | 74 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 66 ± 13 |
| degraded | P-reroute | 114 ± 16 | 74 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 66 ± 13 |
| degraded | P-gateway | 112 ± 17 | 72 ± 1 | 1.2 ± 0.6 | 0.0 ± 0.0 | 69 ± 14 |
| degraded | P-plausibility | 114 ± 16 | 74 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 66 ± 13 |
| degraded | P-margin | 114 ± 16 | 74 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 64 ± 18 |
| degraded | P-lookahead | 100 ± 9 | 73 ± 1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 74 ± 19 |
| degraded | P-priority | 114 ± 16 | 74 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 66 ± 13 |
| degraded | P-fuzzy | 106 ± 17 | 74 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 57 ± 21 |
| two_conflicting | P | 94 ± 6 | 73 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 35 ± 22 |
| two_conflicting | P-flush | 94 ± 6 | 73 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 34 ± 23 |
| two_conflicting | P-reroute | 94 ± 6 | 73 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 35 ± 22 |
| two_conflicting | P-gateway | 90 ± 6 | 73 ± 1 | 1.7 ± 0.5 | 0.0 ± 0.0 | 28 ± 24 |
| two_conflicting | P-plausibility | 94 ± 6 | 73 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 35 ± 22 |
| two_conflicting | P-margin | 94 ± 6 | 73 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 35 ± 22 |
| two_conflicting | P-lookahead | 93 ± 5 | 73 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 35 ± 22 |
| two_conflicting | P-priority | 94 ± 6 | 73 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 35 ± 22 |
| two_conflicting | P-fuzzy | 93 ± 5 | 73 ± 3 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 19 |
| lookalike_active | P | 97 ± 12 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 17 |
| lookalike_active | P-flush | 97 ± 12 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 17 |
| lookalike_active | P-reroute | 97 ± 12 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 17 |
| lookalike_active | P-gateway | 96 ± 11 | 73 ± 2 | 1.3 ± 0.9 | 0.0 ± 0.0 | 31 ± 30 |
| lookalike_active | P-plausibility | 97 ± 12 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 17 |
| lookalike_active | P-margin | 98 ± 12 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 25 ± 19 |
| lookalike_active | P-lookahead | 97 ± 12 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 17 |
| lookalike_active | P-priority | 97 ± 12 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 26 ± 17 |
| lookalike_active | P-fuzzy | 96 ± 13 | 72 ± 2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 13 ± 17 |

## RQ4 — perception quality (single emergency, medium demand)

Emergency travel time (s), B1 / P. Rows: OCR character-error rate; columns: share of junctions with a camera.

| char error | coverage 100% | coverage 50% | coverage 25% |
|---|---:|---:|---:|
| 0% | 97 / 96 | 99 / 99 | 99 / 107 |
| 5% | 97 / 95 | 99 / 104 | 100 / 108 |
| 10% | 97 / 97 | 99 / 108 | 100 / 113 |
| 20% | 96 / 106 | 100 / 121 | 100 / 120 |

## Table II (simulated observations only) — association outcomes

Counts pooled over seeds. *Target* reads are camera reads of a genuine, authorised emergency vehicle; *other* reads are every other vehicle compared against the active missions (P) or the enrolled fleet list (B1).

| Scenario | Controller | Target reads | Accepted | Missed-match rate | Other reads | False accepts | False-accept rate |
|---|---|---:|---:|---:|---:|---:|---:|
| single | B1 | 50 | 39 | 2.5% | 56145 | 0 | 0.0000% |
| single | P | 50 | 38 | 13.6% | 4621 | 0 | 0.0000% |
| private | B1 | 0 | 0 | – | 56653 | 0 | 0.0000% |
| private | P | 40 | 34 | 8.1% | 3447 | 0 | 0.0000% |
| degraded | B1 | 23 | 13 | 18.8% | 23231 | 0 | 0.0000% |
| degraded | P | 26 | 8 | 57.9% | 2274 | 0 | 0.0000% |
| lookalike | B1 | 0 | 0 | – | 56423 | 31 | 0.0549% |
| lookalike | P | 0 | 0 | – | 0 | 0 | – |
| lookalike_active | B1 | 50 | 46 | 0.0% | 56071 | 31 | 0.0553% |
| lookalike_active | P | 50 | 34 | 20.9% | 4656 | 0 | 0.0000% |
| expired | B1 | 0 | 0 | – | 56369 | 44 | 0.0781% |
| expired | P | 0 | 0 | – | 0 | 0 | – |

Missed-match rate is over readable target reads (an unreadable plate is a coverage gap, not a miss).
