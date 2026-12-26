# A held-out SKY130 transfer

The question was whether the best placement density from one small public
design would improve a second design on its first trial. A grid at 55%,
65% and 75% on `gcd8` gave worst-corner signoff setup slacks of +3.854,
+4.323 and +4.288 ns. All three passed. Only those source trials went
into the recommendation database.

The target was SiPath's `uart_fifo` embedded macro. It has 631 synthesized
cells and a 20 ns clock period, versus 177 cells and 10 ns for `gcd8`.
Each target arm received one full trial. The objective was to maximize
worst-corner setup slack, then minimize extracted cell area, subject to
nonnegative hold slack and the normal verification gates.

| Measured on uart_fifo | Cold | Seeded | Seeded minus cold |
| --- | ---: | ---: | ---: |
| Placement density | 55% | 65% | +10 percentage points |
| Setup slack (ns) | +13.061643 | +12.740529 | −0.321114 |
| Hold slack (ns) | +0.101415 | +0.104216 | +0.002801 |
| Cell area (µm²) | 6497.4816 | 6577.5584 | +80.0768 |
| First feasible trial | 1 | 1 | 0 |
| Failed trials | 0 | 0 | 0 |

**The cold baseline won.** Both trials passed the embedded macro flow.
Density is informational for this flow. Harness checks do not apply.
The target remained held out from training. The first comparison extracted
only synthesis and floorplan features from the cold graph. A second,
independent worker test stopped at floorplan to produce the profile,
trained on the first two source points, then ran both target points afresh.
It reproduced the measurements and chose baseline ID 0.

These are two small designs, a single parameter and one trial per arm.
The result demonstrates a failed transfer and a way to detect it.
It cannot establish a general tuning advantage or predict the best target
density. A future study should split by design family, repeat with multiple
seeds and compare equal CPU as well as equal trial budgets.

## Reproduce the comparison

Use the public SiPath examples, a configured SKY130 environment and a SiPath
checkout with [export](https://github.com/shalan/sipath/pull/615) and
[initial trials](https://github.com/shalan/sipath/pull/616).
The original trial campaigns used SiPath base `3e8fcea` with `a6c8b2c` and
exporter `25a1148`. The independent test used both changes and the evaluator
from `16c91d5`. The tool image was
`ghcr.io/shalan/sipath-tools@sha256:adf95721a20bbd0f2088ffc8c440780bf373f03687522f2f1e616398435b51bc`
on linux/arm64. Results can vary with tool, PDK and platform versions.

Install the Lab command in the active environment. Start at the root
of SiPath with Lab checked out alongside it. Use a fresh private work
directory and keep the same checkout, PDK, config and tool versions
throughout. Each run below invokes real EDA tools.

```sh
E=../sipath-lab/examples
R=runs/lab-transfer
mkdir -p "$R"
python -m sipath tune gcd8 "$E/gcd8-search.json" "$R/source"
python -m sipath.experiments "$R/source" > "$R/train.json"
sipath-lab --db "$R/history.db" index "$R/train.json"

python -m sipath tune uart_fifo "$E/uart-search.json" "$R/cold"
python -m sipath.experiments "$R/cold" > "$R/cold.json"
python -m sipath.experiments --profile "$R/cold/trial-0001" > "$R/target.json"

sipath-lab --db "$R/history.db" recommend "$R/target.json" "$E/uart-search.json" \
  --transfer --emit warm-spec > "$R/warm.json"
python -m sipath tune uart_fifo "$R/warm.json" "$R/seeded"
python -m sipath.experiments "$R/seeded" > "$R/seeded.json"
sipath-lab --db "$R/history.db" compare "$R/cold.json" "$R/seeded.json" \
  --source "$R/train.json" --record
sipath-lab --db "$R/history.db" transfers
sipath-lab --db "$R/history.db" recommend "$R/target.json" "$E/uart-search.json" --transfer
```

The final suggestion excludes a recorded regression on this target.
An untried setting still needs a new evaluation. Do not infer a win from
its position in the list.

## Independent evaluation

This separate example uses the [proposal worker](https://github.com/shalan/sipath/pull/617)
and a new local database. Run from SiPath with all three changes present.
Use the same `E` and `R` variables as above. The independent experiment
contains a preliminary two-step characterization and two full target runs.
The operator sets the comparison policy and supplies the baseline.

```sh
python - "$R/profile" <<'PY'
import sys
from sipath import designfile
design, steps = designfile.load("sipath/examples/uart_fifo.yaml")
flow = designfile.run(design, sys.argv[1], flow_steps=steps[:2])
flow.close()
PY
python -m sipath.experiments --profile "$R/profile" > "$R/worker-target.json"
python -m sipath tune gcd8 "$E/compare-policy.json" "$R/worker-source"
python -m sipath.experiments "$R/worker-source" > "$R/worker-train.json"
sipath-lab --db "$R/worker.db" index "$R/worker-train.json"
sipath-lab --db "$R/worker.db" recommend "$R/worker-target.json" "$E/compare-policy.json" \
  --transfer --emit proposals > "$R/suggestions.json"
python -m sipath.proposals sipath/examples/uart_fifo.yaml "$E/compare-policy.json" \
  "$E/baseline.json" "$R/suggestions.json" "$R/worker"
```

Review `evaluation.json` and both worker graphs before making a decision.
The candidate can equal the baseline on a different setup. The worker
rejects duplicates so they cannot consume another comparison slot.
