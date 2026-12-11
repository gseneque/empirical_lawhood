# Verify the RC3 evidence

SPDX-License-Identifier: CC-BY-4.0

RC3 supplies original records, their source hashes and seven offline checks.
Use Python 3.11 and NumPy 2.4.6 for the numerical checks.
Start at the root of the extracted archive.

## Run the checks

From the [RC3 source ZIP](https://github.com/gseneque/empirical_lawhood/archive/refs/tags/1.0.0-RC3.zip) or a checkout, run:

```sh
python paper/reviewer/verify.py
```

The short checks run first. The final two refit the historical Quake E19 predictors on the original founder grouping.
The expiry check compares all six fitted outputs byte for byte.
A successful run ends with `All seven offline reviewer checks passed.` [Individual commands, units and expected results](evidence/README.md)

## Make or verify the smaller reviewer ZIP

From the source root, use Python 3.11 to create the ZIP in a new location.

```sh
python paper/source/reviewer_packet.py --output ../EL-1.0.0-RC3-reviewer.zip
```

Extract the reviewer ZIP. From its root, verify its file checksums and run the same checks.

```sh
sha256sum -c SHA256SUMS
python paper/reviewer/verify.py
```

The packet includes the [October article](../editions/v0.60-deposit/Empirical_Lawhood_Manuscript_v0.60.pdf), [input provenance](evidence/source-manifest.json), [supporting file selection](selection.json) and [attributions](NOTICES.md).

## Find an experiment

Search the [experiment catalogue](../../src/empirical_lawhood/package_data/experiment-names.tsv) by its public name or historical label.
For example, `quake-common-present` identifies Quake E19 and `matrix-sector-occurrence-and-survival` identifies Matrix E1.
Keep the protocol, producing commit and native run ID with each acquisition.

## Evidence availability

After the seven checks, open the full 1.0.0 checkout and follow the paper guide. [Run the 16 paper experiments on your own storage](../v1.0.0/reproduce.md)

The [RC3 rerun register](../../docs/release/rc3-reruns.md) covers additional release workflows.
For a new acquisition, use the full source checkout and the declared storage and native environment.
The final 1.0.0 paper will report the public reruns. [October paper deposit](https://doi.org/10.5281/zenodo.23083988) · [Matrix report deposit](https://doi.org/10.5281/zenodo.23914232)
