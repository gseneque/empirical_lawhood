# The conditional structure of empirical lawhood

This self-contained paper presents the conditional structure of empirical lawhood and its mathematical expression. Its first Zenodo deposit has four files. Start with the [manuscript](manuscript.pdf), follow the 16 comparisons in the [selected-study evidence guide](supplement.pdf), or read the [Supplementary Information](supplementary-derivations.pdf) for the mathematical derivations. The [full historical evidence archive](evidence-archive-supplement.pdf) retains the original tables and dated indexes. Keep the four files together for offline navigation.

The paper's organising claim is **the conditional structure of empirical lawhood**. A response is an outcome under its own conditions and can supply a condition for a further response or its warranted use. The supplying response has conditions of its own. The IGUS encounter is a main empirical instance of this structure within inquiry: a retained result affects selection, the realised action supplies a preparation, and the subsequent test returns another result.

## Contents

| File or directory | Purpose |
| --- | --- |
| [manuscript.md](manuscript.md) | Canonical manuscript with Results, Discussion, Methods and citations to the literature and study records. |
| [manuscript.pdf](manuscript.pdf) | Typeset reading copy with numbered figures, tables, equations and linked references. |
| [publication.yaml](publication.yaml) | Correspondence email, ORCID, edition version and optional Zenodo publication fields. |
| [references.bib](references.bib) · [citation style](references.csl) | Bibliographic records and the numbered style used by the preprint. The evidence notes hold the archival locators. |
| [reproduce.md](reproduce.md) | Reviewer procedures for all 16 studies, with native, retained and replay entry points. |
| [rc3-rerun-scope.md](rc3-rerun-scope.md) | The original 16 comparisons, organised by their role in the common structure, with targets, units, controls and interpretation limits. |
| [Supplementary Information](supplementary-derivations.md) · [PDF](supplementary-derivations.pdf) | *Mathematical derivations*. Supplementary Notes 1–7 give the proofs and their assumptions. |
| [supplement.md](supplement.md) · [PDF](supplement.pdf) | Selected-study evidence guide. Each original and current-code record has its own preparation, producing revision, uncertainty and outcome. |
| [evidence-notes.md](evidence-notes.md) | Source map, detailed E15 interpretation, provenance corrections and historical source bindings. |
| [figures/](figures/) | Four editable SVG figures, their vector PDFs and 300 dpi PNGs, and the figure captions. |
| [support/](support/) | Reviewed and original registers, the unchanged evidence archive, selected primary records and their retrieval audit. |

## Evidence status

The 1.0.0 guide records the outcomes through 11 December 2026. Studies 1, 2, 4, 5, 7, 8, 13 and 14 acquired disjoint preparations. Studies 7 and 8 also recreated their original physical coordinates. The forecast and fixed-waveform preparations (11 and 12) reproduced the original native panels and retained choices or service. Their separately proposed prospective cohorts stopped before acquisition. Studies 3, 6, 9 and 15 reanalysed retained observations. Study 16 replayed the recorded decision with two participant implementations and audited the realised continuation.

The comparison of input-only and joint input–receiver reductions (study 10) uses its historical acquisition, a checked per-root reversal census and a comparison of the saved errors with their bounds. The [reviewer procedure](reproduce.md#10-input-only-and-joint-matrix-reductions) gives full native production from the original definition. The two Wave 1 producing revisions were `856397da7` and `800199389`. Wave 2’s forecast reacquisition and structural-handoff run used `1e2973aa4`.

The original register and 754-page archive are included unchanged. The reviewed register corrects five existing rows and separately indexes the already reported R26 M7 endpoint. Each correction records its previous value. No experimental observations were added to obtain the additional index row.

The [reviewed register](support/evidence-register.json), [preserved original register](support/evidence-register-original.json) and [source map and corrections](evidence-notes.md#selected-study-source-map) accompany the source edition. The historical PDF has the same SHA-256 in the edition and its original review package.

Five historical `icf-yolo` report bindings are preserved with exact paths, revisions and hashes. After the 9 December review, the five local report files were matched to those hashes. The [evidence notes](evidence-notes.md) identify the archived files and their public-access status. The selected released RC3 sources were retrieved from their pinned revision. The study entries give the original protocols and the dispositions of the reruns.

## Study evidence dataset

Gareth Seneque, *Study evidence for The conditional structure of empirical lawhood*, version 1.0.0, Zenodo. [Dataset DOI 10.5281/zenodo.25076274](https://doi.org/10.5281/zenodo.25076274)

Extract `EL-1.0.0-reviewer-evidence.zip` and open `START-HERE.html`. Choose a study by its name in the paper. Each page links its original records and comparisons. The index also links to the offline guide for reproducing all 16 studies. The machine-readable index is `index/studies.json` and file provenance is in `provenance.json`.

The ZIP has SHA-256 `0f5844c20235aefbfda99b03c361091a257894eca22f2832a32d830fde818967`. After extraction, run `python3 verify.py` to check the files against `SHA256SUMS`.

## Regenerate the reading copies

From the repository root, use the [shared paper builder](../source/build_pdfs.py) with the locked `paper` environment, pdfLaTeX and the Liberation Sans and Liberation Serif fonts. Choose a fresh output directory on the selected storage mount.

```bash
uv run --no-sync python paper/source/build_pdfs.py --edition 1.0.0 --target review \
  --storage-mount "$EL_STORAGE_MOUNT" --storage-root "$EL_STORAGE_ROOT" \
  --scratch-dir "$EL_STORAGE_ROOT/paper-scratch" --output-dir "$EL_STORAGE_ROOT/paper-review"
```

The `zenodo` and `preprint` targets build three reading copies from Markdown and copy the verified historical PDF under its own filename. The `review` target builds the same four files and also exports the figures and captions. The build manifest records input and output hashes. The public edition uses the filenames listed in [the submission manifest](submission.json).

## Deposit the new paper

The first Zenodo record for *The conditional structure of empirical lawhood* is dated 11 December 2026. The builder reads the paper DOI and date from `publication.yaml`. Build the four files with the `zenodo` target and upload them to the **Publication / Preprint** draft. Verify the final file hashes and companion links. Publish the paper concurrently with the journal submission. [Paper DOI 10.5281/zenodo.25075522](https://doi.org/10.5281/zenodo.25075522) · [Zenodo deposit instructions](https://help.zenodo.org/docs/deposit/create-new-upload/)

*Empirical Lawhood* (edition 0.60) is a separate cited work with its own record and version history. Use its DOI for the prior-work citation. Use the new paper’s record DOI for the journal preprint disclosure. [October paper](https://doi.org/10.5281/zenodo.23083988)

The `study-evidence` entry in [the bibliography](references.bib) cites the dataset. The [software tag](https://github.com/gseneque/empirical_lawhood/tree/1.0.0) and its [reviewer guide](https://github.com/gseneque/empirical_lawhood/blob/1.0.0/paper/v1.0.0/reproduce.md) identify the code and commands.

Repository-relative links inside byte-preserved primary records retain their original meaning. Use the immutable public links in the manuscript and evidence notes when reading those records outside the source repository.
