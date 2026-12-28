# SKOPRÆD: P0 research evaluation

Status: research candidate, not a production performance certification.

## Scope and provenance

The public Python collector imports the scheduler in
`upstreamradar/engine.py`. This study calls that exact implementation, not a
surrogate. The public baseline is commit
`fc3744cbf0ff3a6d10a1dd53ffb54f5d44da47b4` (2026-12-13).
The contract generation is v1; historical Python docstrings still refer to
legacy generations. The Rust, Go, C++ and TypeScript implementations are not
assumed numerically identical outside the conformance tests.

Project-specific engineering contributions include the RepositorySignal model,
ecosystem-local robust normalization and pooled Bayesian estimates, evidence
fusion with disagreement discounting, and budgeted portfolio selection with
diversity, risk and coverage terms. These are an integration and application
of established algorithms, not claims of inventing them. The repo is MIT
licensed and is not marked as a GitHub fork. This P0 harness, documentation and
packaging fix were developed with AI assistance; prior human/AI authorship
proportions cannot be inferred from commit history alone.

## Architecture

Provider telemetry -> RepositorySignal -> normalization / posterior /
history features -> graph and museum evidence -> risk-adjusted candidate utility
-> constrained beam search -> selected portfolio and separate reference audits.

The collector and its scheduling call are in upstreamradar/collector.py;
engine.py implements scoring and the selector; museum/ contains the established
algorithm implementations. The beam rank uses a fractional-knapsack-inspired
heuristic. It omits some positive marginal terms and is not a proved admissible
upper bound; the selector is approximate. Exact knapsack audits the additive
base utility only, not the non-additive production objective.

## Protocol

Run from the repository root with Python 3.10+:
```sh
python -m unittest discover -s tests -v
python -m scripts.p0_evaluate --output evidence
python -m scripts.p0_evaluate --dataset evidence/dataset.json --output replay
cmp evidence/deterministic-results.json replay/deterministic-results.json
```

The generator uses 20 cases (four scenarios, five seeds each), 24 synthetic
repositories per case, four ecosystems, positive integer costs 1–4 and budget
18. Histories contain 16 observations or two for cold-start candidates.
Stationary, regime-shift, burst and cold-start conditions are deliberately
constructed; holdout outcomes are sampled from a separate seeded RNG and
are not part of scheduler inputs. Outcomes are one-step binary events and
event severity. The dataset contains no credentials or real repository data.
Cases reuse seeds across scenarios, so they are not 20 independent samples.

All policies see identical records and costs. No minimum/maximum ecosystem
quotas are requested in this experiment; existing tests exercise constraints.
Metrics are held-out events, event recall (zero if no events), total observed
impact, impact per allocated budget, spent cost and ecosystem count. The
paired mean impact difference is variant minus full. Timings are descriptive,
on the same runner; reference audit and oracle timings are not isolated and
are reported as null. The oracle uses future labels and is an unattainable
additive-impact upper reference, not a deployable baseline.

Traditional baselines: oldest-first (age-priority polling), historical event
frequency, frequency per cost, and deterministic random order. Each greedily
packs affordable items, skipping items that exceed the remaining budget.
The existing base-utility knapsack and CELF-style selector are additional
same-score references, not independent scoring models.

Ablations: zero graph coefficient; zero museum consensus coefficient and
disagreement discount; zero risk discount; zero exploration bonus; zero
coverage bonus; beam width one. These are **configuration-level sensitivity
experiments**, not complete removal of every downstream dependency. E.g.
graph votes still enter museum consensus, and risk and museum evidence remain
in ordering and hard-coded marginal terms. No speedup claim follows from
zeroing a weight because its computation still executes.

The generated dataset, raw selections and metrics, summary, test log, wheel
and checksums are uploaded by the P0 research evidence workflow. Until a
successful run is available, results must not be described as verified.

## Complexity (Python implementation)

Let n be candidate count, V and E graph vertices and edges (including external
dependency names), h maximum history length, d maximum distinct dependencies
per candidate, p MinHash permutations (64), w beam width, and B integer budget.
Let k = min(n,B) since each cost is at least one. Treat scalar feature count,
graph iteration counts and numerical precision parameters as fixed.

| Stage | Time (conservative upper bound) | Auxiliary space |
|---|---|---|
| Robust normalization and pooled priors | O(n log n) | O(n) |
| Per-record change and distribution evidence | O(n(h² + h log h)) | O(h + n) excluding input |
| Graph consensus | O(V(V+E) + (V+E) log(V+E)) | O(V+E) |
| Dependency novelty (peer signatures recomputed per candidate) | O(n²(d log(d+1)+pd+p)) | O(n p + n d) |
| Pairwise portfolio similarity | O(n²(d+1)) | O(n²+nd) |
| Beam expansion and ranking | O(nw[n(k+1)+kd+n log(n+1)+k log(k+1)+log(w+1)]) | O(n²+wk+nd) |
| Additive knapsack audit | O(nB(k+1)+B k log(k+1)) | O(B(k+1)) |
| CELF-style scan and Pareto audit | O(n²[k²(d+1)+n]) loose bound | O(n(d+1)+k(d+1)) |

The graph bound includes exact Brandes betweenness, SCC, heap-based k-core,
PageRank, HITS and Katz. The per-history bound includes pairwise MMD, while
BOCPD caps its run length at 64. The beam scans n candidates, keeps at most
w states, recomputes coverage over n targets and up to k selections, and
sorts a fractional ranking over remaining candidates per state. Knapsack
stores tuples, so copying selected names adds a k factor to the textbook
O(nB) DP. The CELF implementation scans its remaining dictionary instead of
using a priority queue; the bound allows up to O(nk+n) lazy updates and
repeated tag-union construction. These bounds ignore string hashing length,
interpreter constants and external API latency. They are not measured scaling
laws. Recursion depth in Tarjan, quadratic memory and large budgets can limit
practical inputs. No guaranteed approximation ratio is claimed.

## Attribution

Established methods used here include PageRank (Page et al., 1999), HITS
(Kleinberg, 1999), Katz centrality (Katz, 1953), Brandes betweenness (Brandes,
2001), Tarjan SCC (Tarjan, 1972), MinHash (Broder, 1997), BOCPD (Adams and
MacKay, 2007), ADWIN (Bifet and Gavaldà, 2007), MMD (Gretton et al., 2012),
KL-UCB (Garivier and Cappé, 2011), CVaR (Rockafellar and Uryasev, 2000),
CELF (Leskovec et al., 2007), and classical robust statistics and knapsack.
These are method attributions, not assertions of copied source. See
docs/ALGORITHM_MUSEUM.md and LICENSE for repository context. A comprehensive
third-party source provenance and dependency-license audit remains open;
the evidence package contains only the repository's Python package and the
synthetic research data, not bundled external runtimes.

## Known limitations

- Synthetic one-step labels cannot establish live detection accuracy, latency
  improvements, real API-call savings or statistical superiority.
- The historical telemetry is not yet a leakage-audited labeled holdout set.
- Runtime scaling beyond these small cases needs a separate experiment;
  existing benchmark script measures repeatability/timing, not causal gains.
- Existing GitLab bridge scheduled runs have intermittent failures; this
  offline study does not validate live GitLab collection.
- Cross-runtime parity requires the separate conformance workflow. This
  study tests the Python collector's algorithm only.
- The base-knapsack comparison does not certify optimality of the full objective.
- No device-side validation applies to this Python research harness.

