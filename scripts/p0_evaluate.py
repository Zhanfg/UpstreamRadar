"""Offline paired holdout evaluation of the production Python scheduler."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import random
import statistics
import time

from upstreamradar.engine import RepositorySignal, SkopraedConfig, SkopraedScheduler
from upstreamradar.museum.optimization import Item, exact_knapsack

SCENARIOS = ("stationary", "shift", "bursty", "cold-start")
SEEDS = (101, 202, 303, 404, 505)
# Configuration-level ablations: other paths through the same evidence remain.
ABLATIONS = {
    "no_graph_weight": {"graph_weight": 0.0},
    "no_museum_weight": {"museum_weight": 0.0, "museum_disagreement_penalty": 0.0},
    "no_risk_penalty": {"tail_risk_penalty": 0.0},
    "no_exploration_bonus": {"exploration_bonus_weight": 0.0},
    "no_coverage_bonus": {"coverage_bonus_weight": 0.0},
    "beam_width_1": {"beam_width": 1},
}

def generate():
    cases = []
    for scenario in SCENARIOS:
        for seed in SEEDS:
            rng = random.Random(seed)
            n = 24
            records, labels, deps = [], {}, {}
            for i in range(n):
                name = f"repo-{i:02d}"
                p = rng.uniform(.05, .8)
                severity = rng.uniform(1, 10)
                h = 2 if scenario == "cold-start" and i % 3 == 0 else 16
                history = tuple(int(rng.random() < p) for _ in range(h))
                impacts = tuple(round(severity * rng.uniform(.5, 1), 6) * x for x in history)
                q = 1-p if scenario == "shift" and i % 3 == 0 else p
                if scenario == "bursty" and i % 5 == 0:
                    q = .95
                cost = rng.randint(1, 4)
                rec = RepositorySignal(
                    name=name, ecosystem=f"group-{i%4}", cost=cost,
                    freshness_hours=rng.randint(0, 72),
                    commit_velocity=sum(history), release_velocity=sum(history[-4:]),
                    issue_velocity=rng.randint(0, 12),
                    security_signal=severity if i % 4 == 0 else 0,
                    breakage_risk=severity/2, dependency_importance=float(i%5),
                    maintainer_activity=sum(history)/h, novelty=rng.uniform(0, 10),
                    recent_change_hits=sum(history), recent_change_misses=h-sum(history),
                    change_history=history, impact_history=impacts,
                    observation_count=h, content_signal=sum(impacts)/h,
                    source_reliability=rng.uniform(.65, 1), failure_streak=i%3,
                )
                records.append(asdict(rec))
                # Separate RNG stream; no future samples are present in the record.
                future = random.Random(seed * 100000 + i)
                event = int(future.random() < q)
                labels[name] = {"event": event, "impact": round(event*severity*future.uniform(.5,1), 6)}
                deps[name] = [f"repo-{j:02d}" for j in sorted({(i+1)%n, (i+7)%n, rng.randrange(n)}-{i})]
            cases.append({"scenario":scenario,"seed":seed,"budget":18,
                          "records":records,"dependencies":deps,"holdout":labels})
    return {"schema":1,"source":"synthetic; not a production trace","cases":cases}

def pack(records, budget):
    selected = []
    for r in records:
        if r.cost <= budget:
            selected.append(r.name)
            budget -= r.cost
    return tuple(selected)

def evaluate(case):
    records = tuple(RepositorySignal(**r) for r in case["records"])
    by_name = {r.name:r for r in records}
    budget, deps, labels = case["budget"], case["dependencies"], case["holdout"]
    config = SkopraedConfig()
    rows = []
    def emit(method, names, duration):
        names = tuple(names)
        cost = sum(by_name[n].cost for n in names)
        assert len(names) == len(set(names)) and cost <= budget
        events = sum(labels[n]["event"] for n in names)
        impact = sum(labels[n]["impact"] for n in names)
        rows.append({"scenario":case["scenario"],"seed":case["seed"],"method":method,
                     "selected":list(names),"cost":cost,"events":events,"impact":round(impact,6),
                     "recall":events/max(1,sum(x["event"] for x in labels.values())),
                     "impact_per_budget":impact/budget,"ecosystems":len({by_name[n].ecosystem for n in names}),
                     "elapsed_ms":round(duration*1000,4)})
    for method, overrides in {"full":{}, **ABLATIONS}.items():
        scheduler = SkopraedScheduler(replace(config, **overrides))
        start = time.perf_counter()
        result = scheduler.schedule(records,budget,dependencies=deps)
        emit(method, (r.name for r in result.selected), time.perf_counter()-start)
        if method == "full":
            full = result
    for method, key in {
        "oldest_first":lambda r:(-r.freshness_hours,r.name),
        "frequency_first":lambda r:(-r.recent_change_hits/max(1,r.observation_count),r.name),
        "frequency_per_cost":lambda r:(-r.recent_change_hits/max(1,r.observation_count)/r.cost,r.name),
        "random":lambda r:(random.Random(case["seed"]*100000+int(r.name[-2:])+12345).random(),r.name),
    }.items():
        start = time.perf_counter()
        chosen = pack(sorted(records,key=key),budget)
        emit(method,chosen,time.perf_counter()-start)
    # These are same-score reference selectors, not ground-truth optimal policies.
    emit("base_knapsack",full.audit.base_knapsack_selected,0)
    emit("celf",full.audit.celf_selected,0)
    oracle = exact_knapsack([Item(r.name,r.cost,labels[r.name]["impact"]) for r in records],budget)
    emit("holdout_oracle",oracle,0)
    for r in rows:
        if r["method"] in ("base_knapsack","celf","holdout_oracle"):
            r["elapsed_ms"] = None
    return rows

def write(path, value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+"\n")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--dataset",type=Path)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    dataset=json.loads(args.dataset.read_text()) if args.dataset else generate()
    write(args.output/"dataset.json",dataset)
    rows=[row for case in dataset["cases"] for row in evaluate(case)]
    write(args.output/"results.json",rows)
    summary={}
    for method in sorted({r["method"] for r in rows}):
        subset=[r for r in rows if r["method"]==method]
        summary[method]={k:statistics.mean(r[k] for r in subset) for k in ("cost","events","recall","impact","impact_per_budget","ecosystems")}
        times=[r["elapsed_ms"] for r in subset if r["elapsed_ms"] is not None]
        summary[method]["median_elapsed_ms"]=statistics.median(times) if times else None
        full={(r["scenario"],r["seed"]):r for r in rows if r["method"]=="full"}
        summary[method]["paired_impact_delta_vs_full"]=statistics.mean(r["impact"]-full[r["scenario"],r["seed"]]["impact"] for r in subset)
    write(args.output/"summary.json",summary)
    # Selection digest excludes wall clock; reruns can compare this exact file.
    write(args.output/"deterministic-results.json",[{k:v for k,v in r.items() if k!="elapsed_ms"} for r in rows])
    print(json.dumps(summary,indent=2))
if __name__=="__main__":
    main()

