# VeROCiTI research: authorization-aware emergency green corridor

This folder turns the design in *"Authorization-Aware CCTV-Based Emergency Green Corridor
Framework"* (Biswal) into working code and an experiment that fills the paper's Table I
(traffic outcomes) and Table II (association outcomes).

It compares three controllers on the same simulated city grid:

| Name | What it is |
|---|---|
| **B0** | Fixed-time signals. No emergency priority. |
| **B1** | VeROCiTI as it exists today: the adaptive `TrafficAgent` at every junction, the `ambulance.py` BFS route and ETA trigger, and earliest-ETA arbitration. It uses `plate_match.py` fuzzy matching against the enrolled-fleet list, and any camera hit on an enrolled plate triggers a local hold. |
| **P** | The paper's proposal: B1 plus the extra components in the next table. |

What P adds to B1:

| Component | What it does |
|---|---|
| Mission lifecycle | Only an authorized, time-bounded mission can grant priority. A camera hit alone never can. |
| Association | Confidence-aware plate-to-mission association. It can abstain instead of guessing. |
| Route cost | Dijkstra route C(P,t): travel time + queue + incident. Reroutes only when needed. |
| Downstream flush | Checks the road ahead has room before clearing the approach. |
| Arbitration | Priority-first arbitration between two emergencies. |
| Safety gateway | Never cuts a green below 6 s; keeps the yellow/all-red clearance. |
| Look-ahead | Bounded to 3 junctions past the last confirmed sighting. |
| Closure | Explicit closure with a hash-chained audit log. |

Nothing in the existing app was changed. `research/` only imports `city flow model/agent.py`,
`city flow model/ambulance.py` and `prototype/plate_match.py`.

## Reproduce

```
python research/calibrate.py          # picks tau/delta on seeds 1000-2999, writes corridor/calibration.json
python -m pytest research/tests -q    # 35 tests, ~20 s
python research/run_experiments.py    # final run: seeds 201-210, all experiments, ~8 min on 16 cores
```

The output goes to `research/results/`:

- `RESULTS.md`: the tables;
- `summary.json`: the numbers;
- `raw.jsonl`: one line per simulation run.

Options:

- `--exp table1|scenarios|ablation|rq4` runs one block only.
- `--seeds N --seed-start S` sets which seeds to use.
- `--procs` sets the number of worker processes.
- `--out DIR` changes the output folder.

### Seeds: dev vs final

- Seeds **1–99** were used while building and debugging. Results on them were looked at.
- Seeds **201–210** are the final evaluation. Nothing was tuned after looking at them.
- The association thresholds were calibrated on separate synthetic plate sets: seeds 1000–1999,
  with a 2000–2999 holdout. The target was a ≤0.5% false-accept rate on lookalike plates. They were
  never tuned on traffic runs.

## Layout

| File | Paper section | Contents |
|---|---|---|
| `corridor/mission.py` | III-A, IV-C, IV-G | Mission state machine, role checks, hash-chained audit log (stores a salted plate hash, never the plate) |
| `corridor/plates.py` | V-C | Synthetic Indian plates, lookalike generator, simulated OCR channel with per-character confidence |
| `corridor/association.py` | IV-D | Likelihood model, null hypothesis, route/time plausibility, accept/abstain/reject with τ and δ |
| `calibrate.py` | IV-D | Threshold calibration on held-out synthetic reads |
| `corridor/routing.py` | IV-E | Route cost C(P,t) and deterministic Dijkstra (no U-turns) |
| `corridor/grid.py` | V-A | 4×4 grid, 200 m links |
| `corridor/sim.py` | V-A, V-B | Microsimulator: car-following across junctions (so queues spill back), cameras 80 m before each stop line, metrics |
| `corridor/controllers.py` | IV, V-B | B0, B1, P and the eight ablations |
| `run_experiments.py` | V | Experiment grid, paired statistics, markdown tables |
| `tests/` | — | Unit tests (mission, association, routing) and end-to-end smoke tests |

## Experiments

| Block | Research question | What runs |
|---|---|---|
| Table I | RQ1 | Single ambulance at low / medium / high demand (120 / 200 / 280 vehicles kept in the network). B0 vs B1 vs P. |
| Scenarios | RQ1–RQ3 | Nine scenarios at medium demand, listed below. |
| Ablation | RQ2 | P with one component removed at a time: `P-flush`, `P-reroute`, `P-gateway`, `P-plausibility`, `P-margin`, `P-lookahead`, `P-priority`, `P-fuzzy`. `P-fuzzy` swaps the associator for B1's fuzzy matcher. |
| RQ4 | RQ4 | OCR error rate 0/5/10/20% × camera coverage 100/50/25%, B1 vs P. |

The nine scenarios:

- `single`: one ambulance.
- `private`: a private vehicle on a patient trip.
- `two_compatible`: two ambulances that don't conflict.
- `two_conflicting`: two ambulances whose routes cross.
- `blocked`: an incident on the planned route.
- `degraded`: 50% camera coverage, 10% character errors, 25% unreadable plates.
- `expired`: an ambulance on an expired mission.
- `lookalike`: a car whose plate is one confusable character from a fleet ambulance's.
- `lookalike_active`: the real ambulance and a lookalike car at the same time.

All comparisons are paired by seed. Each one reports:

- the mean difference;
- a 95% t-based confidence interval;
- a Wilcoxon signed-rank p-value.

## Results (final seeds 201–210)

See `results/RESULTS.md` for every table. Summary:

**Where P is clearly better than B1 (today's VeROCiTI):**

| Finding | B1 | P | Statistics |
|---|---|---|---|
| Private vehicle on a patient trip, emergency travel time | 146 s | 99 s | −47 s, 95% CI [−58, −37], p = 0.002 |
| Blocked road on the planned route, trips completed | 0% (B0: 0%) | 100% | see note below |
| Expired mission: false pre-emptions per run | 4.4 | 0 | wasted priority 58 s vs 0 |
| Lookalike plate (car one confusable character from a fleet ambulance): false pre-emptions per run | 3.1 | 0 | B1's fuzzy matcher accepted 31 lookalike reads; P accepted none |
| Signal-safety violations per run (green cut below 6 s, or green-to-green with no clearance) | 0.1–1.1 in every scenario | 0 everywhere | — |

Why B1 is slower for the private vehicle: B1 has no way to authorize one, so it gets no priority.

Note on the blocked road: P avoids the blocked link because its route cost already includes the
incident at dispatch time. Turning off mid-trip rerouting (`P-reroute`) changes nothing in this
scenario.

**Where P is no better than B1:**

- **Routine single-ambulance trips.** At low, medium and high demand P and B1 are within ±4 s,
  and no difference is significant. For example, at medium demand P − B1 = −0.4 s, CI [−11, +10].
  Both are about 130 s faster than fixed time (B0), with p = 0.002.
- **Two ambulances, compatible or crossing.** Not significantly different.
- **Ordinary traffic.** Delay is the same within about 1 s/veh. At medium demand P is +1.2 s/veh,
  p = 0.049: a small cost.

**Where P is worse than B1 (the trade-off to discuss):**

- **Degraded perception** (50% cameras, 10% OCR errors, 25% unreadable): P is +14 s slower,
  CI [+4, +25], p = 0.010.
  - Cause: P abstains on uncertain reads (missed-match rate 58% vs 19%), and the bounded
    look-ahead then holds back the corridor.
  - Removing the bound (`P-lookahead`) brings P to 100 s, but with more wasted priority.
- **RQ4 shows the same pattern.** P ≈ B1 at 100% coverage up to 10% OCR error, and at 50% coverage
  with perfect reads. Once cameras are sparse and reads are noisy, P is 5–22 s slower. At 25%
  coverage it is 8 s slower even with perfect OCR.
- **Bottom line:** P buys zero false grants by accepting lower recall.

**Ablation**, removing one component at a time:

- **Safety gateway:** the only component that changes outcomes in every scenario. Without it,
  violations come back (0.9–1.7 per run) and the ambulance gets about 2–4 s faster. That is the
  safety/speed trade-off.
- **Look-ahead bound:** matters only under degraded perception.
- **No measurable effect at this scale:**
  - Flush. It fired 122 times in 290 P runs but didn't change outcomes.
  - Plausibility, margin and priority arbitration. In these scenarios the text evidence alone
    already decides.
  - Report these as "not exercised by this grid", not as useless.

**Other honest observations:**

- P's "priority with no genuine emergency approaching" is not lower than B1's on genuine trips:
  25 s vs 22 s single, 35 s vs 16 s crossing. P holds the corridor until arrival is confirmed.
- P's real gain is zero priority for unauthorized vehicles: 0 s vs 41–58 s.
- The audit hash chain verified in every P run.

## Limitations: say these out loud in the report

1. **Simulated observations only.** The plate reads come from a synthetic OCR channel, not real
   cameras. The Table II numbers are **not** ANPR accuracy (paper V-C).
2. **The traffic model is simplified.** The network is a synthetic 4×4 grid:
   - one lane per approach;
   - no lane changes and no turning-lane storage;
   - no pedestrians.
3. **Emergency vehicles obey signals.** The ambulance never runs a red. It also can't push through
   a queue: it waits behind the cars ahead of it. Real ambulances do both. So the absolute travel
   times are pessimistic. The comparisons between controllers are what matter.
4. **Ten seeds per cell.** Small gains (a few seconds) aren't statistically distinguishable at
   this sample size. The CIs and p-values are shown so nothing is overclaimed.
5. **The controller sees what it's given.** Each controller sees only camera events and its own
   dead-reckoned position estimate, never the simulator's ground truth. But the camera model is
   still idealized: fixed positions, no occlusion by other vehicles, no latency.
6. **B1 is a faithful reconstruction, not the deployed system.** B1 reuses VeROCiTI's own code
   wherever possible: `TrafficAgent`, `ambulance.shortest_path`, `ambulance.should_trigger` and
   `plate_match`. The glue between them (the shared position tracker, the hold timeout) is new.
