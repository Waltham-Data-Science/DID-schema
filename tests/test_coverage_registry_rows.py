"""Every v1 class in the NDI ground truth has a ledger row, and the ones with no
migration-decision registry row are counted, not left out (did-schema #522,
"Ledger: list v1 classes with no registry row").

Before did-schema #521, `speed_tuning_bootstrap` and
`speedtuning_bootstrap_calc` were in the ground truth and absent from the
ledger. These tests read the COMMITTED artifacts
(`schemas/generated/did_v2_ndi_ground_truth.json`,
`schemas/registry/did_v2_migration_decisions.json`,
`schemas/generated/did_v2_coverage_ledger.json`), so they need no sibling.

THE GATE. A ground-truth class with no registry row fails unless it is in
`coverage.KNOWN_NO_REGISTRY_ROW`, the list present when the gate was added; a
failing gate on those would have turned the chain red the day it landed. The
list may only shrink: a new unregistered class fails here and in
`coverage.py`.

DENOMINATOR: each test that reads the artifacts asserts the ground truth holds
classes before asserting anything about them.
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import coverage  # noqa: E402

GT = os.path.join(ROOT, "schemas", "generated", "did_v2_ndi_ground_truth.json")
REGISTRY = os.path.join(ROOT, "schemas", "registry", "did_v2_migration_decisions.json")
LEDGER_JSON = os.path.join(ROOT, "schemas", "generated", "did_v2_coverage_ledger.json")


def _load(p):
    with open(p) as fh:
        return json.load(fh)


def _key(name):
    return name.replace("_", "").lower()


class TestCommittedLedger(unittest.TestCase):
    """The committed ledger against the committed ground truth and registry,
    computed here without the census function under test."""

    @classmethod
    def setUpClass(cls):
        gt = _load(GT)
        cls.gt = sorted(set(gt.get("classes") or {})
                        | set(gt.get("ndicalc_vis_classes") or {}))
        cls.registry = {_key(c) for c in _load(REGISTRY)["classes"]}
        cls.ledger = _load(LEDGER_JSON)
        cls.rows = {_key(r["v1_class"]): r for r in cls.ledger["rows"]}
        print(f"DENOMINATOR: {len(cls.gt)} ground-truth class(es), "
              f"{len(cls.registry)} registry row(s), {len(cls.rows)} ledger row(s)")

    def test_denominator_nonzero(self):
        self.assertGreater(len(self.gt), 0)
        self.assertGreater(len(self.rows), 0)

    def test_every_ground_truth_class_has_a_ledger_row(self):
        missing = [c for c in self.gt if _key(c) not in self.rows]
        self.assertEqual(missing, [], "ground-truth class(es) with no ledger row")

    def test_registry_row_flag_matches_the_registry(self):
        for c in self.gt:
            r = self.rows[_key(c)]
            self.assertEqual(r["registry_row"], _key(c) in self.registry, c)

    def test_unregistered_rows_read_no_registry_row_and_carry_a_reason(self):
        for c in self.gt:
            r = self.rows[_key(c)]
            if r["registry_row"]:
                continue
            self.assertIs(r["stage"]["registry_row"], False, c)
            self.assertTrue(
                coverage._stage_cell(r).startswith("⚠ **no registry row**"), c)
            # A recorded reason (a carry row, a dissolution) stands; with
            # none the row is `unrecorded`, never blank.
            self.assertIsNotNone(r["no_target_reason"], c)

    def test_summary_census_matches_and_reports_its_denominator(self):
        rr = self.ledger["summary"]["registry_rows"]
        self.assertTrue(rr["measured"])
        self.assertEqual(rr["ground_truth_classes"], len(self.gt))
        expect = sorted(self.rows[_key(c)]["v1_class"] for c in self.gt
                        if _key(c) not in self.registry)
        self.assertEqual(rr["without_registry_row"], expect)
        self.assertEqual(rr["with_registry_row"], len(self.gt) - len(expect))
        self.assertEqual(rr["without_ledger_row"], [])

    def test_gate_no_unregistered_class_outside_the_known_list(self):
        rr = self.ledger["summary"]["registry_rows"]
        print("no registry row: " + ", ".join(rr["without_registry_row"]))
        self.assertEqual(rr["new"], [],
                         "a ground-truth class has no registry row: add one to "
                         "schemas/registry/did_v2_migration_decisions.json")
        self.assertEqual(
            sorted(set(rr["without_registry_row"]) - coverage.KNOWN_NO_REGISTRY_ROW), [])


def _row(name, registry_row=True):
    return {"v1_class": name, "registry_row": registry_row}


class TestCensusFunction(unittest.TestCase):
    """`registry_row_census` on fixtures: each failure it must catch."""

    def test_not_measured_without_ground_truth(self):
        rr = coverage.registry_row_census([_row("a")], None)
        self.assertFalse(rr["measured"])
        self.assertIsNone(rr["ground_truth_classes"])
        self.assertFalse(coverage._print_registry_rows(rr))

    def test_new_unregistered_class_fails(self):
        rows = [_row("a"), _row("b_c", registry_row=False)]
        rr = coverage.registry_row_census(rows, {"a": "ndi", "bc": "ndicalc"},
                                          known=frozenset())
        self.assertEqual(rr["ground_truth_classes"], 2)
        self.assertEqual(rr["with_registry_row"], 1)
        self.assertEqual(rr["without_registry_row"], ["b_c"])
        self.assertEqual(rr["new"], ["b_c"])
        self.assertTrue(coverage._print_registry_rows(rr))

    def test_known_unregistered_class_is_reported_not_failed(self):
        rows = [_row("a"), _row("b", registry_row=False)]
        rr = coverage.registry_row_census(rows, {"a": "ndi", "b": "ndi"},
                                          known=frozenset({"b"}))
        self.assertEqual(rr["without_registry_row"], ["b"])
        self.assertEqual(rr["new"], [])
        self.assertFalse(coverage._print_registry_rows(rr))

    def test_class_with_no_ledger_row_fails(self):
        rr = coverage.registry_row_census([_row("a")], {"a": "ndi", "z": "ndi"},
                                          known=frozenset())
        self.assertEqual(rr["without_ledger_row"], ["z"])
        self.assertEqual(rr["with_registry_row"], 1)
        self.assertTrue(coverage._print_registry_rows(rr))

    def test_stale_known_entry_is_listed(self):
        rr = coverage.registry_row_census([_row("a")], {"a": "ndi"},
                                          known=frozenset({"a"}))
        self.assertEqual(rr["stale"], ["a"])
        self.assertFalse(coverage._print_registry_rows(rr))

    def test_unreadable_ground_truth_is_not_measured(self):
        self.assertIsNone(coverage.ground_truth_classes("/nonexistent/gt.json"))
        self.assertFalse(coverage.GROUND_TRUTH_SCAN["measured"])
        self.assertIn("FileNotFoundError", coverage.GROUND_TRUTH_SCAN["why"])
        # restore for other tests in the same process
        coverage.ground_truth_classes()


if __name__ == "__main__":
    unittest.main()
