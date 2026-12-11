# Acquire and verify the Rubisco Val1 pilot

This procedure uses the installed `rubisco.forecast` study. It reproduces the exposed finite-cluster protocol or verifies its saved GPU densities. Select the question before you select the inputs.

## Select the original inputs

Use the funded Galdieria Val1 preparation. The original native return directory is named `gp-gpu-pilot-20261120-01`. Its independently recorded `SHA256SUMS` digest is `2f9c660eabc75b243169e72c231cc7ab17e4c632c1e7975fb119a5378bc21706`. A custodian can supply a smaller preparation with the export operation below. Set `source` to the directory and `pin` to its independently retained digest.

The electronic panel starts with the sealed coordinates, embedding arrays, published carbon lattices, crossed fields and original native worker versions. These are the experimental starting materials. The full panel also needs both Amber topologies, both final coordinate arrays and the two water-pose selections. Fresh acquisition reads only the selected starting files. Historical result arrays are required only for the independent CPU check of a historical run. [Versioned input and stage specification](../../src/empirical_lawhood/package_data/scientific_originals/val1/protocol.json)

## Prepare the native acquisition

Inspect the panel on the selected calculation host. Use `full` for both electronic calculations and the 18 full-system water trajectories. Use `electronic` for the finite-cluster calculation across dry and hydrated geometries.

```bash
uv run --no-sync empirical-lawhood study rubisco.forecast prepare-val1-acquisition \
  --native-root "$source" --manifest-sha256 "$pin" --panel full
```

To export a portable starting directory, add `--output "$fresh_inputs"`. Save its `export_manifest_sha256` outside the export. Use that digest when you select the export. A missing member appears by its original name. A changed member stops preparation. An incomplete export has no selection manifest.

Fresh acquisition requires the versions in the specification, an operational CUDA device and eight available CPU threads. The original hardware used an H100. Keep the installed EL command in its project environment. Pass `--interpreter "$native_python"` to inspect or run the separate native calculation environment. The default uses the interpreter running EL. Supply a fresh output directory on storage with space for native densities, full-system arrays and failed trials. The original full return occupied approximately 5.1 GB.

```bash
uv run --no-sync empirical-lawhood study rubisco.forecast acquire-val1 \
  --native-root "$source" --manifest-sha256 "$pin" --panel full \
  --output "$fresh_run" --timeout-seconds "$wall_seconds" --interpreter "$native_python"
```

The command verifies each native worker against the installed specification, including its version for that stage. It records the PBE and PBE0 surfaces, field predictions, direct audits, limited relaxation, oxygen scans, proton assignments and eligible recoveries. A wet I95M recovery requires the new run’s missing field and unresolved crossing. A successful new parent result skips that recovery. Each original attempt keeps its own record. Under the full panel, each host and water assignment retains its individual velocity seeds.

The calculation seals the conventional zero-shift prediction before it starts the direct audits. It scores zero and frozen-density predictions on the same four signed host and hydration blocks at the original 0.04028 kcal/mol tolerance. Each score reports the assigned and evaluable counts. The initial and recovered scores remain visible separately.

`execution.json` records stage and unit dispositions. A returned native file can contain an unconverged surface. Read its numerical and convergence fields. Keep the printed manifest digest separately. Select a new output for another independent acquisition. The wall limit and the worker stop file preserve observations already written. An interrupted workspace retains its last execution record.

## Evaluate the eight dry densities on the CPU

Select an archived or freshly acquired native return with its own verified manifest. The CPU route requires PySCF and four available threads. It applies the density-fitted PBE0 Hamiltonian, def2-SVP basis, level-three grid and original Amber field to each saved density.

```bash
uv run --no-sync empirical-lawhood study rubisco.forecast check-val1-densities \
  --native-root "$returned" --manifest-sha256 "$return_pin"
```

The result reports CPU and GPU energies in hartree, spin squared, gas spin and electron count. Each host contributes four dry states. A missing or unconverged state keeps its disposition and prevents a complete paired contrast. The control measures agreement on fixed electronic states. The four-state energy differences have no independent turnover or specificity measurement.

For a declarative request, set `workflow` to `rubisco.forecast`. Set `inputs.operation` to one of the three operations above. Pass paths, panel, time limit and digest as the corresponding input fields. [Study request format](study-operators.md) · [Paired forecast and archived field readers](rubisco-interface-forecast.md)
