# Evidence by investigation

The [source manifest](source-manifest.json) identifies the original records, byte lengths and SHA-256 digests. The table links each investigation to its inputs and checks. Read each result against its assigned worlds, roots, cells, phases, campaigns or discharges.

| Investigation | Inspect or rerun | What the check establishes |
| --- | --- | --- |
| Quake E15, lineage L05 | [Replay program](quake-e15/replay.py) · [Producer binding](quake-e15/release-binding.json) · [Decision record](../tables/successor-test-record.json) | The frozen implementation and event chunks recover the choices from C’s entry. The altered receipt changes C34’s experimental purpose, the first motor divergence is C40, and omitting the C34 result changes the choice at C225. The actual repeat at C226 fails. |
| Quake E16–E17 | [E16 allocation](quake-e16/registry.sqlite3) · [P008 parent history](quake-e16/P008-parent.json) · [E17 world census](quake-e17/audit.json) · [Assigned comparisons](verify.py) | Allocation and parent reports give 0/5 and 1/6 with one lineage unassigned at suspension. The E17 within-pair reads and quartet contrasts reproduce from the per-world data. |
| Quake E18–E19 | [E18 outcomes](quake-e18/audit.json) · [E19 switches](quake-e19/switches.tsv.gz) · [Decisions](quake-e19/decisions.tsv.gz) · [Receipts](quake-e19/receive-cells.tsv.gz) · [E19 reproduction](quake-e19/reproduce.py) | Switches, receptions and consultations have separate clocks. The original first-reply and expiry fitting code can run on derived inputs with the original founder grouping. |
| Matrix, circuit and root-level comparisons | [R23–R27 adjudication](foundations/r23-r27-scientific-results.txt) · [Classical successor assessment](foundations/classical-successor-assessment.txt) · [November root-level synthesis](foundations/november-synthesis.json) · [SCI01 matched accounting](../../../programmes/foundations/emergent-structure/records/matrix-sci01-matched-accounting-v1.md) · [FTR-01 evaluation](foundations/thermal-rc-response.json) · [Numerical diagnostics](foundations/numerical-tables.md) | Cohorts, exposed comparisons, held confirmations, supply and downstream acceptance have separate denominators. The circuit evaluation contains the per-root forecasts. The November JSON is the verbatim synthesised payload from the sealed reanalysis. Its source entry also records the parent file’s identity. The wider foundations series has further native records under its original storage profiles. |
| GeRhHf phase repair | [Deposited sites](materials/agm001258976/geo_opt.cif) · [Solver input](materials/agm001258976/scf_fine.in) · [Transition calculation](materials/agm001258976/Eliashberg.dat) · [Phase and policy check](materials/verify.py) | The species-preserving basis change, masked qualification, 39 phases, 18 groups and paid decisions can be inspected without rerunning an electronic-structure job. The other policies also had access to the phase procedure. |
| Bercx transition screening | [242 assigned workchains](materials/bercx/temperature-endpoints.csv) · [Original eigenvalue arrays](materials/bercx/objects) · [Frozen policy code](materials/bercx/transition_service.py) · [Per-workchain decisions](materials/bercx/decisions.csv) · [Assigned populations and costs](../tables/screening.csv) · [Source selection](../tables/select_evidence.py) | Threshold labels and counts concern 242 assigned original arrays, two without references. All 240 available arrays are included, each named by its source digest. The complete original archive is available from Materials Cloud. The tin input trace includes both COD revisions and the structure crosswalk. [Tin input history](materials/tin/COD-9012005-history.csv) [Bercx archive v4](https://archive.materialscloud.org/records/0kqen-w8h90) |
| Arctic Rubisco rates | [Parameter crosswalk](brine/cold-parameter-crosswalk.csv) · [Source workbook](brine/davidi-ev1.xlsx) · [Workbook and numerical checks](brine/verify.py) · [Sensitivities](brine/rate-sensitivity.csv) | A single calculation reproduces the original 14 pairs, independently reads the sequence and the target and donor assay rows, and computes the separate one-factor sensitivity. No cold laboratory assay was run. |
| Paired physical assays | [Per-case provenance](brine/assay-comparisons.json) · [Oxygen counterexample](brine/oxygen-counterexample.json) · [Source patch](brine/rbcmodel-source.patch) | Published physical assays, stipulated kinetic mechanisms and a curator-facing patch have separate evidential roles. The patch is supplied for a maintainer’s decision. |
| Historical battery and field register | [Cell table](battery/cells.csv) · [Frozen predictions](battery/records/evaluation-predictions.json) · [Rescoring](battery/verify.py) · [Field results](field-register/impact-results.json) · [Portfolio arithmetic](field-register/portfolio-value.json) | The 44 held cells retain their eight policy identities and the frozen baseline. The field register distinguishes retrospective reanalysis, proposed uses, measured computing costs and conditional value. |

## Historical comparison sources

The following original reports belong to `icf-yolo` at commit `70ad6708799f0e8070526ef15c1da4870e080238`. Researchers with access to that source can verify the report bytes against these SHA-256 digests. The EL rerun register identifies the available public comparisons. [RC3 rerun register](../../../docs/release/rc3-reruns.md)

| Original comparison | Report under `docs/results/` | SHA-256 |
| --- | --- | --- |
| Earlier Gym–TORAX prospective controller | `gym-torax-phase-local-robust-response-and-controller-successor-v6-closeout-v1.md` | `f117ae42bbc9b8652968a985fda933b4e028317e122caed8e7928c4dc2ac836a` |
| August held-family materials search | `sdcb-sc-e1-held-family-first-discovery-evaluation-v14-2026-08-14.md` | `7e6ab5f930a3852c28a7ab59d830988ab30fc38694a3e65f04ed271f0f033d9a` |
| Corrected Virtual Cell Challenge evaluation | `virtual-cell-challenge-2025-corrective-evaluation-and-response-law-audit-v1.md` | `e1ca3b8b765487e56d9e70e02ba7fb73e0423d54273deebc3b76efe4755c4c62` |
| Virtual Cell Challenge shadow comparison | `virtual-cell-challenge-2025-feasible-response-controller-shadow-v1.md` | `ae3fd57b6eef3e13905c0cdb290a07c9414ddb62b16f8425c2aec9b8bb5b3830` |

## Offline reproduction

Run from the reviewer directory (`paper/reviewer/`). In the project environment prefix the commands with `uv run --no-sync`. The short checks take the included files as their inputs. The materials check and E19 use NumPy. E19 runs the training and randomisation calculations, which take longer. The program stages the two original protocol filenames in a temporary directory for the original expiry code.

```sh
python evidence/verify.py
python evidence/quake-e15/replay.py
python evidence/materials/verify.py
python evidence/brine/verify.py
python evidence/battery/verify.py
OPENBLAS_NUM_THREADS=1 python evidence/quake-e19/reproduce.py reply
OPENBLAS_NUM_THREADS=1 python evidence/quake-e19/reproduce.py expiry
```

The brine program accepts an optional output CSV path. The battery program can also compare the sealed reveal with the original experimental MAT file when supplied with that file. E19’s native reconstruction of ordinary receipts requires the original production archive. The included inputs permit refitting the published predictors offline. A replay changes a decision under fixed inputs. Only the actual subsequent trajectory has measured world outcomes.

## Attribution and access

The brine sources are Harrison et al., Davidi et al., de Pins et al., Tsai et al. and the rbcmodel contributors. The phase calculation belongs to Cerqueira et al. and the separate screening archive to Bercx et al. The historical cell measurements belong to Severson, Attia and colleagues. Each workbook, archive and software component retains its original terms. EL-authored documentation use CC BY 4.0 and EL software uses MPL-2.0. The packet includes selected archival event data and frozen Python modules. Repeating native Quake worlds needs the original game resources and creating a physical observation requires the named instrument and preparation. [Source attributions](../NOTICES.md) · [Licensing policy](../../../docs/reference/licensing.md) · [Evidence availability](../README.md#evidence-availability)
