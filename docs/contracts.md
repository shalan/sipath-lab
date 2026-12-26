# Contracts and assumptions

## Local evidence

The worker produces `sipath.experiments/v1` records for completed tuning
studies and `sipath.profile/v1` for target checkpoints. The
[synthetic study](../examples/synthetic-study.json) and
[target profile](../examples/target.json) show their fields. All inputs to
Lab are JSON. Duplicate keys and non-finite numbers are invalid.

Index **only** exports you generated in a trusted environment. A study ID
is the SHA-256 of the tuning report. A trial ID is the SHA-256 of its graph.
The SiPath exporter rechecks selected artifacts and evidence on the worker.
Lab checks schema, bounds, finite values, metric producers and gate status.
An ID cannot authenticate arbitrary JSON. A user who can edit your local
files can also change an experiment. Retain the original graphs, input
files and tool manifests on the worker. Lab stores opaque identity keys
for the technology, tools, constraints and inputs.

One SQLite transaction imports a batch. Reimporting identical evidence is
safe. Reusing an ID for conflicting evidence, or counting a trial graph in
two studies, aborts the batch. A feasible observation must have completed,
passed verification and recorded setup, hold, DRV, annotation, antenna,
density, DRC and LVS passes. A flow with a different scope may be excluded.
Failed and ineligible trials are negative evidence, except when execution
stopped at a budget limit. Those attempts still count toward the trial budget
and appear as `budget` in summaries. For old transfer reports, index the
original study to identify budget stops previously marked as failures. Pruned and unverified
trials give no positive support.

## Recommendations

An explanation uses `sipath.recommendations/v1`. Use a trusted unseeded
SiPath search spec in JSON. Every parameter set must match all target axes
including types for enumerated choices and any specified range step. The
ordered objective names, directions and constraint bounds must agree.
SiPath does the final validation of the design, tunable knobs and values.

1. Prefer exact inputs. Reject a changed input identity on a design with
   the same name. For different designs require `--transfer`, matching
   PDK, technology and tool fingerprints, known cell count and clock period,
   matching macro presence and at most a factor of two in clock period.
   A missing macro feature is treated as no observed macros. These are
   coarse features. They do not establish equivalent topology.
2. Use the weighted mean of absolute differences divided by the larger
   value for each feature. Two zeros contribute zero. Missing features
   contribute one. Default weights are 2 for cell count, flop fraction,
   clock period and utilization, 1 for synthesis area and 3 for macro count.
   Override entries with `--weights weights.json`, for example
   `{"synth_cells": 4, "macros": 0}`.
3. Within each study, rank eligible trials lexicographically by the target
   objectives. Divide the zero-based rank by the number of competitors,
   using one as the minimum denominator. Equal scores share rank. Each
   supporting observation contributes this fraction plus feature distance.
   A failed or ineligible observation contributes two. Lower mean cost
   wins within a priority class. Break ties by more support, then canonical
   parameter JSON. A failure on the exact target blocks that point.
4. Exact evidence takes priority over transfer. Explicitly imported hints
   come last. `--limit` defaults to one and cannot exceed `max_trials`.
   `--emit warm-spec` copies the trusted search file and adds
   `initial_trials` entries containing only parameters and provenance.
   `--emit proposals` returns `sipath.proposals/v1` for the independent
   worker. Reserve one extra trial for the baseline in its separate policy.

## Transfer reports

A staged point pruned and promoted later can have several proposal numbers
for one graph. For [SiPath #620](https://github.com/shalan/sipath/issues/620)
exports, `proposal_trials` lists those numbers. The first identifies the
original seed. The `trial` field still identifies the actual measurement,
including when reporting the first feasible result. Each attempt must be
accounted for exactly once and each graph contributes at most one observation.
Re-export older studies with missing proposal history before comparing them.

`compare COLD SEEDED --source SOURCE` requires distinct trusted studies, a
different source design, compatible technology, identical target inputs,
equal budgets and attempt counts, the same search fingerprint and goal
policy, and matching source IDs and values for the seeded prefix. Reused
trial graphs and incomplete target histories are excluded. The operator
must keep all target results out of training and control resource parity.
The files alone cannot prove a clean experimental split.

Signoff WNS, WHS and TNS (including corner values) rank to 1 ps, matching
SiPath's independent evaluator. Ties advance to the next objective. Bounds,
stored measurements and reported deltas keep full precision.

Metric deltas are seeded minus cold. Ties retain the baseline. Both arms
need a feasible result to declare a winner. `--record` saves the
`sipath.transfer/v1` report. A failed, ineligible or strictly worse seed
than the best cold result is suppressed for those inputs and that objective
policy. Other targets remain independent. `--evidence FILE` records a local
SHA-256 reference to a separate evaluation, such as a
[Phase D receipt](https://github.com/shalan/sipath/pull/608). It does not
interpret the receipt or confer a verification pass.

## Sharing suggestions

Select explicit studies. The synthetic example uses the following ID.

```sh
sipath-lab share aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa > share.json
sipath-lab --db other.db import-shared share.json
sipath-lab --db other.db recommend examples/target.json examples/search.json \
  --transfer --include-shared --emit proposals
```

`sipath.strategies/v1` retains only a study's best eligible point if every
knob passes the [allowlist](../src/sipath_lab/exchange.py). Only numeric
and boolean parameters, tool and technology fingerprints and a digest of
the objective policy leave this boundary. There are no study or trial IDs,
design names, free-form strings, metric values, logs or verdicts in a
shared suggestion. A combiner stores imported suggestions in their own
table. Both flags above are required for a recommendation to use them.

Review every export before sharing. A fingerprint can correlate two
exports and a parameter value may itself be sensitive. The filter is a
field allowlist, with no guarantee of anonymity. No command uploads data.
