# Execute the foundations-to-Rubisco molecular chain

SPDX-License-Identifier: CC-BY-4.0

This guide gives instructions for molecular acquisition and assessment after the exact circuit experiment.
It preserves the original material, physical clock and complete assigned population.
First select the original records for the next consequential question.

## Prerequisites

Use the RC3 source and its locked environment.
Run commands with `uv run --no-sync`.
Keep actual molecular inputs and results in the selected external operator workspace.
The source release contains no invented replacement for an unavailable native operand.

Use four material views: WT/Met1, I95M/Met1, WT/Val1 and I95M/Val1.
Retain cognate sequence, mature numbering, eight-subunit substitution, activation, Mg, proton and water identities.
Observed-core constructions retain their actual assembly and chemical limits.
The 20 November short release paths supply neither equilibrium prevalence nor productive rates.

Complete the circuit response readout first.
Then select the first molecular reference purchase from the unresolved electronic surfaces.
An adverse circuit result does not prevent that reference acquisition.
Keep the historical USD 100 Val1 gas allocation on hold until new evidence changes its disposition.

## Public commands

The command below shows all available operations.

```sh
uv run --no-sync empirical-lawhood study rubisco.foundations --help
```

`prepare-force` and `prepare-phase` derive selections without native contact.
`author-native` freezes a complete native acquisition through the existing owner.
`run-native` uses the existing recursive scheduler.
`read-native` reads its original retained outputs.
`prepare-extraction` freezes actual atom directions and assigned surface metadata.
`extract-surface` derives signed forces and energies from authenticated original arrays.
`read-collection` reads original equilibrium or first-passage collections.
`compose-stage` joins original observation records without transcribing their numerical values.
`analyze` uses the registered `rubisco-foundations-experiment-v1` protocol.
`read` and `recover` use the shared investigation service.

## 1. Select and execute the independent surface reference

Reuse the actual returned nuclei from the disputed Met1-I95M inner state.
Include its matched WT state and matched outer-water comparisons.
Retain an early failed or disagreeing solve in the assignment census.
Freeze energy and force tolerances before the reference return.

Write a file selection with these six keys.
Each value names a canonical record produced by the corresponding domain owner.
Relative paths resolve beside the selection file.

```json
{
  "representation": "representation.json",
  "path": "catalytic-path.json",
  "cell": "periodic-cell.json",
  "electronic": "reference-electronic-settings.json",
  "molecular": "periodic-mm-settings.json",
  "engine": "selected-numerical-engine.json"
}
```

The record types are `MolecularRepresentation`, `CatalyticPathSelection`, `AmberPeriodicCell`, `PeriodicForceSettings`, `PeriodicMMSettings` and the selected numerical-engine record.
An explicit `ConstrainedPeriodicForceSettings` record is also accepted.
The native owner validates the supported Hamiltonian, basis, charge, spin, embedding and numerical environment.
Use independent converged starts and a selected basis/grid refinement.
Different iteration ceilings alone do not establish physical surface accuracy.

```sh
uv run --no-sync empirical-lawhood study rubisco.foundations prepare-force \
  --inputs /selected/reference-inputs.json --output /selected/reference-selection.json
```

Write the acquisition job below.
Topology and coordinates are the original Amber source bytes.

```json
{
  "operation": "force",
  "representation": "representation.json",
  "selection": "reference-selection.json",
  "topology": "source.prmtop",
  "coordinates": "source.inpcrd"
}
```

For an independently prepared density, select `force-restart`.
Add `density_seed` and `density_bytes` paths from the existing authenticated checkpoint-density owner.
Do not relabel the same start as independent.

```sh
uv run --no-sync empirical-lawhood study rubisco.foundations author-native \
  --operator-profile /selected/operator-storage.json --job /selected/reference-job.json \
  --directory /selected/artifacts/reference --work-directory /selected/scratch/reference
uv run --no-sync empirical-lawhood study rubisco.foundations run-native \
  --operator-profile /selected/operator-storage.json --directory /selected/artifacts/reference --workers 1
uv run --no-sync empirical-lawhood study rubisco.foundations read-native \
  --operator-profile /selected/operator-storage.json --directory /selected/artifacts/reference
```

Use `prepare-extraction` and `extract-surface` before the surface assessment.
The extractor invokes `read_periodic_force_probe`, preserving original raw-return and gradient-audit references.
It derives `SurfaceObservation` from actual nuclei, environment, proton mapping, settings and signed original-array force projections.
The projection input selects the original files `representation` and `assessor_source`, together with `observation_id`, `independent_parent_id`, `geometry_id`, `role` and `initialization_id`. Each entry of `kcx_components` and `his302_components` contains the native atom ID and three signed Decimal strings. Freeze these directions before the reference returns. Set `derivative_audit` to the independent audit identity file and `gradient_check_error_hartree_per_bohr` to its measured error, or supply null for both when the audit is unavailable. Pass this JSON to `prepare-extraction --inputs FILE --output DIRECTORY`. After the original return, pass the resulting `DIRECTORY/inputs.json` to `extract-surface` with the operator profile, authored directory and a selected output directory.
Keep unsuccessful starts with `converged=false` and missing values.

The assessor matches nuclei and environment across candidate/reference arms.
It compares relative energies only within one material, composition, charge and spin.
It compares KCX and His302 force projections and independent-start spread within identical settings.
Relative-energy comparisons align reference settings across geometries and retain one candidate surface and embedding.
A fixed-nuclei surface result supplies no population or kinetic measurement.

## 2. Acquire consequential population support

Use `prepare-phase` for an existing qualified probe prototype and complete source phase arrays.
The input file has these keys:

```json
{
  "operation": "equilibrium",
  "prototype": "qualified-probe-selection.json",
  "representation": "representation.json",
  "settings": "equilibrium-settings.json",
  "phase_source": "original-phase-identity.json",
  "coordinates_npy": "coordinates-angstrom.npy",
  "velocities_npy": "velocities-nm-per-ps.npy"
}
```

Arrays must contain complete float64 values in original atom order.
The source identity is a canonical `ObjectIdentity` record.
The owner retains natural masses and the actual initial distribution.
No velocity or equilibrium ensemble is invented.

```sh
uv run --no-sync empirical-lawhood study rubisco.foundations prepare-phase \
  --inputs /selected/equilibrium-inputs.json --output /selected/equilibrium-phase
```

For `author-native`, use operation `equilibrium`.
Supply the returned selection and phase bytes, original representation, prototype, topology and coordinates.
Run and read through the commands in section 1.
Use `read-collection` with `kind=equilibrium` for original supported-overlap/reweighting analysis.
Umbrella-biased phase inputs include the original `window` and `convention` record paths.
They are not a physical-rate trajectory.

Record every selected mode with `PopulationMode`.
Supply occupancy, separate carbon/oxygen arrival coefficients, and commitment bounds.
Unknown prevalence must retain `[0,1]` support.
Include failed entry and inactive residence.
Keep each original parent with its descendants.

The calculation returns productive-efficiency bounds and arrival weights proportional to occupancy times arrival coefficient.
Separate parents remain separate conditional populations.
No automatic equal-weight pooling substitutes for a population or reweighting design.

## 3. Audit productive fate and the physical clock

Use operation `trajectory` and `ReferenceDynamicsSettings` in the phase-input file.
Author and execute the returned reference selection through the same native route.
For stochastic physical dynamics, retain the selected equilibrium/Langevin owner and its bath controls.
The [physical first-passage guide](physical-first-passages.md) supplies event and censoring definitions.
The [physical-rate guide](physical-rate-assessment.md) supplies step, bath, concentration and rate-admission requirements.
Use `read-collection` with `kind=first-passages` and the complete original path selection.

Before reference access, freeze each prediction and its four horizon-fate probabilities.
The categories are productive carbon, productive oxygen, unproductive return and survival to the selected horizon.
Also freeze the complete-cycle time prediction, receiver tolerances and audit-selection law.
Record actual source availability, issue time and later outcome availability on one declared clock.

Use `FateAuditRow` for every assigned continuation.
Retain failed delivery, ambiguous chemistry, censoring and unselected audits.
Every descendant of one parent shares its audit-selection indicator and probability.
Select complete auditing or independent Bernoulli inclusion of original parents.
The latter returns a conservative conditional design-based Hoeffding interval for the parent-weighted Brier loss.
It does not create coverage for a new molecular population.

Full-cycle time includes required preparation, entry, processing, release and readiness intervals.
Provide a finite residual-time bound only when a source supports it.
Otherwise the upper time bound remains open.
A finite survival horizon does not bound the unobserved mean waiting time.
Partial time auditing leaves the time-bearing qualification unresolved.

## 4. Assess original observations through the public lifecycle

Use canonical `MolecularStageConfig` records from `rubisco_foundations.records`.
The registered configuration consumer is `rubisco-foundations-evidence`.
Its generated schema specifies every field.
The release contains disclosed examples for structure and conformance.
Their values and source identities are not molecular evidence.

```sh
uv run --no-sync empirical-lawhood study rubisco.foundations example \
  --stage surface --output /selected/disclosed-surface.json
uv run --no-sync empirical-lawhood study rubisco.foundations analyze \
  --evidence /selected/actual-surface-evidence.json --workspace /selected/surface-assessment
```

Select `surface`, `population`, `fate` or `forecast` in the supplied evidence.
Bind each observation to its original independent parent and exact original source record.
Freeze the complete expected assignment census before analysis.
An original result reader must support each entered value and its units.
The copied analysis record does not certify that scientific support.
Use `compose-stage` to join complete source observations and automatically derive their source closure.
Missing assignments refuse composition.

The command returns the operator profile, authored directory and retained assessment.
Retained reading does not repeat native work or recalculate the result.

## 5. Issue the joint forecast

Use the original [initial-root assessment](initial-root-v1.md) for the conditional mechanistic model.
The new direct-kinetic route accepts matched productive measurements without inventing separate microscopic factors.
Create one `KineticMaterial` per genotype, processing view, physical alternative and joint realization.
Include complete saturated carboxylation flux per activated site and productive specificity support.

At measured free activities, `measured_specificity` computes `(J_C/J_O)(o/c)`.
An unidentified or zero reference denominator produces an open bound.
Use common original carbon measurements and joint realization keys across both endpoints.
Independent marginal shuffling is not an admissible input transformation.

The direct assessor requires WT and I95M for both Met1 and Val1 in every selected alternative and realization.
It applies strict `T>1` and inclusive `S>=1` criteria.
It combines the required endpoints and views before the selected physical-alternative quantifier.
Point samples do not become simultaneous confidence support.
Supplied enclosures retain their original support meaning.

Issue quantitative bounds and the current supported, contradicted or unresolved disposition.
Update the existing review packet from the actual retained readout.
The six-block/24-preparation assay proposal remains unentered until its real execution.
Computational completion and biological qualification remain separate.

## References and research

- [Current precursor release](../../records/gp-precursor-release.md): latest retained chemical and population limits.
- [Initial-root receiver](initial-root-v1.md): joint turnover/specificity criteria and physical-alternative policy.
- [Physical first passages](physical-first-passages.md): source paths, events, censoring and complete census.
- [Physical rate assessment](physical-rate-assessment.md): physical-model and clock admission.
- [Investigation authoring](../../../../../docs/v1.0/define-investigation.md): shared prepare, author, run, read and recovery.
- Hoeffding, W. (1963), Probability inequalities for sums of bounded random variables. Journal of the American Statistical Association 58, 13–30. DOI: [10.1080/01621459.1963.10500830](https://doi.org/10.1080/01621459.1963.10500830). Used only for the declared independent parent-inclusion design.
