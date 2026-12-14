"""
E19: what does the attack-aware bound add over the standard analysis?

The same sampled attacks as E10 are judged by three analyses of worst-case brake latency:

  standard          CAN response-time analysis of the periodic traffic plus compute worst cases; attackers are not modelled.
                    This is what a designer would certify without a threat model.
  standard+flooder  the textbook extension: a flooding node is one more periodic higher-priority stream (with the number of
                    frames it can send), no backlog argument and no model of forged, delayed or dropped frames. It differs from
                    `standard` only for the two constant-rate flood families.
  attack-aware      sdv.analysis.bounds.latency_bound_ms with the attack (this work).

For each: violations (the simulated latency exceeds the bound, or the chain never brakes), FALSE SAFE (the analysis says the
instance cannot collide and the simulation collides) and proven safe (says safe, and it is). All three use the same runs.

    python experiments/e19_baseline_comparison.py --scenarios 6 --samples 120
"""
import argparse
import os
import random
import sys
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from sdv.analysis import bounds
from sdv.attacks.library import ALL_ATTACKS, make_attack
from sdv.plant.longitudinal import latest_safe_latency_ms
from sdv.runner import execute
from sdv.search.problem import AttackSearchProblem, random_tight_scenario
from sdv.system.brake_chain import ChainParams

ANALYSES = ("standard", "standard+flooder", "attack-aware")
PERIODIC_FLOODS = ("dos_flood", "priority_abuse")


def flooder_bound_ms(scenario, attack, chain, standard_ms):
    """Standard bound plus the extra response time each chain frame suffers from one periodic flooding stream."""
    if attack.name not in PERIODIC_FLOODS:
        return standard_ms
    stream = bounds.Stream(attack.can_id, 1e6 / attack.rate_hz, bounds._c_us(), 0.0,
                           bounds._flood_frames(attack, attack.duration_ms))
    hops = [bounds.SENSOR_ID, bounds.DETECT_ID, bounds.BRAKE_ID]
    extra = sum(bounds.response_time_us(i, (stream,)) - bounds.response_time_us(i) for i in hops)
    return standard_ms + extra / 1000.0


def evaluate(policy, scenarios, samples, seed):
    chain = replace(ChainParams.from_config(), radar=True, mitigation=policy)
    rng = np.random.default_rng(seed)
    table = {}
    for family in ALL_ATTACKS:
        row = {a: {"violations": 0, "false_safe": 0, "safe": 0} for a in ANALYSES}
        row.update(runs=0, collisions=0)
        for t in range(scenarios):
            for i in range(samples):
                scenario = random_tight_scenario(random.Random(t * 1000 + i))          # same draws as E10
                ponr = latest_safe_latency_ms(scenario)
                problem = AttackSearchProblem(family, scenario)
                attack = make_attack(family, **problem.decode(rng.random(problem.dim)))
                result, _ = execute(scenario, t * 1000 + i, chain, attacks=[attack])
                standard = bounds.latency_bound_ms(scenario, None, chain).total_ms
                values = {"standard": standard,
                          "standard+flooder": flooder_bound_ms(scenario, attack, chain, standard),
                          "attack-aware": bounds.latency_bound_ms(scenario, attack, chain).total_ms}
                observed = result.e2e_latency_ms
                collision = result.outcome.collision
                row["runs"] += 1
                row["collisions"] += collision
                for name, bound in values.items():
                    row[name]["violations"] += observed is None or observed > bound + 1e-6
                    row[name]["false_safe"] += bound <= ponr and collision
                    row[name]["safe"] += bound <= ponr and not collision
        table[family] = row
    return table


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", type=int, default=6)
    ap.add_argument("--samples", type=int, default=120)
    ap.add_argument("--seed", type=int, default=3)
    args = ap.parse_args()
    for policy in ("none", "radar_or"):
        table = evaluate(policy, args.scenarios, args.samples, args.seed)
        print(f"\n=== perception policy: {policy} ===   (violations / false safe / proven safe)")
        print(f"{'family':<22}{'runs':>6}{'collide':>9}" + "".join(f"{a:>24}" for a in ANALYSES))
        total = {a: {"violations": 0, "false_safe": 0, "safe": 0} for a in ANALYSES}
        runs = collisions = 0
        for family, row in table.items():
            runs += row["runs"]
            collisions += row["collisions"]
            cells = ""
            for a in ANALYSES:
                for k in total[a]:
                    total[a][k] += row[a][k]
                cell = f"{row[a]['violations']}/{row[a]['false_safe']}/{row[a]['safe'] / row['runs']:.1%}"
                cells += f"{cell:>24}"
            print(f"{family:<22}{row['runs']:>6}{row['collisions']:>9}{cells}")
        print(f"{'TOTAL':<22}{runs:>6}{collisions:>9}"
              + "".join(f"{str(total[a]['violations']) + '/' + str(total[a]['false_safe']) + '/' + format(total[a]['safe'] / runs, '.1%'):>24}"
                        for a in ANALYSES))
        for a in ANALYSES:
            missed = total[a]["false_safe"]
            print(f"  {a:<18} violated in {total[a]['violations']}/{runs} runs; declared {missed} of {collisions} colliding runs safe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
