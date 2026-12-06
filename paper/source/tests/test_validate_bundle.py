# SPDX-License-Identifier: MPL-2.0
"""Paper-profile regressions for the original publication preservation boundary."""
import importlib.util
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

PAPER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PAPER / "source"))
spec = importlib.util.spec_from_file_location("paper_preservation_validator", PAPER / "source/validate_bundle.py")
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


class LocalAnchorTests(unittest.TestCase):
    def test_class_suffix_matches_maintained_github_link(self):
        self.assertIn("references-unnumbered", validator.anchors("# References {.unnumbered}"))

    def test_explicit_markdown_and_html_ids_remain_available(self):
        result = validator.anchors('## Heading {#chosen .unnumbered}\n<a id="legacy"></a>')
        self.assertTrue({"chosen", "legacy"}.issubset(result))


class OriginalPublicationPreservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="paper-preservation-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name) / "paper"
        shutil.copytree(PAPER, self.base, ignore=shutil.ignore_patterns("private", "__pycache__"))
        self.owner = patch.object(validator, "BASE", self.base)
        self.owner.start()
        self.addCleanup(self.owner.stop)

    def test_exact_original_member_map_and_both_pdf_reviews_accept(self):
        self.assertEqual(validator.check_canonical_inputs(), 32)
        self.assertEqual(len(validator.check_author_qa()), 3)

    def test_changed_supplied_alias_refuses(self):
        path = self.base / "manuscript.md"
        path.write_bytes(path.read_bytes() + b"changed\n")
        with self.assertRaisesRegex(ValueError, "Canonical member differs"):
            validator.check_canonical_inputs()

    def test_changed_curated_zip_refuses(self):
        path = self.base / validator.SELECTED_ARCHIVE
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "Curated archive bytes differ"):
            validator.check_canonical_inputs()

    def test_coherent_map_omission_refuses(self):
        for name,key in (("canonical-inputs.json","files"), ("source-preservation.json","selected_inputs")):
            path = self.base / "source" / name
            record = json.loads(path.read_text())
            record[key] = [r for r in record[key] if r["path"] != "manuscript.md"]
            path.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "Selected public member map differs"):
            validator.check_canonical_inputs()

    def test_old_edition_payload_refuses_even_with_coherent_manifest(self):
        path = self.base / "editions/v0.10/older.pdf"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"excluded predecessor payload")
        manifest_path = self.base / "bundle-manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["files"].append({"path":"editions/v0.10/older.pdf", "bytes":path.stat().st_size,
                                  "sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "Predecessor paper payload must remain external"):
            validator.check_manifest()

    def test_editorial_sidecar_cannot_be_promoted_by_adding_it_to_the_selection(self):
        edition = self.base / "reviewer"
        manifest = edition / "selection.json"
        spec = json.loads(manifest.read_bytes())
        spec["reviewer_files"].append("editorial-notes.md")
        manifest.write_text(json.dumps(spec))
        (edition / "editorial-notes.md").write_text("private working note")
        with self.assertRaisesRegex(ValueError, "Unselected reviewer file"):
            validator.check_current_edition_only()

    def test_private_paper_is_outside_public_inventory_and_reviewer_zip(self):
        from reviewer_packet import selection

        private = self.base / "private/journal.pdf"
        private.parent.mkdir(exist_ok=True)
        private.write_bytes(b"local journal submission")
        self.assertNotIn("private/journal.pdf", validator.packaged_files())
        manifest = self.base / "reviewer/selection.json"
        spec = json.loads(manifest.read_bytes())
        for excluded in ("paper/private/journal.pdf", "paper/v1.0.0/manuscript.pdf"):
            with self.subTest(path=excluded):
                spec["repository_files"] = [excluded]
                manifest.write_text(json.dumps(spec))
                with self.assertRaisesRegex(ValueError, "Unselected repository file"):
                    list(selection(self.base.parent))

    def test_journal_target_requires_an_independent_source(self):
        import build_pdfs

        self.enterContext(patch.object(build_pdfs, "BASE", self.base))
        for target in ("preprint", "zenodo"):
            with self.assertRaisesRegex(ValueError, "scheduled for the final release"):
                build_pdfs.revised_source(target)
        with self.assertRaisesRegex(ValueError, "independent journal edition"):
            build_pdfs.revised_source("journal")
        with self.assertRaisesRegex(ValueError, "external journal workspace"):
            build_pdfs.revised_source("journal", self.base / "reviewer")
        journal = Path(self.temp.name) / "journal"
        journal.mkdir()
        manifest = {"edition": "1.0.0", "kind": "journal",
                    "destinations": {"journal": ["manuscript.pdf", "supplement.pdf"]}}
        (journal / "submission.json").write_text(json.dumps(manifest))
        self.assertEqual(build_pdfs.revised_source("journal", journal)[0], journal)
        with self.assertRaisesRegex(ValueError, "only to the private journal"):
            build_pdfs.revised_source("preprint", journal)

    def test_unselected_pdf_with_generic_name_refuses(self):
        (self.base / "source/legacy.pdf").write_bytes(b"excluded predecessor payload")
        with self.assertRaisesRegex(ValueError, "Unselected public paper payload"):
            validator.check_canonical_inputs()

    def test_old_edition_zip_member_with_coherent_archive_claim_refuses(self):
        path = self.base / validator.SELECTED_ARCHIVE
        with zipfile.ZipFile(path, "a") as bundle:
            bundle.writestr("Empirical_Lawhood_v0.60/sources/Manuscript_v0.10.pdf", b"excluded predecessor payload")
        for name in ("canonical-inputs.json", "source-preservation.json"):
            claim_path = self.base / "source" / name
            record = json.loads(claim_path.read_text())
            record["archive"].update(bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), members=18)
            record["archive_sha256"] = record["archive"]["sha256"]
            claim_path.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "Curated archive binding differs"):
            validator.check_canonical_inputs()

    def test_coherent_excluded_provenance_tamper_refuses(self):
        for name in ("canonical-inputs.json", "source-preservation.json"):
            path = self.base / "source" / name
            record = json.loads(path.read_text())
            record["excluded_original_members"][0]["sha256"] = "0" * 64
            path.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "Excluded original member inventory differs"):
            validator.check_canonical_inputs()

    def test_navigation_edit_claim_refuses(self):
        path = self.base / "source/source-preservation.json"
        record = json.loads(path.read_text())
        record["public_translation"]["pdf_navigation_value_edits"] = 1
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "Original publication bytes must remain"):
            validator.check_canonical_inputs()


if __name__ == "__main__":
    unittest.main()
