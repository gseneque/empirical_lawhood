# Inspect and acquire a bounded FAIR-MAST source

SPDX-License-Identifier: CC-BY-4.0

Programme: [Fusion](../../README.md).

This guide selects public FAIR-MAST members and their separate custody requirements.
It distinguishes bounded source acquisition from plasma observation and qualification.
Select the [environment](../../../../../docs/using/environments.md) and preview the copied input first.

## Source and first action


The [released selection](fair-mast-level2.json) binds shot 30421, campaign M9, and the Level 2 `summary/time` Zarr metadata and first compressed chunk. It also requires shot metadata from the original REST catalogue. UKAEA retired that catalogue during its refresh. The Level 2 arrays remain available under CC BY-SA 4.0. [UKAEA service status](https://www.ukaea.org/service/fair-mast/) · [Level 2 access guide](https://ukaea.github.io/fair-mast/level2-data.html)

From the selected source root, preview without network contact:

```sh
uv run --no-sync empirical-lawhood source preview --source-config programmes/energy/fusion/workflows/fair-mast-source/fair-mast-level2.json
```

Live acquisition of the complete selection is blocked while the bound REST member is unavailable. The storage and authority steps below apply when its declared original inputs are available. An alternative catalogue requires a separate source declaration. A retained receipt can still be bound to its original acquisition.
Supply a strict `OperatorStorageProfile` for the guarded external mount.
Install separate typed `SOURCE_ACQUISITION` and `CUSTODY_PUBLICATION` records in its authority store. The two records must bind the exact selection, grantee, storage root and relative custody scope. They are researcher supplied. `--yes` confirms the already authorized effect. No owner key, mount or grant is installed by this package.

```sh
uv run --no-sync empirical-lawhood --project-root /path/to/clean-target \
  --operator-profile /path/to/operator-profile.json \
  source acquire --source-config /path/to/clean-target/programmes/energy/fusion/workflows/fair-mast-source/fair-mast-level2.json \
  --acquisition-authority-id SOURCE_AUTHORITY_ID \
  --custody-authority-id CUSTODY_AUTHORITY_ID --yes
```

`source recover` takes the same arguments and `--yes`. It verifies an existing receipt or completes the **same** durable attempt. It never silently starts a second selection. The gateway accepts only declared HTTPS hosts and exact URLs.

It refuses redirects and enforces per-member and aggregate byte limits. It validates shot/campaign metadata, Zarr metadata and the compressed chunk header. It stores raw bytes under the external custody root and hashes those bytes in the receipt. A changed response, missing member or changed local byte refuses verification.

It does not use the generic public-source service, which requires publisher checksums and has no Zarr member type.

To turn a verified receipt into a prospective design input, supply a strict `InformationCutoff` document and a UTC authoring time after custody:

```sh
uv run --no-sync empirical-lawhood --project-root /path/to/clean-target \
  --operator-profile /path/to/operator-profile.json \
  source design-input --source-config /path/to/clean-target/programmes/energy/fusion/workflows/fair-mast-source/fair-mast-level2.json \
  --cutoff /path/to/cutoff.json --input-id MY_INPUT_ID \
  --operator-id MY_OPERATOR_ID --authoring-at-utc 2026-09-28T12:00:00Z
```

The output is a strict `DesignInputRecord` binding the receipt identity and its hash. Put it in the new `StudyDraft.design_inputs` before candidate compilation. It is an outcome-blind motivation input. A later execution must declare and qualify its native observation input separately.
Receipt binding establishes no scientific fitness, issue authority or plasma result. The example acquisition receipt is external and is never shipped in the wheel or repository.


## References and research

The linked official catalogues define the public source interface and licence.
Read [source custody](../../../../../docs/using/sources.md) and the
[voltage-source assessment](../../records/mastu-voltage-source-assessment.md)
before treating archive values as a delivered physical intervention.

[Fusion programme](../../README.md).
