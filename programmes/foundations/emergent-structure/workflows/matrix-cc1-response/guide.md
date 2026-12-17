# CC1 response to a controlled change

The [manufactured symmetry pair](a-guide.md) tests whether the sign of a
momentum affects the signed transverse response at fixed positions. The
[paired preparations](bc-guide.md) test whether a forecast improves and
whether a choice of impulse supplies a requested response. The two experiments
share the numerical clock. Each uses a separate committed assignment.

Start with the smoke definition for the selected experiment. Keep its
results separate from the scientific allocation. Retain the verified public
path receipts and private arrays for a complete off-line reconstruction.

## Commissioning and matched preparations

Use the locked [matrix workflow environment](../matrix-orientation-response/guide.md).
Keep outputs under new private directories outside the checkout. Record the
source revision and one worker's numerical thread limits.

```sh
uv run --no-sync python scripts/qualify_protected_cc1.py "$A_CHECK" a "$FIRST_A"
uv run --no-sync python scripts/qualify_protected_cc1.py "$BC_CHECK" bc "$FIRST_BC"
uv run --no-sync python scripts/qualify_cc1.py "$PAIRS" --workers 3
```

The two grant checks need disjoint, previously unused root ranges. They
generate disposable role keys within one process and produce exposed
commissioning data. Keep the issued plan, public keys, signed permits,
contact claims, original arrays, receipts and assessment together.
The ordinary path workflows keep their development classification.

For a separate protected repetition, the custody service must supply
`api.cc1_protected.Provider` with its complete prior exposure ranges, a
clean pinned revision, independent role keys, a custody signer and a
grant lookup. Bind the approved experiment ID to `cc1-` followed by
the candidate digest. The application replays the frozen proposal and
authorization through `CompleteApprovalService`. Issue, execute and
reveal require distinct scoped permits. Reveal also requires the evaluator.
A signed contact consumes the assigned operation. Preserve a partial
attempt on failure. The evaluator uses `independent_readout` to check all
parents and reconstruct the paired A or grouped B/C intervals. A missing
approval, reused root or changed parent stops execution.

The separate developmental C2 command has fixed disclosed roots. Four
pairs fit the response coefficient and 16 test pairs compare the six
rules at equal positions with opposite momentum. Every member receives
the same available menu and work bound. Each rule chooses before the
reference arms are measured. Compare service across both grids and both
panels, including declines and infeasible cases. Repeating this command
can check deterministic equality, and adds no independent pairs.
