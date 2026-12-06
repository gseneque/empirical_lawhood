# Reproduce the recursive materials search

Read the [scientific protocol](protocol.md) for the strict 5 K gate, study arm allocation, measured work and treatment of missing conditions.

From the software checkout, select the locked CPU environment and the authorized storage profile containing the materials portfolios. The read-only command checks each retained source and each native supplier-to-parent binding. Its default selects the December history. The retained portfolio and fresh run use the artifact namespace declared by that profile. For an offline check of the 39 held phase decisions and 242 assignments, use the portable reviewer selection. [Reviewer instructions](../../../../../paper/reviewer/README.md)

```sh
export EL_SC44_OPERATOR_PROFILE=/absolute/path/to/operator-profile.json
bash programmes/materials/superconductivity/workflows/recursive-search/reproduce.sh verify
```

For a replay set `EL_SC44_RUN` to a fresh run ID, `EL_SC44_HISTORICAL_SOURCE` to the authorized Git repository with the frozen materials benchmark revision `06762e113b0b06e75f99ae11b4da1eb55be9521e`, and `EL_SC44_HISTORICAL_PYTHON` to its locked Python 3.11 executable. Run the same launcher with `replay`. The revision supplies the historical materials evaluator and configuration. The current EL checkout owns all new native waves. The historical evaluator and its runtime require access from the investigation holder. The script authenticates the archived EPW/QE source locks, preparation tables and prior portfolio. It reacquires the declared NIMS, BEE-NET and Cerqueira inputs and retains each charged or failed acquisition. Allow four CPU workers, network for the public data, and sufficient disk for expanded Cerqueira batches, the source joins and fresh native receipts. A missing evaluator, wheel or original portfolio blocks its dependent replay. [Historical analysis and phase limits](phase_repair/protocol.md)


SPDX-License-Identifier: CC-BY-4.0
