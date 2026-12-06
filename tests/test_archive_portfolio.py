# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from empirical_lawhood.api.archive_portfolio_v1 import PUBLIC, PROJECT
from empirical_lawhood.domains.materials.superconductivity import specimen_screen as materials
from empirical_lawhood.domains.rubisco import product_history_transfer as rubisco
from empirical_lawhood.methods.doob_response.history import filter_marked_history
from empirical_lawhood.methods.doob_response.jump import solve_jump_backward


CONFIG = json.loads((PROJECT / "configs/archive-service/extension-2026-12.json").read_bytes())


class ArchiveExtensionTest(unittest.TestCase):
    def test_four_panel_profile_has_one_verifier_per_panel(self):
        from empirical_lawhood.api.archive_portfolio_v1 import serial_writer
        writer = object()
        with patch("empirical_lawhood.api.archive_portfolio_v1.application_storage",
                   return_value=(None, None, writer)) as storage:
            self.assertIs(serial_writer(Path("/external/four-panels")), writer)
        self.assertEqual(storage.call_args.args[0].maximum_parallel_tasks, 1)

    def test_observed_identity_and_silent_exposure(self):
        law = rubisco.parent(CONFIG["rubisco"])
        np.testing.assert_allclose(law.preparation @ law.generator(0), np.zeros(4), atol=1e-12)
        solved = solve_jump_backward(law)
        c, o, quiet = [filter_marked_history(solved, ("C", "O"), prefix, .5)
                       for prefix in ([(.2, "C")], [(.2, "O")], [])]
        np.testing.assert_allclose(c.conditional_outcome, o.conditional_outcome, rtol=0, atol=1e-12)
        self.assertGreater(abs(float(c.conditional_outcome[0] - quiet.conditional_outcome[0])), 1e-5)
        rows, _ = rubisco.sample(law, 16, 91, .25)
        self.assertEqual(len(rows), 16)
        self.assertTrue(all(t < .5 for row in rows for t, _ in row[-1]))

    def test_probabilities_budget_and_blind_sheet(self):
        data = {str(i): {"kind": "crossing", "kelvin": float(i), "material": f"P{i:02}"}
                for i in range(15)}
        data["0"]["kind"], data["0"]["kelvin"] = "missing", None
        spec = dict(CONFIG["superconductivity"], roster=len(data))
        request = materials.issue(data, spec)
        self.assertEqual(request, materials.issue(dict(reversed(list(data.items()))), spec))
        self.assertEqual(sum(x["field_nomination"] for x in request.values()), 4)
        self.assertEqual(sum(x["alternative_nomination"] for x in request.values()), 4)
        sheet = materials.blank_receipts(request, spec)
        self.assertEqual(len(sheet), 8)
        self.assertTrue(all("field_nomination" not in r and r["specimen_id"] is None for r in sheet))
        self.assertTrue(all(x["inclusion_probability"] != "0" for x in request.values()))
        self.assertFalse(request["P05"]["qualified_gate"])
        self.assertIsNone(request["P00"]["qualified_gate"])

    def test_v1_public_source_and_numeric_counts(self):
        from hashlib import sha256
        from empirical_lawhood.api.archive_portfolio_v1 import v1_sources
        from tempfile import TemporaryDirectory
        lock = json.loads((PUBLIC / "source-lock.json").read_bytes())
        self.assertEqual(v1_sources(), lock["scientific_returns"])
        with TemporaryDirectory() as temporary:
            selected = Path(temporary) / "historical"
            v1_sources(selected)
            restored = {p.relative_to(selected).as_posix(): sha256(p.read_bytes()).hexdigest()
                        for p in selected.rglob("*") if p.is_file()}
            self.assertEqual(restored, lock["files"])
        self.assertEqual([len(v) for v in lock["scientific_returns"].values()], [12, 12])
