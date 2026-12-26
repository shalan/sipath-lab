# SiPath Lab

Which implementation settings are worth a new run? SiPath Lab searches
local [SiPath](https://github.com/shalan/sipath) experiments, explains why
a previous setting might apply, and proposes starting points. SiPath
remeasures them under the target design's own constraints and signoff policy.

A real example illustrates why that matters. A 65% placement density won
on `gcd8`. On `uart_fifo`, the same setting lost 0.321 ns of setup slack
and added 80.08 µm² of cell area against a 55% baseline. Recording the
comparison stops Lab from proposing that transfer again for the same target
and goals. See the [SKY130 results and reproduction steps](docs/transfer.md).

## Try it offline

Python 3.10 or newer is enough to run the examples and tests. There are
no runtime dependencies, model calls, remote databases or PDK requirements
for the commands below. Start in the Lab checkout.

```sh
export PYTHONPATH="$PWD/src"
python -m unittest discover -s tests
python -m sipath_lab index examples/synthetic-study.json
python -m sipath_lab list
python -m sipath_lab recommend examples/target.json examples/search.json
python -m sipath_lab recommend examples/target.json examples/search.json --transfer
python -m sipath_lab recommend examples/target.json examples/search.json --transfer --emit warm-spec
```

The first query explains why the other design is excluded. Enabling transfer
returns `place.density = 0.65` with its source and ranking evidence.
`--emit warm-spec` adds one entry to `initial_trials` in a copy of your
search specification. `--emit proposals` produces a smaller packet for a
worker that owns the policy and the baseline. Neither includes old scores.

For the `sipath-lab` command, install with `python -m pip install .` in a
virtual environment. Use `sipath-lab --db /path/to/local.sqlite3 COMMAND`
to select a separate history. The default database is `lab.sqlite3`.

## What stays local

| Command | Purpose |
| --- | --- |
| `index`, `list`, `inspect` | Store trusted experiment exports, look up designs and examine evidence. |
| `recommend` | Match input identities, check policy and rank supported starting points. |
| `compare`, `transfers` | Compare equal budgets and retain target-specific transfer failures with `--record`. |
| `share`, `import-shared` | Exchange selected numeric or boolean suggestions after review. Shared points are advisory. |

Treat reports, local databases, design profiles and warm specifications as
private. The [data contract](docs/contracts.md) describes the allowed export
fields, scoring, transfer guardrails and trust assumptions.

## Integration and roadmap

[Phase F](https://github.com/shalan/sipath-lab/issues/1) provides the offline workflow.
The synthetic example works on its own. The physical example uses the SiPath
[experiment exporter](https://github.com/shalan/sipath/pull/615),
[initial trials](https://github.com/shalan/sipath/pull/616) and
[trusted proposal evaluator](https://github.com/shalan/sipath/pull/617).
Use a checkout containing the relevant changes throughout each experiment.

[Phase E](https://github.com/shalan/sipath-lab/issues/2) is planned separately.
It covers opt-in MCP access, isolated algorithm experiments, budgets and
human review before promotion. This release accepts data only.

## License

Apache-2.0. See [LICENSE](LICENSE).
