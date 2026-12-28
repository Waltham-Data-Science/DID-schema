"""`documented_by` may start at a formulation (did_v2_study_plan.md).

A standard recipe (WormBook's S-Complete or LB) cites where it is written down.
"""
import json
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent.parent / "schemas/registry/binding_registry_meta.json"


def _relation_rows(node):
    if isinstance(node, dict):
        if isinstance(node.get("relation_bindings"), list):
            return node["relation_bindings"]
        for v in node.values():
            rows = _relation_rows(v)
            if rows:
                return rows
    if isinstance(node, list):
        for v in node:
            rows = _relation_rows(v)
            if rows:
                return rows
    return None


def test_a_recipe_can_cite_its_source():
    with REGISTRY.open() as f:
        rows = _relation_rows(json.load(f))
    # documented_by, by node; its stored name is the label (Jess Haley 2026-10-22
    # [vocabulary nodes] L1)
    row = [r for r in rows if r["relation"]["node"] == "schema:subjectOf"]
    assert len(row) == 1
    assert row[0]["relation"]["name"] == "subjectOf"
    # classes and entity types in their own columns (Jess Haley, 2026-12-27
    # [one consistency batch], the v2 schema review's D1)
    assert row[0]["child_classes"] == ["entity", "formulation"]
    assert row[0]["child_entity_types"] == []
    # web_resource retired 2026-10-08 (signed): a recipe cites a protocol or a publication
    # and code: a dataset is documented by its analysis code (2026-10-08)
    assert row[0]["parent_entity_types"] == ["protocol", "publication", "software"]
    assert row[0]["parent_classes"] == []
